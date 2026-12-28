# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1", "uharfbuzz==0.57.0"]
# ///
"""Draw the pictures of README.md, the front page of the repository, from the exported data.

    uv run --script docs/tools/readme_pictures.py            writes docs/readme/*.svg
    uv run --script docs/tools/readme_pictures.py --check    writes nothing; fails if a picture is old

Every figure comes from the files that the website shows (frontend/src/data, public/recordings), the
colours from its tokens.css, the letters from its two typefaces. So `npm install` in frontend/ must
have run once. The same input gives the same bytes.

How a picture is made, and why:
- One file for light and one for dark. GitHub picks one through <picture> in the README.
- Two drawings in one file, `wide` and `phone`. A picture that is shrunk to a phone has letters
  nobody can read. An SVG can ask how wide it is shown, so it swaps the drawing by itself.
- Letters are outlines. An image may not load a font, and some browsers also refuse one that is
  embedded. Each piece of text keeps its words in an aria-label; the test reads the figures there.
- The finished picture is the normal state, and motion is added to it. A viewer without animation,
  or with reduced motion, therefore sees the end of the story.
To add a picture, write a function like `design` and add it to PICTURES.
"""

import argparse
import datetime
import io
import json
import re
import sys
from html import escape
from itertools import pairwise
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/readme"
SITE = ROOT / "frontend"
FONTS = {"sans": "@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2",
         "mono": "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2"}
WIDE, PHONE = 830, 326  # GitHub's column on a desktop, and on a phone of 360 px
SWAP_AT = 600  # shown narrower than this, a picture uses its phone drawing
EASE = "cubic-bezier(.4,0,.2,1)"
NUMBER_WORDS = "No One Two Three Four Five Six Seven Eight Nine Ten".split()

# What each change is called in the chart. The order is by result, so it is not set here.
CHANGES = {"small_chunks": "Smaller chunks", "with_decompose": "Split the question",
           "keyword_any_words": "Any word may match", "with_dedup": "Leave out repeats",
           "child_chunks": "Very small chunks", "with_rerank": "Rerank the results",
           "meaning_only": "Search by meaning only", "keyword_learned_sparse": "Learned word weights",
           "with_multi_query": "Several wordings", "with_hyde": "An imagined answer (HyDE)"}


# ---------------------------------------------------------------- data

def load(path: str) -> dict:
    return json.loads((SITE / path).read_text())


def day(iso: str) -> str:
    date = datetime.date.fromisoformat(iso[:10])
    return f"{date.day} {date:%b} {date.year}"


def answer_of(recording: dict) -> dict:
    """The words of the first picture. It stops if the recording is not what the picture says."""
    trace = recording["response"]["trace"]
    result = trace["numbers"][0]["result"]
    filing = recording["filings"][result["citation"]["accession"]]
    years = {(c["ticker"], y["label"]): y for c in load("src/data/corpus.json")["companies"]
             for y in c["fiscal_years"]}
    year = years[result["ticker"], result["citation"]["period"]]
    if trace["routing"]["route"] != "metric" or trace["llm_calls"] or result["computation"]:
        raise SystemExit("the recorded answer is no longer a plain lookup; draw another story")
    return {"value": f"${int(result['value']) // 10**6:,} million", "raw": f"{int(result['value']):,}",
            "as_of": day(recording["request"]["as_of"]), "public": day(filing["public_at"]),
            "form": filing["form"], "company": filing["company"],
            "period": f"{day(year['start'])} to {day(year['end'])}",
            "year": result["citation"]["period"]}


def changes_of(results: dict) -> list[dict]:
    """Each change against the baseline, on where the first right section stands (MRR)."""
    rows = []
    for row in results["rows"]:
        if row["compared_with"] != "today" or row["mode"] != "search_only":
            continue
        found = row["comparisons"]["mrr"]
        rows.append({"name": CHANGES[row["configuration"]], "won": len(found["better"]),
                     "lost": len(found["worse"]), "tied": found["same"], "questions": row["questions"],
                     "luck": found["chance_by_luck"], "passes": found["verdict"] in ("better", "worse")})
    return sorted(rows, key=lambda r: (r["lost"] - r["won"], r["luck"], r["name"]))


# ---------------------------------------------------------------- drawing

def colours(dark: bool) -> dict[str, str]:
    pairs = re.findall(r"--([\w-]+): light-dark\((#\w+), (#\w+)\)", (SITE / "src/styles/tokens.css").read_text())
    return {name: (night if dark else light) for name, light, night in pairs}


