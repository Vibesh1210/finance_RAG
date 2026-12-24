"""Draw a plain-text diagram (box-drawing characters) as an SVG picture.

The characters keep their place on the grid. Lines and arrow heads become real strokes, so they
join cleanly at any size, and rows that hold only vertical lines are made shorter to save height.
A run of full blocks, as in a small bar chart, becomes one solid bar.
"""

import html
import re

ADVANCE = 0.60205  # width of one Menlo character, in font sizes
ROW = 1.24  # height of a normal row, in font sizes
SPACER_ROW = 0.62  # height of a row with vertical lines only
LIFELINE_ROW = 0.42  # the same in a sequence diagram, where such rows only separate the arrows
MAX_FONT = 8.4  # points

# character -> the sides of its cell that the line reaches
SIDES = {
    "─": "LR", "│": "UD", "┌": "RD", "┐": "LD", "└": "RU", "┘": "LU", "├": "UDR", "┤": "UDL",
    "┬": "LRD", "┴": "LRU", "┼": "LRUD", "━": "LR", "┃": "UD", "═": "LR", "║": "UD",
}  # fmt: skip
HEADS = {"►": "R", "◄": "L", "▲": "U", "▼": "D", "▶": "R", "◀": "L"}
DASH = "┄"
BAR = "█"
DRAWN = set(SIDES) | set(HEADS) | {DASH, BAR}
OPPOSITE = {"L": (0, -1, "R"), "R": (0, 1, "L"), "U": (-1, 0, "D"), "D": (1, 0, "U")}


def is_diagram(text: str) -> bool:
    return any(c in DRAWN for c in text)


