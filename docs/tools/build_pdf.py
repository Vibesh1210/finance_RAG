# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py==4.2.0", "playwright==1.66.1", "pymupdf==2.3"]
# ///
"""Build one PDF from one or more Markdown files, then check it.

    uv run --script docs/tools/build_pdf.py --out book.pdf --title "..." one.md two.md

One file: its `##` sections run on. Several files: each file becomes a chapter on a new page.
`--style records` is for the decision records: each keeps its own number and has no chapter number.
`--style reading` is for a learning note. The title, the opening paragraphs and the contents share
the first page, and three things in the Markdown have a meaning of their own:
    ---                                 the next idea starts on a new page
    > **Picture to remember.** ...      a box; `> **Worked example.** ...` makes the other kind
    <details><summary>...</summary>     a hidden answer. All answers are printed on a last page,
                                        "Answers". The summary is the question, or just "Answer"
                                        if the question stands in the paragraph before
In every style, `> **Good practice.** ...` makes a green box: a practice of the field, what goes
wrong without it, and how to say it in an interview.
The packages above live in uv's own cache; the project's environment and lock file are not used.
The pages are laid out by the Chromium that Playwright installs (`playwright install chromium`).
The build fails if a link inside the document has no target, if text of the source is missing from
the PDF, if anything runs past a margin, or if a heading stands alone at the foot of a page.
"""

import argparse
import datetime
import html
import re
import sys
import tempfile
import textwrap
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

import pymupdf
from diagram_svg import DRAWN, Diagram, is_diagram
from markdown_it import MarkdownIt
from markdown_it.token import Token
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
MM = 72 / 25.4
WIDTH, HEIGHT = 166 * MM, 251 * MM  # text area of a portrait page, in points
WIDTH_LAND, HEIGHT_LAND = 253 * MM, 170 * MM
TALLEST = HEIGHT - 40 * MM  # leaves room for a heading, one paragraph and the caption
SMALLEST_FONT = 6.2  # a diagram that would be smaller than this goes on a landscape page
CODE_COLUMNS, TIGHT_COLUMNS = 92, 104  # at the normal and the smaller size of code
READING_FONT = 10.0  # the largest size of a diagram in a learning note
READING_COLUMNS = 78, 90
BOX_WIDTH = WIDTH - 15 * MM  # room for a diagram inside a box of a learning note
BOXES = {"picture to remember": "picture", "worked example": "example", "good practice": "practice"}
DETAILS = re.compile(
    r"(?P<code>^(?P<mark>`{3,}|~{3,})[^\n]*\n.*?^(?P=mark)[ \t]*$)"  # code is left as it is
    r"|^(?P<pad>[ \t]*)<details>\s*<summary>(?P<summary>.*?)</summary>(?P<answer>.*?)</details>[ \t]*$",
    re.S | re.M,
)
CALLOUT = re.compile(r"(Note|Limits?|Decision|Warning)\b", re.I)
WRAP = "»"