def short(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") or "0"


class Letters:
    """Shapes text with the site's typefaces and gives its outlines."""

    def __init__(self) -> None:
        self.faces = {}
        for name, path in FONTS.items():
            file = SITE / "node_modules" / path
            if not file.exists():
                raise SystemExit(f"{file} is missing. Run `npm install` in frontend/ first.")
            font, raw = TTFont(file, recalcTimestamp=False), io.BytesIO()
            font.flavor = None
            font.save(raw)
            self.faces[name] = hb.Face(raw.getvalue())

    def shape(self, text: str, size: float, weight: int, face: str) -> tuple[list[tuple[str, float, str]], float]:
        """[(key, x, outline)] in font units, and the width in pixels."""
        font = hb.Font(self.faces[face])
        font.set_variations({"wght": weight})
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        hb.shape(font, buffer, {"kern": True})
        glyphs, x = [], 0
        for info, place in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
            if info.codepoint == 0:
                raise SystemExit(f"the {face} typeface has no letter for something in {text!r}")
            pen = SVGPathPen(None, ntos=lambda v: str(round(v)))
            font.draw_glyph_with_pen(info.codepoint, pen)
            glyphs.append((f"{face}{weight}-{info.codepoint}", x + place.x_offset, pen.getCommands()))
            x += place.x_advance
        return glyphs, x * size / self.faces[face].upem


class Picture:
    def __init__(self, letters: Letters, dark: bool, height: int, title: str) -> None:
        self.letters, self.c, self.height, self.title = letters, colours(dark), height, title
        self.outlines: dict[str, tuple[str, str]] = {}
        self.parts: list[str] = []
        self.style: list[str] = []
        self.motion: list[str] = []

    # --- marks

    def add(self, markup: str) -> None:
        self.parts.append(markup)

    def width(self, text: str, size: float, weight: int = 400, face: str = "sans") -> float:
        return self.letters.shape(text, size, weight, face)[1]

    def text(self, x: float, y: float, text: str, size: float, weight: int = 400, ink: str = "ink",
             anchor: str = "start", face: str = "sans") -> float:
        """Write on the baseline y. Returns where the text ends."""
        glyphs, width = self.letters.shape(text, size, weight, face)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        uses = []
        for key, offset, outline in glyphs:
            if outline:
                name, _ = self.outlines.setdefault(key, (f"g{len(self.outlines)}", outline))
                uses.append(f'<use href="#{name}"' + (f' x="{short(offset)}"' if offset else "") + "/>")
        scale = f"{size / self.letters.faces[face].upem:.5f}"
        self.add(f'<g aria-label="{escape(text)}" fill="{self.c[ink]}" '
                 f'transform="translate({short(x)} {short(y)}) scale({scale} -{scale})">{"".join(uses)}</g>')
        return x + width

    def rect(self, x: float, y: float, w: float, h: float, fill: str = "surface", stroke: str | None = "line-strong",
             thick: float = 1.4, round_: float = 4) -> None:
        edge = f' stroke="{self.c[stroke]}" stroke-width="{thick}"' if stroke else ""
        self.add(f'<rect x="{short(x)}" y="{short(y)}" width="{short(w)}" height="{short(h)}" rx="{round_}" '
                 f'fill="{self.c.get(fill, fill)}"{edge}/>')

    def path(self, points: list[tuple[float, float]], stroke: str = "line-strong", thick: float = 1.4,
             bend: float = 8, extra: str = "") -> None:
        """A line through right-angled points, with round corners."""
        d = [f"M{short(points[0][0])} {short(points[0][1])}"]
        for before, corner, after in zip(points, points[1:], points[2:], strict=False):
            near, far = (towards(corner, end, bend) for end in (before, after))
            d.append(f"L{short(near[0])} {short(near[1])}Q{short(corner[0])} {short(corner[1])} "
                     f"{short(far[0])} {short(far[1])}")
        d.append(f"L{short(points[-1][0])} {short(points[-1][1])}")
        self.add(f'<path d="{"".join(d)}" fill="none" stroke="{self.c[stroke]}" stroke-width="{thick}"{extra}/>')

    def arrow(self, points: list[tuple[float, float]], both: bool = False, stroke: str = "line-strong",
              thick: float = 1.4, head: float = 6) -> None:
        self.path(points, stroke, thick)
        for tip, back in [(points[-1], points[-2])] + ([(points[0], points[1])] if both else []):
            base = towards(tip, back, head)
            dx, dy = (tip[1] - base[1]) * 0.55, (tip[0] - base[0]) * 0.55
            self.add(f'<path d="M{short(tip[0])} {short(tip[1])}L{short(base[0] + dx)} {short(base[1] + dy)}'
                     f'L{short(base[0] - dx)} {short(base[1] - dy)}Z" fill="{self.c[stroke]}"/>')

    # --- the site's own signs

    def stamp(self, x: float, y: float, text: str, size: float = 13, pad: float = 8, anchor: str = "start") -> float:
        """A date is always a red stamp, and nothing else is red. y is the baseline of the text."""
        width = self.width(text, size, 500, "mono")
        x -= width + 2 * pad if anchor == "end" else 0
        self.rect(x, y - size * 1.12, width + 2 * pad, size * 1.62, "surface", "time", 1.3, 2)
        self.text(x + pad, y, text, size, 500, "time", face="mono")
        return x + width + 2 * pad

    def badge(self, x: float, y: float, lane: str, size: float = 20) -> None:
        """The letter of a lane, in the shape it has on the site. (x, y) is the middle."""
        half = size / 2
        self.rect(x - half, y - half, size, size, "surface", lane, 1.6, {"numbers": 1.5, "graph": half}.get(lane, 4))
        self.text(x, y + size * 0.24, lane[0].upper(), size * 0.66, 700, lane, "middle")

    def lane_box(self, x: float, y: float, w: float, h: float, lane: str) -> None:
        self.rect(x, y, w, h, "surface", lane, 1.8, {"numbers": 0, "graph": 14}.get(lane, 4))
        if lane == "agent":
            self.rect(x + 3.5, y + 3.5, w - 7, h - 7, "none", lane, 1, 2)
        if lane == "text":
            for n in range(int((h - 12) // 9) + 1):
                self.path([(x, y + 7 + 9 * n), (x + 5, y + 7 + 9 * n)], lane, 1.2)

    # --- groups

    def group(self, name: str, scale: float = 1) -> "Group":
        return Group(self, f'<g class="{name}"' + (f' transform="scale({scale:.4f})"' if scale != 1 else "") + ">")

    def appears(self, name: str, at: float, lasts: float = 0.45) -> "Group":
        """What is drawn inside stays hidden until `at` seconds."""
        if f".{name}{{" not in "".join(self.motion):
            self.motion.append(f".{name}{{animation:show {lasts}s ease-out {short(at)}s both}}")
        return self.group(name)

    def svg(self) -> str:
        defs = "".join(f'<path id="{name}" d="{d}"/>' for name, d in self.outlines.values())
        motion = "".join(self.motion)
        if motion:
            motion = f"@media(prefers-reduced-motion:no-preference){{@keyframes show{{from{{opacity:0}}}}{motion}}}"
        style = f".phone{{display:none}}@media(max-width:{SWAP_AT}px){{.wide{{display:none}}.phone{{display:inline}}}}"
        style += "".join(self.style)
        panel = (f'<rect x=".5" y=".5" width="{WIDE - 1}" height="{self.height - 1}" rx="8" '
                 f'fill="{self.c["page"]}" stroke="{self.c["line"]}"/>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDE}" height="{self.height}" '
                f'viewBox="0 0 {WIDE} {self.height}" role="img" aria-labelledby="t">\n'
                f'<!-- Drawn by docs/tools/readme_pictures.py from the exported data. Do not edit. -->\n'
                f'<title id="t">{escape(self.title)}</title>\n<style>{style}{motion}</style>\n<defs>{defs}</defs>\n'
                f"{panel}\n" + "\n".join(self.parts) + "\n</svg>\n")


class Group:
    def __init__(self, picture: Picture, opening: str) -> None:
        self.picture, self.opening = picture, opening

    def __enter__(self) -> None:
        self.picture.add(self.opening)

    def __exit__(self, *_: object) -> None:
        self.picture.add("</g>")


def towards(start: tuple[float, float], end: tuple[float, float], step: float) -> tuple[float, float]:
    """The point `step` away from start, on the straight line to end."""
    length = abs(end[0] - start[0]) + abs(end[1] - start[1])
    part = min(step / length, 0.5) if length else 0
    return start[0] + (end[0] - start[0]) * part, start[1] + (end[1] - start[1]) * part


# ---------------------------------------------------------------- picture 1: a question travels

def travel(picture: Picture, name: str, stops: list[tuple[float, float, float]], thick: float, below: float = 0) -> None:
    """Draw the lit line through the stops (second, x, y), and make it grow at the pace of the token.

    The class `name`-token gets the same stops as a movement, so both are always at the same place.
    `below` keeps the token off the date stamp at the start.
    """
    points = [stops[0][1:]]
    for _, x, y in stops[1:]:
        if (x, y) != points[-1]:
            points.append((x, y))
    total, end = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in pairwise(points)), stops[-1][0]
    picture.path(points, "numbers", thick, bend=0, extra=f' stroke-linejoin="round" class="{name}-line"')
    line, token, done = [], [], 0.0
    for i, (second, x, y) in enumerate(stops):
        if i:
            done += abs(x - stops[i - 1][1]) + abs(y - stops[i - 1][2])
        at = f"{second / end * 100:.1f}%"
        line.append(f"{at}{{stroke-dashoffset:{short(total - done)};animation-timing-function:{EASE}}}")
        token.append(f"{at}{{transform:translate({short(x)}px,{short(max(y, below))}px);"
                     f"animation-timing-function:{EASE}}}")
    picture.motion += [
        f"@keyframes {name}-line{{{''.join(line)}}}@keyframes {name}-token{{{''.join(token)}}}",
        f".{name}-line{{stroke-dasharray:{short(total)};animation:{name}-line {end}s both}}",
        f".{name}-token{{animation:{name}-token {end}s both}}"]


def question(picture: Picture, data: dict) -> None:
    a, asked = data["answer"], data["recording"]["request"]["question"].replace("'", "’")
    lanes = [("agent", "Agent", "plans several steps, code does the sums"),
             ("text", "Text", "searches what the filings say"),
             ("graph", "Graph", "who supplies or competes with whom")]
    # The token exists only while it moves. It is gone once it is in the answer.
    picture.style.append(".last{opacity:0}")
    picture.motion.append("@keyframes gone{from{opacity:1}to{opacity:0}}")

    with picture.group("wide"):
        picture.text(36, 60, f"“{asked}”", 25, 690)
        ends = picture.stamp(36, 95, f"as of {a['as_of']}", 14)
        picture.text(ends + 14, 95, "Nothing published after this day may be used.", 14.5, 400, "quiet")

        for n, (lane, label, note) in enumerate(lanes):
            y = 240 + 38 * n
            picture.path([(168, 178), (168, y), (196, y)], "line-strong", 1.6, 12)
            picture.badge(206, y, lane, 21)
            ends = picture.text(226, y + 5, label, 15, 650)
            ends = picture.text(ends + 9, y + 5, note, 14, 400, "quiet")
            picture.path([(ends + 12, y), (740, y)], lane, 1.6)
        picture.path([(150, 178), (768, 178), (768, 352)], "line-strong", 1.6, 0)
        stops = [(0.0, 105, 104), (0.7, 105, 104), (1.3, 105, 178), (1.8, 105, 178), (2.5, 324, 178), (3.0, 324, 178),
                 (3.6, 538, 178), (4.1, 538, 178), (4.7, 704, 178), (5.2, 704, 178), (5.5, 768, 178), (6.1, 768, 356)]
        travel(picture, "wide", stops, 4, below=127)
        picture.rect(36, 150, 114, 56, "surface", "numbers", 2)
        picture.text(50, 175, "Router", 16, 650)
        picture.text(50, 194, "picks a lane", 13, 400, "quiet")
        picture.rect(190, 165, 46 + picture.width("Numbers", 15, 650), 26, "page", None)
        picture.badge(206, 178, "numbers", 21)
        picture.text(226, 183, "Numbers", 15, 650)

        found = [(324, "Fiscal year", 2.5, a["period"]), (538, "Tagged figure", 3.6, f"{a['raw']} USD"),
                 (704, "Public since", 4.7, None)]
        for n, (x, label, at, value) in enumerate(found):
            picture.add(f'<circle cx="{x}" cy="178" r="6.5" fill="{picture.c["surface"]}" '
                        f'stroke="{picture.c["numbers"]}" stroke-width="3"/>')
            picture.text(x - 6, 134, label, 13, 400, "quiet")
            with picture.appears(f"s{n}", at):
                if value:
                    picture.text(x - 6, 155, value, 14, 650)
                else:
                    picture.stamp(x - 6, 155, a["public"], 12.5, 6)

        picture.rect(36, 352, 758, 116, "surface", "line", 1.2, 5)
        picture.rect(36, 352, 5, 116, "numbers", None, 0, 2)
        picture.text(62, 384, f"{a['company']}’s net sales, fiscal year {a['year'][2:]}", 14, 400, "quiet")
        for n, label in enumerate(("Source", "Public since", "Model used")):
            picture.text(512, 385 + 30 * n, label, 14, 400, "quiet")
        with picture.appears("card", 6.0, 0.6):
            picture.text(61, 437, a["value"], 47, 700)
            picture.text(616, 385, f"Annual report ({a['form']})", 14, 650)
            picture.stamp(616, 415, a["public"], 12.5, 6)
            picture.text(616, 445, "none", 14, 650)
        token(picture, "wide", f"net sales, {a['year']}", a["value"], 3.8, 6.1)

    with picture.group("phone", WIDE / PHONE):
        cut = asked.index(" for ")
        picture.text(14, 25, f"“{asked[:cut]}", 13.4, 690)
        picture.text(14, 43, f"{asked[cut + 1:]}”", 13.4, 690)
        picture.stamp(196, 42.5, f"as of {a['as_of']}", 11, 5)
        for n, (lane, label, _) in enumerate(lanes):
            y = 98 + 13.5 * n
            picture.path([(68, 71), (68, y), (76, y)], "line-strong", 1.2, 5)
            picture.path([(picture.text(80, y + 4, label, 11.2, 650) + 6, y), (290, y)], lane, 1.2)
        picture.path([(62, 71), (302, 71), (302, 136)], "line-strong", 1.2, 0)
        stops = [(0.0, 36, 50), (0.7, 36, 50), (1.3, 36, 71), (1.8, 36, 71), (2.5, 156, 71), (3.0, 156, 71),
                 (3.6, 211, 71), (4.1, 211, 71), (4.7, 266, 71), (5.2, 266, 71), (5.5, 302, 71), (6.1, 302, 138)]
        travel(picture, "phone", stops, 2.6)
        picture.rect(12, 59, 50, 24, "surface", "numbers", 1.5, 3)
        picture.text(37, 75, "Router", 11.4, 650, anchor="middle")
        picture.rect(76, 63, picture.width("Numbers", 11.2, 650) + 10, 16, "page", None)
        picture.text(80, 75, "Numbers", 11.2, 650)
        for x, label in ((156, "year"), (211, "figure"), (266, "date")):
            picture.add(f'<circle cx="{x}" cy="71" r="3.6" fill="{picture.c["surface"]}" '
                        f'stroke="{picture.c["numbers"]}" stroke-width="2"/>')
            picture.text(x, 87, label, 11.2, 400, "quiet", "middle")
        picture.rect(12, 137, 302, 49, "surface", "line", 1, 3)
        picture.rect(12, 137, 3, 49, "numbers", None, 0, 1)
        with picture.appears("card", 6.0, 0.6):
            picture.text(23, 161, a["value"], 22.5, 700)
            ends = picture.text(23, 178, f"{a['company']}’s {a['form']}, public since ", 11.2, 400, "quiet")
            picture.text(ends + 3, 178, a["public"], 11.2, 650, "time")
        with picture.group("phone-token"):
            with picture.group("last"):
                picture.add(f'<circle r="5" fill="{picture.c["numbers"]}"/>')


def token(picture: Picture, name: str, asks: str, brings: str, turns: float, arrives: float) -> None:
    """The travelling label: what is looked for, and from the second `turns` on what was found."""
    picture.motion += [f".asks{{animation:gone .2s {turns}s both}}.brings{{animation:show .2s {turns}s both}}",
                       f".last{{animation:gone .3s {arrives}s both}}"]
    with picture.group(f"{name}-token"), picture.group("last"):
        for part, words in (("asks", asks), ("brings", brings)):
            half = picture.width(words, 13.5, 650) / 2 + 11
            with picture.group(part):
                picture.rect(-half, -14, 2 * half, 28, "numbers", None, 0, 5)
                picture.text(0, 4.8, words, 13.5, 650, "on-lane", "middle")


# ---------------------------------------------------------------- picture 2: the design

def design(picture: Picture, data: dict) -> None:
    counts, chunks = data["corpus"]["counts"], data["corpus"]["chunk_sets"][0]
    filings, figures = f"{counts['filings_used']} filings", f"{counts['facts']:,} tagged figures"
    passages = f"{chunks['chunks']:,} passages"
    with picture.group("wide"):
        def box(x: float, y: float, w: float, h: float, name: str, note: str = "") -> None:
            picture.rect(x, y, w, h)
            picture.text(x + 16, y + (24 if note else h / 2 + 5), name, 15.5, 650)
            picture.text(x + 16, y + 43, note, 13.2, 400, "quiet")

        picture.arrow([(415, 82), (415, 112)], both=True)
        picture.arrow([(318, 139), (230, 139)])
        picture.arrow([(512, 139), (600, 139)])
        for x in (105, 290, 525, 741):
            picture.arrow([(415, 166), (415, 189), (x, 189), (x, 212)])
        for x, end in ((290, 364), (500, 364), (105, 456), (625, 456), (741, 456)):
            picture.arrow([(x, 326), (x, end)], both=True)
        picture.arrow([(186, 269), (206, 269)], both=True, head=5)
        picture.arrow([(374, 269), (394, 269)], both=True, head=5)

        box(185, 24, 460, 58, "Your question, with a date", "Back comes an answer with its source, or a clear no")
        picture.stamp(629, 48, "as of this day", 12.5, anchor="end")
        box(24, 112, 206, 54, "Refuse, or ask back", "Out of scope, or unclear")
        box(318, 112, 194, 54, "Router", "Fixed rules pick one lane")
        box(600, 112, 206, 54, "Trace", "One record of every step")

        lanes = [("numbers", 24, 162, ["Exact lookups in", "tagged figures.", "No model."]),
                 ("agent", 206, 168, ["A model plans the", "steps. Code runs", "them. Off by default."]),
                 ("graph", 676, 130, ["Links that", "carry a quote.", "Off by default."])]
        for lane, x, w, notes in lanes:
            picture.lane_box(x, 212, w, 114, lane)
            picture.badge(x + 25, 236, lane)
            picture.text(x + 42, 241.5, f"{lane.capitalize()} lane", 15, 650)
            for n, note in enumerate(notes):
                picture.text(x + 15, 266 + 18 * n, note, 13.2, 400, "quiet")
        picture.lane_box(394, 212, 262, 114, "text")
        picture.badge(421, 236, "text")
        picture.text(438, 241.5, "Text lane", 15, 650)
        picture.text(514, 241.5, "in six stages", 13.2, 400, "quiet")
        for n, stage in enumerate(("rewrite", "search", "rerank", "context", "generate", "check")):
            x, y = 411 + 79 * (n % 3), 257 + 31 * (n // 3)
            picture.rect(x, y, 71, 24, "surface", "line-strong", 1, 2)
            picture.text(x + 35.5, y + 16.5, stage, 13, 500, anchor="middle")

        box(206, 364, 384, 54, "Model gateway", "The only door to a model: embedder, reranker, LLM")
        box(24, 456, 782, 56, "PostgreSQL with pgvector", "Figures, calendars, passages and vectors, each with the day it became public")
        picture.stamp(790, 489, "nothing after that day", 12.5, anchor="end")
        picture.text(24, 558, "Loaded before", 13.2, 400, "quiet")
        picture.text(24, 575, "any question", 13.2, 400, "quiet")
        for x, w, words in ((136, 200, figures), (392, 150, filings), (598, 208, passages)):
            picture.rect(x, 544, w, 36, "surface", "line-strong", 1, 3)
            picture.text(x + w / 2, 567, words, 14, 650, anchor="middle")
        picture.arrow([(392, 562), (336, 562)])
        picture.arrow([(542, 562), (598, 562)])
        for x in (236, 702):
            picture.arrow([(x, 544), (x, 512)])

    with picture.group("phone", WIDE / PHONE):
        def small(x: float, y: float, w: float, h: float, name: str) -> None:
            picture.rect(x, y, w, h, thick=1, round_=3)
            picture.text(x + w / 2, y + h / 2 + 4, name, 11.4, 650, anchor="middle")

        for points in ([(163, 31), (163, 43)], [(126, 54), (104, 54)], [(200, 54), (240, 54)]):
            picture.arrow(points, head=4, thick=1)
        for x in (46, 124, 202, 280):
            picture.arrow([(163, 65), (163, 74), (x, 74), (x, 84)], head=4, thick=1)
        for x, end in ((124, 137), (190, 137), (46, 176), (228, 176), (280, 176)):
            picture.arrow([(x, 122), (x, end)], both=True, head=4, thick=1)
        picture.arrow([(163, 212), (163, 199)], head=4, thick=1)
        small(68, 9, 190, 22, "Question and its date")
        small(10, 43, 94, 22, "Refuse or ask")
        small(126, 43, 74, 22, "Router")
        small(240, 43, 76, 22, "Trace")
        for x, lane, note in ((10, "numbers", "no model"), (88, "agent", "plans"), (166, "text", "searches"),
                              (244, "graph", "links")):
            picture.lane_box(x, 84, 72, 38, lane)
            picture.text(x + 36, 100, lane.capitalize(), 11.4, 650, anchor="middle")
            picture.text(x + 36, 114, note, 11, 400, "quiet", "middle")
        small(88, 137, 128, 22, "Model gateway")
        small(10, 176, 306, 23, "PostgreSQL, read up to that date")
        ends = picture.text(20, 225, "Loaded: ", 11, 400, "quiet")
        picture.text(ends + 3, 225, f"{filings}, {figures}", 11, 650)


# ---------------------------------------------------------------- picture 3: one figure, two dates

def dates(picture: Picture, data: dict) -> None:
    """Which stored figure is seen on which day. The length of a bar is time."""
    first, second = data["figures"]
    start, end = datetime.date(2023, 5, 1), datetime.date(2025, 6, 1)

    def at(iso: str, left: float, right: float) -> float:
        return left + (right - left) * (datetime.date.fromisoformat(iso[:10]) - start).days / (end - start).days

    def bars(left: float, right: float, y: float, h: float, size: float) -> tuple[float, float]:
        a, b = at(first["public_at"], left, right), at(second["public_at"], left, right)
        for x, to, figure in ((a, b - 3, first), (b, right, second)):
            picture.rect(x, y, to - x, h, "surface", "numbers", round(size / 13, 1), 0)
            picture.text((x + to) / 2, y + h / 2 + size * 0.36, figure["display"], size, 700, anchor="middle")
        return a, b

    with picture.group("wide"):
        picture.text(32, 46, "One period, two right answers", 20, 700)
        picture.text(32, 70, "Johnson & Johnson’s revenue for the first half of 2023, as it was known on each day",
                     14, 400, "quiet")
        picture.text(32, 121, "not public", 13, 400, "quiet")
        picture.text(32, 138, "yet", 13, 400, "quiet")
        notes = "the first report", "revised, after a business was separated"
        for x, figure, note in zip(bars(32, 798, 96, 58, 23), (first, second), notes, strict=True):
            picture.path([(x + 0.8, 154), (x + 0.8, 176)], "time", 1.6)
            picture.stamp(x, 191, day(figure["public_at"]), 13)
            picture.text(x, 221, note, 13.2, 400, "quiet")

    with picture.group("phone", WIDE / PHONE):
        picture.text(12, 21, "One period, two right answers", 12.6, 700)
        picture.text(12, 37, "Johnson & Johnson revenue, first half of 2023", 11.2, 400, "quiet")
        for x, figure in zip(bars(12, 314, 47, 25, 12.4), (first, second), strict=True):
            picture.path([(x + 0.6, 72), (x + 0.6, 80)], "time", 1.2)
            picture.text(x, 91, day(figure["public_at"]), 11.2, 650, "time")


# ---------------------------------------------------------------- picture 4: what each change did

def measurements(picture: Picture, data: dict) -> None:
    rows = data["changes"]
    passed, questions = sum(r["passes"] for r in rows), rows[0]["questions"]
    title = (f"{NUMBER_WORDS[passed]} change{'s' if passed != 1 else ''} of {NUMBER_WORDS[len(rows)].lower()} "
             f"pass{'' if passed != 1 else 'es'} the test for luck")

    def squares(axis: float, y: float, pitch: float, size: float, row: dict) -> None:
        """One square for each question that moved: won to the right, lost to the left."""
        for n in range(row["won"]):
            picture.rect(axis + (pitch - size) + n * pitch, y - size / 2, size, size, "numbers", None, 0, 1.5)
        for n in range(row["lost"]):
            edge = max(1.0, size / 8)
            picture.rect(axis - (n + 1) * pitch + edge / 2, y - size / 2 + edge / 2, size - edge, size - edge,
                         "surface", "text", edge, 1.5)

    def percent(row: dict) -> str:
        return f"{int(row['luck'] * 100 + 0.5)}%"  # half goes up, as on the site

    with picture.group("wide"):
        picture.text(32, 48, title, 22, 700)
        picture.text(32, 74, f"{questions} questions, asked before and after each change. Won: the right section now "
                     "stands higher in the list.", 14, 400, "quiet")
        picture.text(32, 95, "Provisional: a person has not read a sample of the answer keys yet.", 14, 650)
        axis, top, high = 402, 146, 46
        picture.rect(axis - 60, 119, 12, 12, "surface", "text", 1.8, 1.5)
        picture.text(axis - 43, 130, "lost", 13.5, 500)
        picture.rect(axis + 12, 119, 12, 12, "numbers", None, 0, 1.5)
        picture.text(axis + 30, 130, "won", 13.5, 500)
        picture.text(798, 130, "chance by luck alone", 13.5, 400, "quiet", "end")
        for n, row in enumerate(rows):
            y = top + high * n + high / 2
            if row["passes"]:
                picture.rect(16, y - high / 2 + 2, 798, high - 4, "surface", "numbers", 1.6, 4)
            elif n + 1 < len(rows):
                picture.path([(32, y + high / 2), (798, y + high / 2)], "line", 1)
            picture.text(32, y + 5, row["name"], 15.5, 650 if row["passes"] else 400)
            squares(axis, y, 17, 14, row)
            moved = row["won"] + row["lost"]
            picture.text(608, y + 5, f"{row['won']} won, {row['lost']} lost" if moved else "no question moved",
                         13.5, 500 if moved else 400, "ink" if moved else "quiet")
            ends = picture.width(percent(row), 16, 700)
            picture.text(798, y + 5.5, percent(row), 16, 700 if row["passes"] else 400,
                         "ink" if row["passes"] else "quiet", "end")
            if row["passes"]:
                picture.text(798 - ends - 8, y + 5, "passes", 13.5, 650, "numbers", "end")
        picture.path([(axis, top + 6), (axis, top + high * len(rows) - 4)], "line-strong", 1.4)
        picture.text(32, picture.height - 28, "Chance by luck alone: how often a coin toss for each moved question would "
                     "split them this far. Below 5% passes.", 13.2, 400, "quiet")

    with picture.group("phone", WIDE / PHONE):
        picture.text(12, 21, title, 12.6, 700)
        picture.text(12, 37, f"{questions} questions. Provisional answer keys.", 11.2, 400, "quiet")
        axis, top, high = 190, 58, 19.5
        picture.text(axis - 5, 53, "lost", 11.2, 500, anchor="end")
        picture.text(axis + 5, 53, "won", 11.2, 500)
        picture.text(314, 53, "by luck", 11.2, 400, "quiet", "end")
        for n, row in enumerate(rows):
            y = top + high * n + high / 2
            if row["passes"]:
                picture.rect(5, y - high / 2 + 1, 316, high - 2, "surface", "numbers", 1, 3)
            picture.text(12, y + 4, row["name"].replace("Search by meaning only", "Meaning only"), 11.2,
                         650 if row["passes"] else 400)
            squares(axis, y, 7.6, 6.2, row)
            picture.text(314, y + 4, percent(row), 11.2, 700 if row["passes"] else 400,
                         "ink" if row["passes"] else "quiet", "end")
        picture.path([(axis, top + 1), (axis, top + high * len(rows) - 1)], "line-strong", 1)


PICTURES = {
    "question": (question, 500, "One recorded question travels through the system to an answer with its source"),
    "design": (design, 604, "The parts of the system, from the question to the database"),
    "dates": (dates, 250, "One figure of Johnson & Johnson, and the two days on which it was published"),
    "measurements": (measurements, None, "What each change to the search did, question by question"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="write nothing; fail if a picture is out of date")
    check = parser.parse_args().check
    recording = load("public/recordings/aapl-net-sales-fy2025.json")
    data = {"recording": recording, "answer": answer_of(recording), "corpus": load("src/data/corpus.json"),
            "figures": load("src/data/stories/as-of.json")["items"]["figures"],
            "changes": changes_of(load("src/data/results.json"))}
    letters, old = Letters(), []
    OUT.mkdir(exist_ok=True)
    for name, (draw, height, title) in PICTURES.items():
        height = height or 190 + 46 * len(data["changes"])  # one line for each change
        for theme in ("light", "dark"):
            picture = Picture(letters, theme == "dark", height, title)
            draw(picture, data)
            file, svg = OUT / f"{name}-{theme}.svg", picture.svg()
            if check:
                old += [] if file.exists() and file.read_text() == svg else [file.name]
            else:
                file.write_text(svg)
                print(f"{file.relative_to(ROOT)}: {len(svg.encode()) / 1000:.0f} KB")
    if old:
        print("out of date:", ", ".join(old), "- run `make readme-pictures`")
    return 1 if old else 0


if __name__ == "__main__":
    sys.exit(main())
