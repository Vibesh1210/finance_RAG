"""Answer a relationship question from the stored links, without an LLM (R1_lld.md §15).

    question -> companies, relation, shape -> follow the links visible on the date -> quotes

Shapes: "competitors of X" · "who names X as a competitor?" · "suppliers X and Y share" (two
steps: follow the links of each, keep what both reach) · "the relationship between X and Y".
Every link is something a filing says about its own filer, so the filer is always the target.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from us_rag.graph.names import find_name, normalize, our_companies, spellings, tokens
from us_rag.query.stages.types import LaneResult, QuestionContext
from us_rag.query.types import POSTURE

NOUNS = {"competitor_of": "competitor", "supplier_of": "supplier", "customer_of": "customer"}
# X supplies Y = Y is a customer of X. Competing works both ways.
SEEN_FROM_THE_OTHER_END = {"competitor_of": "competitor_of", "supplier_of": "customer_of",
                           "customer_of": "supplier_of"}

# These read the question in lower case, with each company replaced by @0, @1, ...
_RELATION_WORDS = {
    "competitor_of": r"\bcompet(?!ence)\w*|\brivals?\b",
    "supplier_of": r"\bsuppl\w*|\bvendors?\b|\bfoundr\w*",
    "customer_of": r"\bcustomers?\b|\bclients?\b|\bbuys? from\b|\bsells? to\b",
}
_X_SUPPLIES = r"\b(?:do|does|did) @\d+ supply\b"  # asks for X's customers
_FIGURES = r"\bhow much\b|\bhow many\b|concentrat|percent|%|\brevenue\b|\bsales\b"
_SHARED = r"\b(?:both|shared?|same|common|also|mutual)\b"
_NAMING = r"(?<!^)\b(?:name[sd]?|list(?:s|ed)?|mention(?:s|ed)?|cite[sd]?|identif(?:y|ies|ied))\b"


@dataclass(frozen=True)
class Link:
    link_id: int
    source: int
    relation: str
    target: int
    quote: str
    accession: str
    section: str
    form: str
    filed: date

    @property
    def citation(self) -> str:
        return f"[{self.accession} · {self.section}]"


@dataclass(frozen=True)
class Question:
    entities: tuple[int, ...]        # node IDs in the order they appear
    directions: tuple[str, ...]      # per entity: names (its own filing) | named | either
    relations: tuple[str, ...]       # empty: no kind of link was mentioned
    shared: bool
    wants_figures: bool


def run_graph(ctx: QuestionContext) -> LaneResult:
    """Called for route "graph" when the configuration has `graph: on`. Nothing found:
    abstained, reason "no_links"."""
    with ctx.trace.stage("graph", "links") as record:
        links, names = _visible_links(ctx)
        companies = our_companies(ctx.conn)
        nodes = dict(names)
        # one of our companies without any visible link still has a name to show
        nodes |= {-c: companies[c][0] for c in ctx.company_ids}
        q = _read_question(ctx, names, companies)
        record.input = {"entities": [nodes[e] for e in q.entities], "directions": q.directions,
                        "relations": q.relations, "shared": q.shared}
        headline, used = _follow(q, links, nodes)
        record.output = {"links": [link.link_id for link in used]}
    as_of = str(ctx.as_of)[:10]
    if not used:
        return LaneResult("abstained", headline, reason="no_links")
    lines = [headline.replace("{as_of}", as_of), "", *_evidence(used, nodes)]
    citations = list(dict.fromkeys(link.citation for link in used))
    return LaneResult("answered", "\n".join(lines) + f"\n\n{POSTURE}", citations)


def _visible_links(ctx: QuestionContext) -> tuple[list[Link], dict[int, str]]:
    """Every link public on the as-of date, only the newest filing's for each statement. The
    graph is small, so it is read whole and followed here rather than in recursive SQL.

    A node keeps the spelling of whichever filing was read first, and that may be one from after
    the as-of date ("Kubota plc" instead of "Kubota Corp."). So an outside company is shown
    under the stored name only if a visible quote has it, and otherwise as the newest visible
    quote writes it. The names of our own companies are ours, not a filing's."""
    rows = ctx.conn.execute(
        "SELECT DISTINCT ON (l.source_node, l.relation, l.target_node)"
        " l.link_id, l.source_node, l.relation, l.target_node, l.quote, l.accession, l.section,"
        " d.form, l.knowledge_time::date, s.name, t.name, s.company_id"
        " FROM graph_links l JOIN documents d USING (accession)"
        " JOIN graph_nodes s ON s.node_id = l.source_node"
        " JOIN graph_nodes t ON t.node_id = l.target_node"
        " WHERE l.knowledge_time <= %s"
        " ORDER BY l.source_node, l.relation, l.target_node, l.knowledge_time DESC, l.link_id",
        (ctx.as_of,)).fetchall()
    links = [Link(*row[:9]) for row in rows]
    names = {row[1]: row[9] for row in rows} | {row[3]: row[10] for row in rows}
    for node in {row[1] for row in rows if row[11] is None}:
        quotes = [link.quote for link in sorted(links, key=lambda x: x.filed, reverse=True)
                  if link.source == node]
        if not any(names[node] in quote for quote in quotes):
            names[node] = _as_written(names[node], quotes) or names[node]
    return links, names