def slug(text: str) -> str:
    """GitHub's rule for heading anchors."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def plain(inline) -> str:
    keep = {"text", "code_inline"}
    return "".join(
        c.content if c.type in keep else " " if c.type in ("softbreak", "hardbreak") else ""
        for c in inline.children
    )


def wrap_code(line: str, columns: int) -> str:
    """Break a long line of code, with a visible mark at the start of each continuation."""
    parts = []
    room = columns
    while len(line) > room:
        cut = max(line.rfind(" ", room // 2, room), line.rfind(",", room // 2, room - 1) + 1)
        cut = cut if cut > 0 else room
        parts.append(line[:cut])
        line, room = line[cut:].lstrip(), columns - 4
    parts.append(line)
    return f'\n  <span class="wrap">{WRAP}</span> '.join(html.escape(p) for p in parts)


def collect_answers(text: str) -> str:
    """Take the hidden answers out of a learning note and put them under a last heading, "Answers"."""
    answers = []

    def replace(m):
        if m["code"]:
            return m["code"]
        number = len(answers) + 1
        question = re.sub(r"<[^>]+>|\*\*", "", m["summary"])
        in_text = re.fullmatch(r"\s*((show|see|the|my) )*(answers?|solution)\W*", question, re.I)
        if in_text:  # the question is the list item or the paragraph before
            before = re.split(r"</details>|\n[ \t]*\n", text[: m.start()].rstrip())[-1]
            question = re.split(r"^[ \t]*(?:[-*]|\d+[.)])[ \t]+", before, flags=re.M)[-1].replace("**", "")
        question = re.sub(r"^\d+[.)]\s*", "", " ".join(question.split()))
        answers.append(f"**{number}. {question}**\n\n{textwrap.dedent(m['answer']).strip()}\n")
        link = f"[Answer {number}](#answers)"
        return f"\n{m['pad']}{link}\n" if in_text else f"{m['pad']}**{number}.** {question} {link}\n"

    text = DETAILS.sub(replace, text)
    return text + "\n\n## Answers\n\n" + "\n".join(answers) if answers else text


class Book:
    def __init__(self, files: list[Path], style: str = "book"):
        self.style = style
        self.reading = style == "reading"
        self.files = [f.resolve() for f in files]
        self.many = len(files) > 1
        self.heads = []  # (level, text shown, id, html shown)
        self.units = []  # every piece of source text, for the check
        self.links = []  # (file, target id)
        self.problems = []
        self.figures = 0
        self.outside = False  # does the text name files that are not part of this PDF?
        self.md = MarkdownIt("commonmark", {"html": False}).enable("table")
        rules = {"fence": self._fence, "code_block": self._fence, "code_inline": self._code}
        rules["text"] = self._text
        self.md.renderer.rules.update(rules)
        self.title = None
        self.body = "".join(self._chapter(n, f) for n, f in enumerate(self.files, 1))
        self.intro = ""
        if self.reading and "<h2 " in self.body:  # what stands before the first section goes on page 1
            cut = self.body.index("<h2 ")
            self.intro, self.body = self.body[:cut], self.body[cut:]

    def _text(self, toks, idx, _options, _env):
        # short hyphenated words such as "as-of" and "10-K" stay on one line
        text = html.escape(toks[idx].content, quote=False)
        text = re.sub(r"\d[\d.,]* (?:s|ms|KB|MB|GB)\b", r'<span class="nb">\g<0></span>', text)
        return re.sub(r"\b(?=[\w-]{3,9}\b)\w{1,4}(?:-\w+)+", r'<span class="nb">\g<0></span>', text)

    def _code(self, toks, idx, _options, _env):
        text = toks[idx].content
        if len(text) <= 16:
            return f'<code class="nw">{html.escape(text)}</code>'

        def word(m):
            if len(m.group()) <= 26:
                return f'<span class="nb">{html.escape(m.group())}</span>'
            # a longer name may break after a separator or before a capital letter
            cuts = r"(?<=[_/,:=(])(?=\w)|(?<=\.)(?=[^\W\d])(?!(?:py|md|sql|yaml|jsonl?)\b)|(?<=[a-z])(?=[A-Z])"
            return "<wbr>".join(html.escape(part) for part in re.split(cuts, m.group()))

        return f"<code>{re.sub(r'[^ ]+', word, text)}</code>"

    def _fence(self, toks, idx, _options, env):
        tok = toks[idx]
        if tok.info.strip() == "mermaid":
            self.problems.append(f"{env['file']}: Mermaid diagram at line {tok.map[0] + 1}")
        if not is_diagram(tok.content):
            lines = tok.content.rstrip("\n").split("\n")
            normal, small = READING_COLUMNS if self.reading else (CODE_COLUMNS, TIGHT_COLUMNS)
            taken = 5 * tok.level + 4 * env["box"]
            tight = normal < max(map(len, lines)) + taken <= small
            room = (small if tight else normal) - taken
            shown = "\n".join(wrap_code(x, room) for x in lines)
            cls = ("long " if len(lines) > 34 else "") + ("tight" if tight else "")
            return f'<pre class="{cls}">{shown}</pre>\n'
        drawing = Diagram(tok.content)
        name = env["head"]
        self.figures += 1
        if self.reading:  # a note has one drawing for each idea, under its heading: no captions
            font = drawing.font_for(BOX_WIDTH if env["box"] else WIDTH, TALLEST, READING_FONT)
            if font < SMALLEST_FONT:
                self.problems.append(f"{env['file']}: the diagram {name!r} is too large for a learning note")
            return f"<figure>{drawing.svg(font, name)}</figure>\n"
        caption = f"<figcaption><b>Figure {self.figures}.</b> {html.escape(name)}</figcaption>"
        font, cls = drawing.font_for(WIDTH, TALLEST), ""
        if font < SMALLEST_FONT:
            sideways = drawing.font_for(WIDTH_LAND, HEIGHT_LAND - 12 * MM)
            if sideways > font:
                font, cls = sideways, "land"
        if font < 5:
            self.problems.append(f"{env['file']}: diagram at line {tok.map[0] + 1} is too large for a page")
        if not cls and font * sum(drawing.heights) < 120 * MM:
            cls = "keep"  # short enough to stay on one page with the explanation after it
        return f'<figure class="{cls}">{drawing.svg(font, name)}{caption}</figure>\n'

    def _link(self, tok, chapter: int, file: Path) -> bool:
        """Point a link at its place in this PDF. False: the target is not in the PDF."""
        href = tok.attrGet("href")
        if re.match(r"[a-z]+:", href):
            return True
        path, _, anchor = unquote(href).partition("#")
        target = (file.parent / path).resolve() if path else file
        if target not in self.files:
            self.outside = True
            if not target.exists():
                self.problems.append(f"{file.name}: link to a file that does not exist: {href}")
            return False
        n = self.files.index(target) + 1 if path else chapter
        ident = f"c{n}-{anchor}" if anchor else f"c{n}"
        self.links.append((file.name, ident))
        tok.attrSet("href", f"#{ident}")
        return True

    def _inline(self, inline, chapter, file):
        kept, open_links = [], []
        for before, c in zip([None, *inline.children], inline.children, strict=False):
            if self.many and before and before.type == "link_open" and c.content.endswith(".md"):
                m = re.match(r"#c(\d+)", before.attrGet("href"))
                if m:  # a file name helps nobody in a book; name the chapter or the record
                    record = re.match(r"ADR-\d+", self.files[int(m[1]) - 1].name)
                    c.type, c.tag, c.content = "text", "", record[0] if record else f"chapter {m[1]}"
            if c.type == "link_open":
                open_links.append(self._link(c, chapter, file))
                if not open_links[-1]:
                    continue
            elif c.type == "link_close" and not open_links.pop():
                continue
            elif c.type == "image":
                self.problems.append(f"{file.name}: pictures are not supported yet: {c.attrGet('src')}")
            kept.append(c)
        inline.children = kept

    def _chapter(self, number: int, file: Path) -> str:
        text = file.read_text(encoding="utf8")
        if self.reading:
            if re.search(r"^## Answers\s*$", text, re.M) and "<details>" in text:
                self.problems.append(f"{file.name}: the build writes the section Answers; rename yours")
            text = collect_answers(text)
        tokens = self.md.parse(text)
        if any(t.type == "inline" and re.match(r"</?(details|summary)\b", t.content) for t in tokens):
            self.problems.append(f"{file.name}: <details> needs --style reading, a <summary> and an end")
        seen, out, i = Counter(), [], 0
        env = {"file": file.name, "head": "", "box": False}
        skip_list = False
        parts = []
        while i < len(tokens):
            t = tokens[i]
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if skip_list and t.type in ("ordered_list_open", "bullet_list_open"):
                close, level = t.type.replace("open", "close"), t.level
                while not (tokens[i].type == close and tokens[i].level == level):
                    i += 1
                i += 1
                skip_list = False
                continue
            if t.type == "hr":  # a rule between sections; the heading does this job
                if self.reading and i + 1 < len(tokens) and self.heads:
                    out.append(self._raw('<div class="turn"></div>'))
                i += 1
                continue
            if t.type == "inline":
                task = re.match(r"\[[ xX]\] ", t.content)
                if task and tokens[i - 2].type == "list_item_open":  # a box to tick
                    tokens[i - 2].attrSet("class", "task open" if task[0] == "[ ] " else "task done")
                    t.children[0].content = t.children[0].content[4:]
                self._inline(t, number, file)
                self.units.append(plain(t))
            if t.type == "heading_open":
                text = plain(nxt)
                anchor = slug(text)
                seen[anchor] += 1
                if seen[anchor] > 1:
                    anchor += f"-{seen[anchor] - 1}"
                if text.strip() in ("Contents", "Table of contents"):
                    skip_list = True  # this PDF has its own, with page numbers
                    i += 3
                    continue
                skip_list = False
                self._inline(nxt, number, file)
                level = int(t.tag[1])
                if level == 1:
                    text = re.sub(r"^(LLD|HLD|\d+) · ", "", text)
                    env["head"] = text
                    if not self.many:
                        self.title = self.title or text
                        i += 3
                        continue
                    kick, name, full = f"Chapter {number}", text, f"{number}. {text}"
                    if self.style == "records":  # "ADR-0002: title", or the index, which has no number
                        kick, name = text.split(": ", 1) if text.startswith("ADR-") else ("", text)
                        full = text
                    self.units.append(name)
                    self.heads.append((1, full, f"c{number}", html.escape(full)))
                    out.append(self._raw(f'<h1 id="c{number}"><span class="kick">{kick}</span>{html.escape(name)}</h1>'))
                    i += 3
                    continue
                shown = self.md.renderer.renderInline(nxt.children, self.md.options, env)
                bare = re.sub(r"^[\d.]+\s+", "", text)
                env["head"] = re.sub(r"\s*\[[^\]]*\]$", "", bare)
                if self.many and level == 2 and re.match(r"\d+\. ", text):
                    text, shown = (f"{number}.{re.sub(r'^(\d+)[.] ', r'\1 ', x)}" for x in (text, shown))
                ident = f"c{number}-{anchor}"
                self.units.append(text)
                self.heads.append((level, text, ident, shown))
                out.append(self._raw(f'<h{level} id="{ident}">{shown}</h{level}>'))
                i += 3
                continue
            if t.type == "paragraph_open" and not t.hidden:
                kids = [c for c in nxt.children if c.type != "text" or c.content]
                bold = [c.type for c in kids].count("strong_open")
                opening = kids[1].content if len(kids) > 1 and kids[0].type == "strong_open" else ""
                after = tokens[i + 3].type if i + 3 < len(tokens) else ""
                if opening.startswith("Contents"):
                    i += 3
                    continue
                if bold == 1 and kids[0].type == "strong_open" and kids[-1].type == "strong_close":
                    t.attrSet("class", "label")
                elif CALLOUT.fullmatch(opening.rstrip(".: ")) and t.level == 0:
                    t.attrSet("class", "note")
                elif nxt.content.rstrip().endswith(":") or after in ("fence", "table_open"):
                    t.attrSet("class", "lead")
            elif t.type == "blockquote_open":
                t.attrSet("class", "note")
                first = next((c.content for c in tokens[i + 2].children or [] if c.content), "")
                box = BOXES.get(first.strip().rstrip(".:").lower())
                if box and (self.reading or box == "practice"):
                    t.attrSet("class", f"box {box}")
                    env["box"] = True
            elif t.type == "blockquote_close":
                env["box"] = False
            elif t.type == "table_open":
                j, rows, names = i, 0, []
                while tokens[j].type != "table_close":
                    rows += tokens[j].type == "tr_open"
                    if tokens[j].type == "th_open":
                        names.append(tokens[j + 1].content)
                    j += 1
                cls = [] if any(names) else ["nohead"]
                # a table without a header row is a card of facts, which is read as one piece
                t.attrSet("class", " ".join(cls + (["short"] if rows <= (13 if cls else 6) else [])))
            elif t.type in ("fence", "code_block"):
                parts.append(self.md.renderer.render(out, self.md.options, env))
                self.units.append(t)
                parts.append(self.md.renderer.render([t], self.md.options, env))
                out = []
                i += 1
                continue
            out.append(t)
            i += 1
        parts.append(self.md.renderer.render(out, self.md.options, env))
        return "".join(parts)

    @staticmethod
    def _raw(text):
        return Token("html_block", "", 0, content=text + "\n")


def body_html(book, args, pages, new_page, snug=()) -> str:
    esc = html.escape
    deep = 1 if book.style == "records" else 2 if book.many or book.reading else 3
    entries = [h for h in book.heads if h[0] <= deep]
    top = 1 if book.many else 2
    flat = " flat" if all(h[0] == top for h in entries) else ""
    toc = "".join(
        f'<a class="l{1 if lvl == top else 2}" href="#{ident}"><span>{shown}</span>'
        f'<span class="dots"></span><span class="pg">{pages.get(ident, "00")}</span></a>'
        for lvl, _, ident, shown in ((*h[:3], re.sub(r"</?a[^>]*>", "", h[3])) for h in entries)
    )
    facts = [("Status", args.status), ("Date", args.date)]
    if book.outside:
        facts.append(("File names", "Names of files in the text refer to the project repository"))
    facts = "".join(f"<dt>{k}</dt><dd>{esc(v)}</dd>" for k, v in facts)
    name, _, rest = args.title.partition(": ")
    title = esc(name) + (f"<span>{esc(rest)}</span>" if rest else "")
    body = book.body
    for ident in new_page:
        body = re.sub(rf'(<h[23]) id="{re.escape(ident)}"', rf'\1 class="newpage" id="{ident}"', body)
    for ident in snug:
        body = body.replace(f'<h1 id="{ident}">', f'<h1 class="snug" id="{ident}">')
    # Chromium remembers the place of an element only if something links to it, hence this link
    title = f'<a class="ct" href="#start">{title}</a>'
    if book.reading:
        return (
            f'<section class="cover"><div class="kind">Learning note</div>{title}<div class="bar"></div>{book.intro}'
            f'<nav class="toc"><h2>In this note</h2>{toc}</nav></section><main id="start">{body}</main>'
        )
    return (
        f'<section class="cover"><div class="bar"></div>{title}'
        f'<div class="cs">{esc(args.subtitle)}</div><dl>{facts}</dl></section>'
        f'<nav class="toc{flat}"><h2>Contents</h2>{toc}</nav><main id="start">{body}</main>'
    )


# Runs in the page at the width of the printed text: shrink a table that is too wide, and give it a
# landscape page if that is not enough.
FIT_TABLES = """() => {
  const wide = [];
  document.querySelectorAll('main table').forEach((t, n) => {
    const over = () => t.scrollWidth > t.parentElement.clientWidth + 1 ||
      [...t.querySelectorAll('td,th')].some(c => c.scrollWidth > c.clientWidth + 1);
    for (const c of ['s1', 's2']) { if (!over()) return; t.classList.remove('s1'); t.classList.add(c); }
    if (over()) { t.classList.remove('s2'); const d = document.createElement('div');
      d.className = 'land'; t.replaceWith(d); d.append(t); wide.push(n + 1); }
  });
  return wide;
}"""


def find_browser(expected: str) -> str | None:
    """Playwright's own Chromium, or the newest one that an earlier Playwright installed."""
    if Path(expected).exists():
        return None
    cache = next((f for f in Path(expected).parents if f.name == "ms-playwright"), Path(expected))
    found = sorted(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
    return str(found[-1]) if found else None


# Keeps a heading with what follows it, and a diagram with its explanation. The browser's own rule
# for this ("break-after: avoid") is dropped too easily when several such blocks follow each other.
# A sequence diagram and its "Walk through the arrows" list share one page: the list has two columns,
# and the drawing is made up to a fifth smaller if that is what it takes.
GROUP = """([limit, full]) => {
  const sticky = e => /^H[2-4]$/.test(e.tagName) || e.matches('p.label, p.lead, figure.keep');
  const height = es => es.at(-1).getBoundingClientRect().bottom - es[0].getBoundingClientRect().top;
  document.querySelectorAll('main > h1.snug').forEach(h => {
    for (let e = h.nextElementSibling; e && e.tagName !== 'H1'; e = e.nextElementSibling) e.classList.add('snug'); });
  document.querySelectorAll('main > p').forEach(p => {
    if (height([p]) < 6 * parseFloat(getComputedStyle(p).lineHeight)) p.classList.add('whole'); });
  document.querySelectorAll('main > p.label + ol').forEach(ol => {
    const label = ol.previousElementSibling, figure = label.previousElementSibling;
    if (/^Walk through/.test(label.textContent) && figure?.matches('figure')) {
      ol.classList.add('walk'); figure.classList.add('keep');
      let intro = figure;  // a short introduction between the section and its first diagram joins them
      while (intro && !intro.matches('h3')) intro = intro.previousElementSibling;
      intro = intro?.previousElementSibling;
      if (intro?.matches('h2 + p')) intro.classList.add('lead'); } });
  for (let e = document.querySelector('main')?.firstElementChild; e; e = e.nextElementSibling) {
    if (!sticky(e)) continue;
    const run = [e];
    while (sticky(run.at(-1)) && run.at(-1).nextElementSibling &&
           !/^H[12]$/.test(run.at(-1).nextElementSibling.tagName)) run.push(run.at(-1).nextElementSibling);
    let more = run.at(-1).matches('table:not(.short), ul, ol:not(.walk), pre.long');  // may run over the page
    if (more) run.pop();
    const walk = run.at(-1).matches('ol.walk'), svg = walk && run.find(x => x.matches('figure'))?.querySelector('svg');
    if (svg && height(run) > full) {
      const h = svg.getBoundingClientRect().height, k = Math.max(0.8, 1 - (height(run) - full) / h);
      svg.style.width = k * svg.getBoundingClientRect().width + 'px'; svg.style.height = k * h + 'px';
    }
    while (run.length > 1 && height(run) > (walk ? full + 1 : limit)) { run.pop(); more = false; }
    if (run.length < 2) continue;
    const box = document.createElement('div');
    box.className = more ? 'group more' : 'group'; e.before(box); box.append(...run); e = box;
  }
}"""


# A contents list that is only a few lines too long for its page is set a little tighter.
FIT_CONTENTS = """full => {
  const toc = document.querySelector('body:not(.reading) nav.toc'), h = toc?.getBoundingClientRect().height;
  if (h > full && h < 1.17 * full) toc.classList.add('tight');
}"""


class Printer:
    def __init__(self, browser, folder: Path, title: str, style: str):
        self.style = style
        self.page = browser.new_page(viewport={"width": round(WIDTH / 0.75), "height": 1000})
        self.folder, self.title = folder, title
        self.css = (HERE / "build_pdf.css").read_text(encoding="utf8")

    def print(self, body: str, name: str, extra_css="") -> pymupdf.Document:
        source = self.folder / f"{name}.html"
        source.write_text(
            f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(self.title)}'
            f"</title><style>{self.css}{extra_css}</style></head><body class={self.style}>{body}</body></html>",
            encoding="utf8",
        )
        self.page.goto(source.as_uri())
        self.page.evaluate("document.fonts.ready")
        self.page.evaluate(FIT_TABLES)
        self.page.evaluate(FIT_CONTENTS, 0.985 * HEIGHT / 0.75)
        self.page.evaluate(GROUP, [0.8 * HEIGHT / 0.75, 0.985 * HEIGHT / 0.75])
        out = self.folder / f"{name}.pdf"
        self.page.pdf(path=str(out), prefer_css_page_size=True, print_background=True, outline=True, tagged=True)
        return pymupdf.open(out)


