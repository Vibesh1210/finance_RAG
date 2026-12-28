"""The front page: its figures stand in the exported data, its links lead somewhere, its pictures exist.

If a figure fails here after new data was exported: correct README.md, then run `make readme-pictures`.
"""

from __future__ import annotations

import datetime
import json
import re
from collections import Counter
from html import unescape
from urllib.parse import unquote

import pytest

from us_rag.env import repo_root

ROOT = repo_root()
SITE = "https://vibesh1210.github.io/finance_RAG/"
README = (ROOT / "README.md").read_text()
WORDS = " ".join(unescape(README).split())
PICTURES = sorted({m.removesuffix(".svg").rsplit("-", 1)[0] for m in re.findall(r"docs/readme/[\w-]+\.svg", README)})
LINKS = re.findall(r"\]\(([^)\s]+)\)", README) + re.findall(r'(?:href|src|srcset)="([^"]+)"', README)
NUMBER = re.compile(r"\d[\d,.]*\d|\d")

# Which configurations stand behind a row of the table of concepts.
CONCEPTS = {"Hybrid search": ["today", "meaning_only", "keyword_any_words", "keyword_learned_sparse"], "Chunk sizes": ["small_chunks", "child_chunks"],
            "Parent-child chunks": ["parent_child"], "Reranking": ["with_rerank", "rerank_50"], "Graph": ["with_graph"],
            "Query rewriting": ["multi_query_checked", "with_decompose", "with_multi_query", "with_hyde"],
            "Routing": ["today", "with_model_router"], "Agent with tools": ["with_agent"]}


def _load(path: str) -> dict:
    return json.loads((ROOT / "frontend" / path).read_text())


def _reply(name: str) -> dict:
    return _load(f"public/recordings/{name}.json")


def _day(iso: str, month: str = "%b") -> str:
    date = datetime.date.fromisoformat(iso[:10])
    return f"{date.day} {date:{month}} {date.year}"


def _millions(value: str) -> str:
    return f"{int(value) // 10**6:,}"


def _figures() -> dict[str, list[str]]:
    """Every statement with a figure that the page makes, built from the data. The key is its source."""
    results, corpus = _load("src/data/results.json"), _load("src/data/corpus.json")
    counts, figures = corpus["counts"], _load("src/data/stories/as-of.json")["items"]["figures"]
    apple, caterpillar = _reply("aapl-net-sales-fy2025"), _reply("cat-q4-2024")["response"]["trace"]["numbers"][0]["result"]
    rows = {(r["question_set"], r["configuration"]): r for r in results["rows"]}
    chunks = rows["golden_text", "small_chunks"]
    moved, exact = chunks["comparisons"]["mrr"], rows["golden_numbers", "today"]["scores"]["exact_match"]
    imagined = rows["golden_text", "with_hyde"]["comparisons"]["mrr"]
    lanes = [rows[s, "passages_only"]["scores"]["router_accuracy"] for s in ("golden_text", "golden_numbers")]
    leaks = sum(r["scores"]["lookahead_leaks"]["value"] for r in results["rows"])
    measured = [c["measured"] for c in results["coverage"]]
    passages = f"{corpus['chunk_sets'][0]['chunks']:,}"
    return {
        "aapl-net-sales-fy2025.json": [
            apple["request"]["question"], f"as of {_day(apple['request']['as_of'])}",
            f"${_millions(apple['response']['trace']['numbers'][0]['result']['value'])} million",
            f"public since {_day(apple['filings']['0000320193-25-000079']['public_at'])}", "annual report (10-K)",
            f"recorded on {_day(apple['recorded_at'], '%B')}",
            f"took {apple['response']['trace']['total_ms'] / 1000:.2f} seconds"],
        "corpus.json": [
            f"| {counts['companies']} | {counts['filings_used']} | {counts['facts']:,} | {passages} |",
            f"{counts['filings_used']} filings were loaded", f"{counts['facts']:,} tagged figures and {passages} passages",
            f"{counts['graph_links']} links between companies",
            "{}, {} and {} tokens".format(*(s["target_tokens"] for s in corpus["chunk_sets"]))],
        "as-of.json": [f"From {_day(figures[0]['public_at'])} the known figure was {figures[0]['display']}",
                       f"From {_day(figures[1]['public_at'])}, after a business was separated, it was {figures[1]['display']}",
                       "first half of 2023"],
        "cat-q4-2024.json": [" − ".join(_millions(i["value"]) for i in caterpillar["inputs"])
                             + f" = **${_millions(caterpillar['value'])} million**"],
        "checking.json": [_load("src/data/stories/checking.json")["items"]["shown_instead"]["text"]],
        "results.json": [
            f"the same {chunks['questions']} questions", f"on {chunks['questions']} questions with provisional",
            *(f"{len(m['better'])} won, {len(m['worse'])} lost and {m['same']} tied" for m in (moved, imagined)),
            f"| {round(exact['value'] * exact['n'])} of {exact['n']} | {leaks} "
            f"| {round(sum(s['value'] * s['n'] for s in lanes))} of {sum(s['n'] for s in lanes)} "
            f"| {sum(measured)} of {len(measured)} |",
            f"Measured on {rows['relationships', 'with_graph']['questions']} questions"],
    }