class Diagram:
    def __init__(self, text: str):
        rows = text.rstrip("\n").split("\n")
        while rows and not rows[0].strip():
            rows.pop(0)
        indent = min((len(r) - len(r.lstrip()) for r in rows if r.strip()), default=0)
        self.rows = [r[indent:].rstrip() for r in rows]
        self.cols = max((len(r) for r in self.rows), default=1)
        spacer = LIFELINE_ROW if self._lifelines() else SPACER_ROW
        self.heights = [spacer if set(r) <= set("│ ") else ROW for r in self.rows]

    def font_for(self, width: float, height: float, largest: float = MAX_FONT) -> float:
        """The largest font size (points) at which the diagram fits the given space."""
        return min(largest, width / (self.cols * ADVANCE), height / sum(self.heights))

    def _at(self, r: int, c: int) -> str:
        return self.rows[r][c] if 0 <= r < len(self.rows) and 0 <= c < len(self.rows[r]) else " "

    def _touches(self, r: int, c: int, side: str) -> bool:
        """Does the neighbour on this side draw a line, or an arrow head, towards this cell?"""
        dr, dc, back = OPPOSITE[side]
        other = self._at(r + dr, c + dc)
        return back in SIDES.get(other, "") or other in HEADS

    def _boxes(self):
        """Rectangles with four corners and unbroken sides."""
        for r, row in enumerate(self.rows):
            for c, char in enumerate(row):
                if char != "┌":
                    continue
                right = c + 1
                while self._at(r, right) in "─┬┴┼▲▼" and self._at(r, right) != " ":
                    right += 1
                if self._at(r, right) != "┐":
                    continue
                down = r + 1
                while self._at(down, c) in "│├┤┼►◄" and self._at(down, right) in "│├┤┼►◄":
                    down += 1
                if self._at(down, c) == "└" and self._at(down, right) == "┘":
                    yield r, c, down, right

    def _centred_text(self, r: int, c: int, down: int, right: int):
        """The lines of a box that holds nothing but centred text; else None."""
        lines = {n: self.rows[n][c + 1 : right] for n in range(r + 1, down)}
        if any(ch in DRAWN for text in lines.values() for ch in text):
            return None
        lines = {n: text for n, text in lines.items() if text.strip()}
        for text in lines.values():
            if abs((len(text) - len(text.lstrip())) - (len(text) - len(text.rstrip()))) > 2:
                return None
        return lines

    def _lifelines(self) -> dict[int, int]:
        """Sequence diagrams: the column of each participant -> the row where its line starts."""
        for r, row in enumerate(self.rows[:6]):
            below = self.rows[r + 1 :]
            share = {
                c: sum(line[c : c + 1] in tuple("│├┤►◄") for line in below) / max(len(below), 1)
                for c, char in enumerate(row)
                if char == "┬"
            }
            # long labels can hide much of one line, so the others vouch for it
            if len(self.rows) > 20 and sum(s > 0.5 for s in share.values()) > 2:
                return {c: r for c, s in share.items() if s > 0.25}
        return {}

    def svg(self, font: float, label: str) -> str:
        adv = font * ADVANCE
        tops = [0.0]
        for h in self.heights:
            tops.append(tops[-1] + h * font)

        def mid(r):
            return (tops[r] + tops[r + 1]) / 2

        def cx(c):
            return (c + 0.5) * adv

        out, texts, placed = [], [], []
        life = self._lifelines()
        for r, c, down, right in self._boxes():
            out.append(
                f'<rect class="bx" x="{cx(c):.2f}" y="{mid(r):.2f}" '
                f'width="{cx(right) - cx(c):.2f}" height="{mid(down) - mid(r):.2f}"/>'
            )
            lines = self._centred_text(r, c, down, right)
            if lines:
                # centre the text exactly; on the character grid it can only be nearly centred
                shift = (mid(r) + mid(down) - tops[min(lines)] - tops[max(lines) + 1]) / 2
                for n, text in lines.items():
                    placed.append((n, c + 1, right))
                    texts.append(
                        f'<text text-anchor="middle" x="{(cx(c) + cx(right)) / 2:.2f}" '
                        f'y="{mid(n) + shift + 0.35 * font:.2f}">{html.escape(text.strip())}</text>'
                    )

        across, upright, dashed = {}, {}, {}
        heads, halos = [], []
        for r, row in enumerate(self.rows):
            for m in re.finditer(f"{BAR}+", row):
                out.append(
                    f'<rect class="bar" x="{m.start() * adv:.2f}" y="{mid(r) - 0.4 * font:.2f}" '
                    f'width="{len(m.group()) * adv:.2f}" height="{0.8 * font:.2f}"/>'
                )
            for c, char in enumerate(row):
                x, y = cx(c), mid(r)
                for side in SIDES.get(char, ""):
                    # a line that starts beside a box is drawn up to the edge of the box
                    dr, dc, _ = OPPOSITE[side]
                    other = self._at(r + dr, c + dc)
                    meets = other in SIDES and not self._touches(r, c, side)
                    if side in "LR":
                        end = cx(c + dc) if meets else (c + (side == "R")) * adv
                        if other not in DRAWN and other != " ":
                            end -= dc * 0.35 * adv  # leave a gap before a number or a word
                        across.setdefault(r, []).append((min(x, end), max(x, end)))
                    else:
                        end = mid(r + dr) if meets else tops[r + (side == "D")]
                        upright.setdefault(c, []).append((min(y, end), max(y, end)))
                if char == DASH:
                    dashed.setdefault(r, []).append((c * adv, (c + 1) * adv))
                if char in HEADS:
                    heads.append(self._head(HEADS[char], r, c, x, y, adv, tops))

        def path(cls, segments):
            if segments:
                out.append(f'<path class="{cls}" d="{"".join(segments)}"/>')

        for r, row in enumerate(self.rows):
            shown = "".join(" " if ch in DRAWN else ch for ch in row)
            for n, a, b in placed:
                if n == r:
                    shown = shown[:a] + " " * (b - a) + shown[b:]
            for m in re.finditer(r"\S+(?: \S+)*", shown):
                at = m.start()
                # a number under a word, with no line beside it, is the end of a wrapped label
                label_end = life and self._at(r - 1, at).isalnum() and self._at(r, at - 2) != "─"
                cls = ' class="nr"' if re.fullmatch(r"\d{1,2}", m.group()) and not label_end else ""
                x, y = m.start() * adv, mid(r)
                if life:  # keep the participants' lines out of the words
                    halos.append(
                        f'<rect class="halo" x="{x - 0.2 * adv:.2f}" y="{y - 0.55 * font:.2f}" '
                        f'width="{(len(m.group()) + 0.4) * adv:.2f}" height="{1.1 * font:.2f}"/>'
                    )
                texts.append(f'<text{cls} x="{x:.2f}" y="{y + 0.35 * font:.2f}">{html.escape(m.group())}</text>')

        path("life", [f"M{cx(c):.2f} {mid(r):.2f}V{tops[-1]:.2f}" for c, r in life.items()])
        out += halos
        path("dash", [f"M{a:.2f} {mid(r):.2f}H{b:.2f}" for r, s in dashed.items() for a, b in _join(s)])
        solid = [
            f"M{cx(c):.2f} {a:.2f}V{b:.2f}"
            for c, s in upright.items()
            if c not in life
            for a, b in _join(s)
        ]
        solid += [f"M{a:.2f} {mid(r):.2f}H{b:.2f}" for r, s in across.items() for a, b in _join(s)]
        path("ln", solid)
        path("ln", [h[0] for h in heads if h[0]])
        path("hd", [h[1] for h in heads])

        out += texts
        w, h = self.cols * adv, tops[-1]
        return (
            f'<svg class="dg" role="img" aria-label="{html.escape(label)}" width="{w:.2f}pt" '
            f'height="{h:.2f}pt" viewBox="0 0 {w:.2f} {h:.2f}" font-size="{font:.3f}">'
            + "".join(out)
            + "</svg>"
        )

    def _head(self, way, r, c, x, y, adv, tops):
        """An arrow head, and the piece of line that joins it to the arrow behind it."""
        size, half = adv * 1.05, adv * 0.42
        behind = {"R": "L", "L": "R", "U": "D", "D": "U"}[way]
        tail = ""
        if way in "LR":
            tip, back = ((c + 1) * adv, c * adv) if way == "R" else (c * adv, (c + 1) * adv)
            # let the tip touch the box or line in front of it
            if self._at(r, c + (1 if way == "R" else -1)) in "│├┤┼┌┐└┘":
                tip += adv / 2 if way == "R" else -adv / 2
            base = tip - size if way == "R" else tip + size
            if self._touches(r, c, behind):
                tail = f"M{back:.2f} {y:.2f}H{base:.2f}"
            return tail, f"M{tip:.2f} {y:.2f}L{base:.2f} {y - half:.2f}V{y + half:.2f}Z"
        front, dr = (tops[r], -1) if way == "U" else (tops[r + 1], 1)
        back = tops[r + 1] if way == "U" else tops[r]
        if self._at(r + dr, c) in SIDES:
            front = y + dr * (abs(front - y) + self.heights[r + dr] * (tops[r + 1] - tops[r]) / self.heights[r] / 2)
        base = front - dr * size
        if self._touches(r, c, behind):
            tail = f"M{x:.2f} {back:.2f}V{base:.2f}"
        return tail, f"M{x:.2f} {front:.2f}L{x - half:.2f} {base:.2f}H{x + half:.2f}Z"


def _join(segments):
    """Merge pieces that touch into whole lines."""
    whole = []
    for a, b in sorted(segments):
        if whole and a <= whole[-1][1] + 0.01:
            whole[-1][1] = max(whole[-1][1], b)
        else:
            whole.append([a, b])
    return whole