def squeeze(text: str) -> str:
    return re.sub(r"[\s\u00ad\ufffd]+", "", text)  # U+FFFD cannot be read back from a PDF


def text_lines(page, all_text=False):
    """(top, bottom, size, text, right edge) of each line between page header and footer."""
    found = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"])
            _, y0, x1, y1 = line["bbox"]
            if text.strip() and (all_text or (y0 > 17 * MM and y1 < page.rect.height - 14.5 * MM)):
                found.append((y0, y1, max(s["size"] for s in line["spans"]), text, x1))
    return sorted(found)


def filled(page) -> float:
    """How much of the height for text is used."""
    return (max((x[1] for x in text_lines(page)), default=25 * MM) - 25 * MM) / HEIGHT


def places(doc, book):
    """id -> (page number from 1, distance from the top) of the start and of every heading."""
    names = doc.resolve_names()
    found = {}
    for ident in ["start", *(h[2] for h in book.heads)]:
        if ident in names:  # Chromium names only the headings that some link points to
            n = names[ident]["page"]
            found[ident] = (n + 1, doc[n].rect.height - names[ident]["to"][1])
    return found


def layout(printer, book, args):
    """Print until the page numbers in the table of contents are the real ones."""
    pages, new_page, snug = {}, {"c1-answers"} if book.reading else set(), set()
    in_flow = set()  # sections that were moved to a new page and left the page before nearly empty
    for _ in range(20):
        doc = printer.print(body_html(book, args, pages, new_page, snug), "body")
        where = places(doc, book)
        now = {ident: p for ident, (p, _) in where.items()}
        top = 1 if book.many else 2
        # A main section starts on a new page if it would start in the last third of this one, or
        # if only its introduction fits here and its first subsection does not.
        late = set()
        height = doc[0].rect.height
        for (lvl, _, ident, _), after in zip(book.heads, [*book.heads[1:], None], strict=True):
            if lvl != 2 or top != 2 or ident not in where:
                continue
            page, y = where[ident]
            parted = after and after[0] == 3 and where.get(after[2], (page, 0))[0] > page
            if y > 0.66 * height or (parted and y > 0.45 * height):
                late.add(ident)
        late -= new_page | in_flow
        if now == pages and not late:
            wasted = {i for i in new_page - {"c1-answers"} if filled(doc[now[i] - 2]) < 0.3}
            if wasted:
                new_page -= wasted
                in_flow |= wasted
                continue
            # A chapter that ends with a few lines on a page of their own is set a little tighter.
            starts = [(ident, now[ident]) for lvl, _, ident, _ in book.heads if lvl == 1] if book.many else []
            ends = [p - 1 for _, p in starts[1:]] + [len(doc)] * bool(starts)
            spill = {i for (i, p), end in zip(starts, ends, strict=True) if end > p and filled(doc[end - 1]) < 0.25}
            if spill <= snug:
                return doc, now
            snug |= spill
        pages = now
        new_page |= late
    sys.exit("the page numbers did not settle")