def _changes() -> list[tuple[str, str]]:
    """(won and lost, chance by luck) of each change to the search against the baseline."""
    found = [r["comparisons"]["mrr"] for r in _load("src/data/results.json")["rows"]
             if r["compared_with"] == "today" and r["mode"] == "search_only"]
    return [(f"{len(f['better'])} won, {len(f['worse'])} lost", f"{int(f['chance_by_luck'] * 100 + 0.5)}%") for f in found]


def _labels(picture: str, theme: str = "light") -> list[str]:
    """The words of a picture. Its letters are outlines, so each text also carries its words."""
    return [unescape(t) for t in re.findall(r'aria-label="([^"]*)"', (ROOT / f"{picture}-{theme}.svg").read_text())]


@pytest.mark.parametrize("source, statements", _figures().items())
def test_each_figure_on_the_page_is_the_one_in_the_data(source, statements):
    assert not [s for s in statements if s not in WORDS], f"not on the page as {source} has it"


def test_the_page_has_no_number_without_a_source():
    known = " ".join(s for statements in _figures().values() for s in statements)
    known += " ".join(f"{moved} {luck}" for moved, luck in _changes())
    known += " laptop with 8 GB of memory"  # a fact about a machine, not a result
    prose = re.sub(r"```.*?```|<!--.*?-->|`[^`]*`|\]\([^)]*\)|(?:href|src|srcset|width)=\"[^\"]*\"|Runbook, section 6"
                   r"|Section 21 of", " ", README, flags=re.S)
    assert set(NUMBER.findall(prose)) <= set(NUMBER.findall(known))


@pytest.mark.parametrize("concept, configurations", CONCEPTS.items())
def test_the_table_says_what_is_measured(concept, configurations):
    measured = {c["configuration"]: c["measured"] for c in _load("src/data/results.json")["coverage"]}
    state = next(line for line in README.splitlines() if line.startswith(f"| [{concept}]")).split(" | ")[-1].lower()
    assert ("measured" in state.replace("not measured", "")) == any(measured[c] for c in configurations)
    assert ("not" in state) == (not all(measured[c] for c in configurations))


def test_the_provisional_label_stands_as_long_as_a_key_is_a_draft():
    draft = _load("src/data/results.json")["answer_keys"] == "draft"
    assert ("All scores are provisional" in README) == draft
    assert any("rovisional" in label for label in _labels("docs/readme/measurements")) == draft


def _anchors(page: str) -> set[str]:
    """The anchors GitHub makes from the headings of a page."""
    text, seen, anchors = re.sub(r"```.*?```", "", page, flags=re.S), Counter(), set()
    for heading in re.findall(r"^#{1,6} +(.+?) *$", text, flags=re.M):
        words = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading).lower()
        slug = re.sub(r"[^\w\- ]", "", words).replace(" ", "-")
        anchors.add(f"{slug}-{seen[slug]}" if seen[slug] else slug)
        seen[slug] += 1
    return anchors


@pytest.mark.parametrize("link", sorted({x for x in LINKS if not x.startswith("http")}))
def test_a_link_leads_to_something_that_exists(link):
    path, _, anchor = link.partition("#")
    target = ROOT / unquote(path) if path else ROOT / "README.md"
    assert target.exists()
    if anchor:
        assert anchor in _anchors(target.read_text())


@pytest.mark.parametrize("link", sorted({x for x in LINKS if x.startswith(SITE)}))
def test_a_link_to_the_website_leads_to_a_page_of_it(link):
    page = link.removeprefix(SITE).strip("/") or "index"
    pages = ROOT / "frontend/src/pages"
    assert (pages / f"{page}.astro").exists() or (pages / page / "index.astro").exists()


@pytest.mark.parametrize("picture", PICTURES)
def test_a_picture_is_there_for_light_and_dark(picture):
    block = next(b for b in re.findall(r"<picture>.*?</picture>", README, flags=re.S) if picture in b)
    assert f'media="(prefers-color-scheme: dark)" srcset="{picture}-dark.svg"' in block
    assert f'src="{picture}-light.svg"' in block and len(re.search(r'alt="([^"]*)"', block)[1]) > 60
    assert _labels(picture) == _labels(picture, "dark") != []
    for theme in ("light", "dark"):
        svg = (ROOT / f"{picture}-{theme}.svg").read_text()
        assert len(svg.encode()) < 150_000
        # an image may load nothing from outside, and run nothing
        assert re.findall(r"https?://[^\"]+", svg) == ["http://www.w3.org/2000/svg"] and "<script" not in svg


def test_the_pictures_show_the_figures_of_the_data():
    data = _figures()
    counts, story = _load("src/data/corpus.json")["counts"], _load("src/data/stories/as-of.json")["items"]["figures"]
    apple = data["aapl-net-sales-fy2025.json"]
    assert {apple[1], apple[2], apple[3].removeprefix("public since ")} <= set(_labels("docs/readme/question"))
    assert {f"{counts['filings_used']} filings", f"{counts['facts']:,} tagged figures"} <= set(_labels("docs/readme/design"))
    assert {t for f in story for t in (f["display"], _day(f["public_at"]))} <= set(_labels("docs/readme/dates"))
    shown = Counter(_labels("docs/readme/measurements"))
    for moved, luck in _changes():
        assert shown[moved if moved != "0 won, 0 lost" else "no question moved"]
        assert shown[luck]
        assert moved in WORDS


def test_the_commands_on_the_page_exist():
    targets = set(re.findall(r"^([\w-]+):", (ROOT / "Makefile").read_text(), flags=re.M))
    assert set(re.findall(r"\bmake ([a-z][\w-]*)", README)) <= targets