def _as_written(name: str, quotes: list[str]) -> str | None:
    """The name as the first of these quotes that has it writes it, also under another name of the
    same company ("Google" for Alphabet)."""
    for quote in quotes:
        quote_tokens = tokens(quote)
        for spelling in spellings(name):
            if span := find_name(spelling, quote_tokens):
                return quote[quote_tokens[span[0]].start:quote_tokens[span[1] - 1].end]
    return None


# ---- reading the question ----


def _read_question(ctx: QuestionContext, names: dict[int, str], companies: dict) -> Question:
    """Our companies come from the router; outside ones are recognised if the graph has them."""
    # no as-of condition needed: only the node IDs of our own companies, no text of any filing
    node_of = {row[0]: row[1] for row in ctx.conn.execute(
        "SELECT company_id, node_id FROM graph_nodes WHERE company_id IS NOT NULL").fetchall()}
    stored = {normalize(name) for name in names.values()}  # a name with a node of its own is not lent
    known = {node: [name, *(s for s in spellings(name)[1:] if normalize(s) not in stored)]
             for node, name in names.items()}
    for company_id in ctx.company_ids:
        node = node_of.get(company_id)
        # -company_id stands for a company that no visible link touches
        known[node if node in names else -company_id] = companies[company_id][1]
    for node in set(names) & set(node_of.values()):
        if node not in {node_of.get(c) for c in ctx.company_ids}:
            del known[node]  # one of ours that the router did not find in the question
    masked, entities = _mask(ctx.question, known)
    for company_id in ctx.company_ids:  # found by the router in a form unknown here (a ticker)
        node = node_of.get(company_id)
        node = node if node in names else -company_id
        if node not in entities:
            entities.append(node)
    text = masked.lower()
    x_supplies = re.search(_X_SUPPLIES, text)
    without = re.sub(_X_SUPPLIES, " ", text)
    relations = [r for r, words in _RELATION_WORDS.items()
                 if re.search(words, without) or (r == "customer_of" and x_supplies)]
    return Question(tuple(entities), tuple(_direction(text, i) for i in range(len(entities))),
                    tuple(relations), bool(re.search(_SHARED, text)),
                    bool(re.search(_FIGURES, text)))


def _mask(question: str, known: dict[int, list[str]]) -> tuple[str, list[int]]:
    """Replace each known name by @0, @1, ... The longest name wins where two overlap, and a
    name must start with a capital or a digit, so "target" is not the company Target."""
    question_tokens = tokens(question)
    matches = []
    for node, known_as in known.items():
        for name in known_as:
            if span := find_name(name, question_tokens):
                first, last = question_tokens[span[0]], question_tokens[span[1] - 1]
                if not question[first.start].islower():
                    matches.append((span[1] - span[0], first.start, last.end, node))
    taken: list[tuple[int, int, int]] = []
    for _, start, end, node in sorted(matches, key=lambda m: (-m[0], m[1])):
        if all(end <= s or start >= e for s, e, _ in taken):
            taken.append((start, end, node))
    entities, pieces, position = [], [], 0
    for start, end, node in sorted(taken):
        if node not in entities:
            entities.append(node)
        pieces += [question[position:start], f"@{entities.index(node)}"]
        position = end
    return "".join(pieces) + question[position:], entities


def _direction(text: str, index: int) -> str:
    """"X names ..." -> names; "... names X" -> named; no such verb, or "competitors of X" ->
    either: what X's filing says and what others' filings say about X."""
    me = rf"@{index}\b"
    nouns = r"(?:competitors?|rivals?|suppliers?|vendors?|customers?|clients?)"
    if re.search(rf"\b{nouns} (?:of|to|for) (?:both )?(?:@\d+(?:,| and| or)+ )*{me}|{me} {nouns}\b",
                 text):
        return "either"
    if re.search(rf"\b(?:by|in) (?:both )?(?:@\d+(?:,| and| or)+ )*{me}", text):
        return "names"
    verb, entity = re.search(_NAMING, text), re.search(me, text)
    if verb is None or entity is None:
        return "either"
    return "names" if entity.start() < verb.start() else "named"