def stamp(printer, doc, book, args, pages):
    """Add the running header and the page number."""
    top = 1 if book.many else 2
    mains = [(pages[i], text) for lvl, text, i, _ in book.heads if lvl == top]
    first = pages["start"]
    boxes = []
    for n, page in enumerate(doc, 1):
        starts = [text for p, text in mains if p == n]
        before = [text for p, text in mains if p < n]
        section = "Contents" if n < first else starts[0] if starts else before[-1] if before else "Introduction"
        inner = "" if n == 1 else (
            f'<div class="top"><span>{html.escape(args.title.partition(": ")[0])}</span><b>{html.escape(section)}</b></div>'
            f'<div class="bot"><span>{html.escape(args.status)} · {html.escape(args.date)}</span><b>{n}</b></div>'
        )
        kind = "l" if page.rect.width > page.rect.height else "p"
        boxes.append(f'<section class="pagebox {kind}">{inner}</section>')
    css = (
        "@page{margin:0} @page flat{size:A4 landscape;margin:0}"
        ".p{width:210mm;height:296.9mm} .l{width:297mm;height:209.9mm;page:flat}"
    )
    marks = printer.print("".join(boxes), "marks", css)
    if len(marks) != len(doc):
        sys.exit(f"{len(marks)} page headers for {len(doc)} pages")
    for n in range(1, len(doc)):
        doc[n].show_pdf_page(doc[n].rect, marks, n)


def check(doc, book, pages) -> tuple[list[str], list[str]]:
    errors, remarks = list(book.problems), []
    ids = {ident for _, _, ident, _ in book.heads} | {"c1"}
    errors += [f"{f}: link to a heading that does not exist: #{i}" for f, i in book.links if i not in ids]

    first = pages["start"] - 1
    texts = []
    for page in doc.pages(0 if book.reading else first):
        clip = pymupdf.Rect(0, 17 * MM, page.rect.width, page.rect.height - 14.5 * MM)
        texts.append(squeeze(page.get_text(clip=clip)))
    whole = "".join(texts)

    def present(text):
        text = squeeze(text)
        if text in whole:
            return True
        # a paragraph may run over a page break, where a repeated table header can come between
        return any(
            any(a.endswith(text[:k]) or text[:k] in a for a in texts) and text[k:] in whole
            for k in range(1, len(text))
        )

    bag = Counter(whole)
    drawn_text = Counter()
    for unit in book.units:
        if isinstance(unit, str):
            if unit.strip() and not present(unit):
                errors.append(f"text missing from the PDF: {unit[:90]!r}")
            continue
        words = "".join(" " if ch in DRAWN else ch for ch in unit.content).split()
        squeezed = "".join(texts).replace(WRAP, "")
        errors += [f"text missing from a diagram or code block: {w!r}" for w in words if w not in squeezed]
        drawn_text.update("".join(words))
    if any(bag[c] < n for c, n in drawn_text.items() if c != WRAP):
        errors.append("a diagram or code block has lost characters")

    wanted = {squeeze(text) for _, text, _, _ in book.heads}
    body_size = 12.3 if book.reading else 10.5  # a heading is larger; a table may use the same words
    for n, page in enumerate(doc, 1):
        limit = page.rect.width - 22 * MM + 1.5
        lines = text_lines(page)
        if any(x[4] > limit for x in text_lines(page, all_text=True) if x[0] < 17 * MM):
            errors.append(f"page {n}: the running header is too long")
        errors += [f"page {n}: text past the right margin: {x[3][:60]!r}" for x in lines if x[4] > limit]
        for d in page.get_drawings():
            if d["rect"].x1 > limit + 1 and d["rect"].width < page.rect.width - 5:
                errors.append(f"page {n}: a line or box runs past the right margin")
                break
        if n <= first or not lines:
            continue
        last = lines[-1]
        if last[2] > body_size and squeeze(last[3]) in wanted:
            errors.append(f"page {n}: heading alone at the foot: {last[3]!r}")
        used = filled(page)
        if used < 0.55 and not book.reading:
            remarks.append(f"page {n} is {used:.0%} full")
        for link in page.get_links():
            if link["kind"] == pymupdf.LINK_URI and link["uri"].startswith("file:"):
                errors.append(f"page {n}: link to a local file")
            elif link["kind"] != pymupdf.LINK_URI and link.get("page", -1) < 0:
                errors.append(f"page {n}: link that goes nowhere")
    for _, text, ident, _ in book.heads:
        if ident in pages and squeeze(text) not in squeeze(doc[pages[ident] - 1].get_text()):
            errors.append(f"contents: {text!r} is not on page {pages[ident]}")
    return errors, remarks