# ---- following the links ----


def _follow(q: Question, links: list[Link], nodes: dict[int, str]) -> tuple[str, list[Link]]:
    """(headline, links used). No links: the headline is the reason."""
    if q.wants_figures:
        return ("The relationship graph holds names and quotes, not figures, so it cannot say how"
                " large a relationship is."), []
    if not q.entities:
        return ("I did not recognise a company in the question. The graph knows the companies"
                " covered here and the ones their filings name as supplier, customer or"
                " competitor."), []
    who = _join([nodes[e] for e in q.entities])
    relations = q.relations or tuple(NOUNS)
    kinds = _join([NOUNS[r] for r in relations], "or")
    if len(q.entities) > 1 and not q.shared:
        wanted = {*relations, *(SEEN_FROM_THE_OTHER_END[r] for r in relations)}
        used = [link for link in links if link.relation in wanted
                and link.source in q.entities and link.target in q.entities]
        return (f"What the filings public by {{as_of}} say about {who}:", used) if used else (
            _nothing(f"a {kinds} relationship between {who}"), [])
    if len(q.entities) > 1 and len(q.relations) > 1:
        return ("I can compare several companies on one kind of relationship at a time: suppliers,"
                " customers or competitors."), []

    used, headlines = [], []
    reached = {r: [_neighbours(links, e, r, d) for e, d in zip(q.entities, q.directions)]
               for r in relations}
    if q.shared and len(q.entities) == 1 and len(q.relations) > 1:  # "competitors that are also ..."
        groups = [([NOUNS[r] for r in relations], [reached[r][0] for r in relations])]
    else:
        groups = [([NOUNS[r]], reached[r]) for r in relations]
    for group_nouns, sets in groups:
        common = set.intersection(*(set(s) for s in sets))
        if common:
            shown = ", ".join(sorted((nodes[n] for n in common), key=str.casefold))
            headlines.append(f"{_describe(group_nouns, who, q)}, in filings public by {{as_of}}: {shown}")
            used += [link for s in sets for n, found in s.items() if n in common for link in found]
    if not used:
        both = "both " if len(q.entities) == 2 else ""
        return _nothing(f"a {kinds} link for {both}{who}"), []
    return "\n".join(headlines), list(dict.fromkeys(used))


def _neighbours(links: list[Link], entity: int, relation: str, direction: str) -> dict[int, list[Link]]:
    """Companies one link away, each with the links that lead to it."""
    found: dict[int, list[Link]] = {}
    for link in links:
        if direction != "named" and (link.target, link.relation) == (entity, relation):
            found.setdefault(link.source, []).append(link)
        wanted = relation if direction == "named" else SEEN_FROM_THE_OTHER_END[relation]
        if direction != "names" and (link.source, link.relation) == (entity, wanted):
            found.setdefault(link.target, []).append(link)
    return found


# ---- wording ----


def _describe(nouns: list[str], who: str, q: Question) -> str:
    both = "both " if len(q.entities) == 2 else ""
    kinds = _join([f"{noun}s" for noun in nouns])
    if set(q.directions) == {"named"}:
        return f"Companies that name {both}{who} as {kinds if both else 'a ' + _join(nouns)}"
    return f"{kinds.capitalize()} of {both}{who}"


def _nothing(what: str) -> str:
    return (f"No stored link shows {what} as of that date. The graph holds only what the filings"
            " read so far state by name, and companies often do not name their suppliers or"
            " customers.")


def _evidence(links: Iterable[Link], nodes: dict[int, str]) -> list[str]:
    """One line per quoted sentence; a sentence that names several companies appears once."""
    sentences: dict[tuple, list[Link]] = {}
    for link in links:
        sentences.setdefault((link.target, link.relation, link.quote, link.citation), []).append(link)
    lines = []
    for (target, relation, quote, citation), group in sentences.items():
        named = ", ".join(sorted((_in_quote(nodes[link.source], quote) for link in group),
                                 key=str.casefold))
        noun = f"{NOUNS[relation]}s" if len(group) > 1 else f"a {NOUNS[relation]}"
        lines.append(f"- {nodes[target]}'s {group[0].form} filed {group[0].filed} names {named}"
                     f" as {noun}: “{quote}” {citation}")
    return lines


def _in_quote(name: str, quote: str) -> str:
    """"Alphabet Inc. (there: Google)", so that the reader finds the company in the quote."""
    written = _as_written(name, [quote])
    if written is None or find_name(name, tokens(quote)):
        return name
    return f"{name} (there: {written})"


def _join(words: Iterable[str], last: str = "and") -> str:
    *start, end = words
    return f"{', '.join(start)} {last} {end}" if start else end