def main():
    today = datetime.date.today()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path, help="Markdown files, in reading order")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--style", choices=["book", "records", "reading"], default="book")
    ap.add_argument("--title", help="default: the first heading of a single file")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--status", default="As built")
    ap.add_argument("--date", default=f"{today.day} {today:%B %Y}")
    ap.add_argument("--images", type=Path, help="also save every page as a picture in this folder")
    args = ap.parse_args()

    book = Book(args.files, args.style)
    if not book.heads or (book.reading and (book.many or "<h2 " not in book.body)):
        sys.exit(f"{args.files[0]}: a document needs a ## heading, and --style reading takes one file")
    if book.reading:
        args.status = "Learning note"
    args.title = args.title or book.title or args.files[0].stem
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=find_browser(p.chromium.executable_path))
        printer = Printer(browser, Path(tmp), args.title, args.style)
        doc, pages = layout(printer, book, args)
        stamp(printer, doc, book, args, pages)
        browser.close()
        doc.set_metadata({"title": args.title, "subject": args.subtitle, "creator": "docs/tools/build_pdf.py"})
        errors, remarks = check(doc, book, pages)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(args.out, garbage=4, deflate=True)

    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
        for old in args.images.glob("p[0-9][0-9][0-9].png"):
            old.unlink()
        with pymupdf.open(args.out) as saved:
            for n, page in enumerate(saved, 1):
                page.get_pixmap(dpi=80).save(args.images / f"p{n:03d}.png")
    print(f"{args.out}: {len(doc)} pages, {book.figures} diagrams, {args.out.stat().st_size // 1024} KB")
    for line in remarks:
        print("  note:", line)
    for line in errors:
        print("  ERROR:", line)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
