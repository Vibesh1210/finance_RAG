"""The graph example: extraction accepts only links with a verifiable quote; answers follow the
stored links, by date, without an LLM."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from datetime import date

import pytest

from us_rag.configurations import get_configuration
from us_rag.graph.answer import run_graph
from us_rag.graph.extract import candidate_passages, extract_links, run_extraction
from us_rag.graph.names import node_key, normalize, only_as_owner, spellings
from us_rag.graph.renormalize import apply_plan, make_plan
from us_rag.models.base import ModelQuotaExceeded, ModelSet
from us_rag.models.stand_in import StandInLLM
from us_rag.query.ask import ask
from us_rag.query.router import classify
from us_rag.query.stages.types import QuestionContext
from us_rag.settings import Settings
from us_rag.trace import NullTraceWriter, Trace

AS_OF = date(2026, 3, 1)
CAT = "Global competitors include Komatsu Ltd., Kubota Corp., Volvo Group, and John Deere."
DEERE = "Global competitors include Caterpillar Inc., Komatsu Ltd., and CNH Industrial N.V."
NVIDIA = ("We utilize foundries, such as TSMC, and\nSamsung Electronics Co., Ltd., or Samsung,"
          " to produce our wafers. We purchase memory from Micron Technology, Inc.")


def reply(*links):
    return json.dumps({"links": [
        {"relation": relation, "quote": quote, "names": list(names)}
        for relation, quote, *names in links]})


CAT_REPLY = reply(("competitor_of", CAT, "Komatsu Ltd.", "Kubota Corp.", "Volvo Group", "John Deere"))
DEERE_REPLY = reply(("competitor_of", DEERE, "Caterpillar Inc.", "Komatsu Ltd.", "CNH Industrial N.V."))
NVIDIA_REPLY = reply(
    ("supplier_of", NVIDIA.split(" We purchase")[0].replace("\n", " "), "TSMC", "Samsung"),
    ("supplier_of", "We purchase memory from Micron Technology, Inc.", "Micron Technology, Inc."))


@pytest.fixture
def extract(conn, tmp_path):
    def run(replies, tickers=("CAT",), max_calls=10, llm=None):
        return run_extraction(conn, llm or StandInLLM(replies), tickers, max_calls=max_calls,
                              log=tmp_path / "log.jsonl")
    return run


@pytest.fixture
def graph(stand_in_chunks, extract):
    stand_in_chunks("CAT", "Item 1", CAT, accession="C-1")
    stand_in_chunks("DE", "Item 1", DEERE, accession="D-1")
    stand_in_chunks("NVDA", "Item 1", NVIDIA, accession="N-1")
    extract([CAT_REPLY, DEERE_REPLY, NVIDIA_REPLY], ("CAT", "DE", "NVDA"))


@pytest.fixture
def answer(conn, company_id):
    def run(question, *tickers, as_of=AS_OF):
        return run_graph(QuestionContext(
            conn=conn, question=question, as_of=as_of, settings=Settings(), models=ModelSet(),
            configuration=get_configuration("with_graph"), trace=Trace(question, as_of),
            tickers=tickers, company_ids=tuple(company_id(t) for t in tickers)))
    return run


def headline(result):
    return result.text.splitlines()[0]


# ---- names ----


@pytest.mark.parametrize(("written", "expected"), [
    ("Komatsu Ltd.", "komatsu"), ("CNH Industrial N.V.", "cnh industrial"),
    ("Samsung Electronics Co., Ltd.", "samsung electronics"), ("Deere & Company", "deere"),
    ("The Toro Company", "toro"), ("Amazon.com, Inc.", "amazon"), ("Moody's", "moody"),
    ("COSTCO WHOLESALE CORP /NEW", "costco wholesale"), ("Johnson & Johnson", "johnson and johnson"),
])
def test_company_names_are_compared_without_suffix_and_punctuation(written, expected):
    assert normalize(written) == expected


@pytest.mark.parametrize(("one", "other"), [
    ("Google", "Alphabet Inc."), ("Google LLC", "Alphabet"), ("Cisco Systems, Inc.", "Cisco"),
    ("Guangxi LiuGong Machinery Co., Ltd.", "Liugong"), ("Deere Construction & Forestry", "DEERE & CO"),
    ("Taiwan Semiconductor Manufacturing Company Limited", "TSMC"),
])
def test_names_of_one_company_share_a_key(one, other):
    assert node_key(one) == node_key(other)


@pytest.mark.parametrize(("one", "other"), [
    ("Kubota Tractor Corporation", "Kubota Corp."), ("Sany Heavy Industry Co., Ltd.", "SANY Group"),
    ("Volvo Construction Equipment", "Volvo Group"), ("Doosan Bobcat Inc.", "Doosan Infracore"),
])
def test_companies_of_one_group_stay_apart(one, other):
    assert node_key(one) != node_key(other)


PARTS = ("Examples of global competitors include CASE (part of CNH Industrial N.V.), Deere Construction"
         " & Forestry (part of Deere & Company), Doosan Bobcat (Part of Doosan Group), Hyundai"
         " Construction Equipment Co., Ltd., Hyundai Doosan Infracore Co., Ltd. (both part of Hyundai"
         " Heavy Industries Group), Komatsu Ltd., Kubota Farm & Industrial Machinery (part of Kubota"
         " Corporation), SDLG (JV with Volvo Construction Equipment) and Shantui (part of the Shandong"
         " Heavy Industry Group Co.).")


@pytest.mark.parametrize(("name", "owner"), [
    ("CNH Industrial N.V.", True), ("Doosan Group", True), ("Hyundai Heavy Industries Group", True),
    ("Kubota Corporation", True), ("Volvo Construction Equipment", True),
    ("Shandong Heavy Industry Group Co.", True),
    ("CASE", False), ("Doosan Bobcat", False), ("Komatsu Ltd.", False), ("SDLG", False),
    ("Kubota Farm & Industrial Machinery", False), ("Hyundai Doosan Infracore Co., Ltd.", False),
    ("Deere & Company", False),  # its own segment is the competitor
    ("Hitachi", False),          # not in the quote: another check's business
])
def test_an_owner_in_brackets_is_not_the_competitor(name, owner):
    assert only_as_owner(spellings(name), PARTS) is owner


def test_a_company_named_as_owner_and_also_itself_stays():
    quote = "We compete with Volvo Construction Equipment and SDLG (JV with Volvo Construction Equipment)."
    assert not only_as_owner(["Volvo Construction Equipment"], quote)


# ---- extraction ----


def test_owners_are_refused_and_other_names_of_a_company_give_one_node(conn, stand_in_chunks, extract):
    stand_in_chunks("CAT", "Item 1", PARTS, accession="C-1")
    report = extract([reply(("competitor_of", PARTS, "CASE", "CNH Industrial N.V.", "Deere & Company",
                             "Deere Construction & Forestry", "Kubota Corporation", "Komatsu Ltd."))])
    assert (report.stored, report.repeated, report.rejected) == (3, 1, Counter({"only_an_owner": 2}))
    names = conn.execute("SELECT name FROM graph_nodes WHERE name <> 'Caterpillar' ORDER BY name").fetchall()
    assert names == [("CASE",), ("Deere",), ("Komatsu Ltd.",)]


def test_accepted_links_carry_quote_filing_and_time(conn, stand_in_chunks, extract, company_id):
    stand_in_chunks("CAT", "Item 1", CAT, known="2025-02-14", accession="C-1")
    report = extract([CAT_REPLY])
    assert (report.calls, report.stored, report.rejected) == (1, 4, Counter())
    rows = conn.execute(
        "SELECT s.name, s.company_id, l.relation, t.company_id, l.quote, l.accession, l.section,"
        " l.knowledge_time::date, l.extracted_by FROM graph_links l"
        " JOIN graph_nodes s ON s.node_id = l.source_node"
        " JOIN graph_nodes t ON t.node_id = l.target_node ORDER BY s.name").fetchall()
    cat, deere = company_id("CAT"), company_id("DE")
    assert [row[:4] for row in rows] == [
        ("Deere", deere, "competitor_of", cat), ("Komatsu Ltd.", None, "competitor_of", cat),
        ("Kubota Corp.", None, "competitor_of", cat), ("Volvo Group", None, "competitor_of", cat)]
    assert rows[0][4:8] == (CAT, "C-1", "Item 1", date(2025, 2, 14))
    assert rows[0][8].startswith("stand-in-llm/extract_links.v")


@pytest.mark.parametrize(("link", "reason"), [
    (("competitor_of", "Global competitors include Komatsu and Hitachi.", "Komatsu"),
     "quote_not_in_passage"),
    (("competitor_of", "lobal competitors include Komatsu Ltd.", "Komatsu"), "quote_not_in_passage"),
    (("competitor_of", CAT, "Hitachi"), "name_not_in_quote"),
    (("competitor_of", CAT, "competitors"), "not_a_name"),
    (("customer_of", "Our largest is Customer A.", "Customer A"), "not_a_name"),
    (("partner_of", CAT, "Komatsu"), "unknown_relation"),
    (("competitor_of", "Caterpillar competes everywhere.", "Caterpillar"), "names_the_filer"),
    (("customer_of", "We sold $5 billion to Acme.", "Acme"), "quote_has_figures"),
])
def test_a_link_without_a_verifiable_quote_is_rejected(conn, stand_in_chunks, extract, link, reason):
    stand_in_chunks("CAT", "Item 1", CAT + " Caterpillar competes everywhere. Our largest is"
                    " Customer A. We sold $5 billion to Acme.")
    report = extract([reply(link)])
    assert (report.stored, report.rejected) == (0, Counter({reason: 1}))
    assert conn.execute("SELECT count(*) FROM graph_nodes").fetchone()[0] == 0


@pytest.mark.parametrize("bad", [
    pytest.param('{"links": ' + "[" * 100_000 + "}", id="nested too deeply"),
    "Sorry, I cannot.", '{"links": [{"name": ', "[]", '{"links": "none"}', '{"links": 3}'])
def test_an_unreadable_reply_adds_nothing_and_the_run_goes_on(stand_in_chunks, extract, bad):
    stand_in_chunks("CAT", "Item 1", CAT)
    stand_in_chunks("DE", "Item 1", DEERE)
    report = extract([bad, DEERE_REPLY], ("CAT", "DE"))
    assert (report.unreadable, report.stored, report.calls) == (1, 3, 2)


def test_odd_items_in_a_readable_reply_are_rejected_one_by_one(stand_in_chunks, extract):
    stand_in_chunks("CAT", "Item 1", CAT)
    links = [7, {"relation": "competitor_of"}, {"relation": [], "quote": CAT, "names": ["Komatsu"]},
             {"relation": "competitor_of", "quote": CAT, "names": [None, "Komatsu Ltd."]}]
    report = extract(["```json\n" + json.dumps({"links": links}) + "\n```"])
    assert report.stored == 1 and report.rejected["bad_form"] == 4


def test_layout_may_differ_and_the_short_form_in_the_quote_is_used(conn, stand_in_chunks, extract):
    stand_in_chunks("NVDA", "Item 1", "Our competitors include:\n•makers of “chips”, such as Advanced"
                    " Micro Devices, Inc., or AMD, and Intel Corporation, or Intel;\n•Baidu, Inc. or"
                    " Tencent.")
    report = extract([reply(
        ("competitor_of", "Our competitors include: makers of \"chips\", such as Advanced Micro"
         " Devices, Inc., or AMD, and Intel Corporation, or Intel;",
         "Advanced Micro Devices, Inc.", "Intel Corporation"),
        ("competitor_of", "Baidu, Inc. or Tencent.", "Baidu, Inc."))], ("NVDA",))
    assert report.stored == 3
    names = conn.execute("SELECT name FROM graph_nodes WHERE company_id IS NULL ORDER BY name").fetchall()
    assert names == [("AMD",), ("Baidu, Inc.",), ("Intel",)]  # "or Tencent" is another company
    quote = conn.execute("SELECT quote FROM graph_links ORDER BY link_id LIMIT 1").fetchone()[0]
    assert "makers of “chips”" in quote  # the passage's words, not the model's


def test_the_cap_stops_cleanly_and_the_next_run_continues(stand_in_chunks, extract):
    stand_in_chunks("CAT", "Item 1", CAT)
    stand_in_chunks("DE", "Item 1", DEERE)
    first = extract([CAT_REPLY], ("CAT", "DE"), max_calls=1)
    assert (first.calls, first.stored, first.remaining) == (1, 4, 1)
    second = extract([DEERE_REPLY], ("CAT", "DE"), max_calls=1)  # one reply: CAT is not asked again
    assert (second.calls, second.stored, second.remaining) == (1, 3, 0)
    assert extract([], ("CAT", "DE")).calls == 0


def test_a_quota_error_stops_the_run_without_a_retry(stand_in_chunks, extract):
    stand_in_chunks("CAT", "Item 1", CAT)
    stand_in_chunks("DE", "Item 1", DEERE)
    quota = ModelQuotaExceeded("gemini", "Gemini API", "HTTP 429")
    report = extract([CAT_REPLY, quota], ("CAT", "DE"))
    assert (report.calls, report.stored, report.remaining) == (2, 4, 1)
    assert "429" in report.stopped
    assert extract([DEERE_REPLY], ("CAT", "DE")).stored == 3


def test_only_likely_passages_are_read_newest_filing_first(conn, stand_in_chunks):
    old = stand_in_chunks("CAT", "Item 1", CAT, known="2024-02-14")
    new = stand_in_chunks("CAT", "Item 1", CAT, known="2025-02-14")
    deere = stand_in_chunks("DE", "Item 1", DEERE)
    stand_in_chunks("CAT", "Item 7", CAT)                              # not a business or risk section
    stand_in_chunks("CAT", "Item 1", "We compete on price and quality.")  # names nobody
    stand_in_chunks("CAT", "Item 1", CAT, known="2025-02-14")          # overlap of `new`
    found = [p.chunk_id for p in candidate_passages(conn, ("CAT", "DE"))]
    assert found == [new, deere, old]


def test_extract_links_returns_the_number_stored(conn, stand_in_chunks, tmp_path):
    stand_in_chunks("CAT", "Item 1", CAT)
    log = tmp_path / "log.jsonl"
    assert extract_links(conn, StandInLLM([CAT_REPLY]), ["CAT"], log=log) == 4


# ---- answers ----


def test_competitors_one_company_names(graph, answer):
    result = answer("Which companies does Caterpillar name as competitors?", "CAT")
    assert result.status == "answered" and result.citations == ["[C-1 · Item 1]"]
    assert "Deere, Komatsu Ltd., Kubota Corp., Volvo Group" in headline(result)
    assert CAT in result.text and "[C-1 · Item 1]" in result.text
    assert "CNH" not in result.text  # only Deere names CNH


def test_which_of_our_companies_name_an_outside_company(graph, answer):
    result = answer("Which of our companies name Komatsu as a competitor?")
    assert "Caterpillar, Deere" in headline(result)
    assert sorted(result.citations) == ["[C-1 · Item 1]", "[D-1 · Item 1]"]


def test_direction_of_the_naming_verb(graph, answer):
    by_deere = answer("Which competitors are named by Deere?", "DE")
    assert by_deere.citations == ["[D-1 · Item 1]"] and "CNH" in headline(by_deere)
    naming_deere = answer("Which companies name Deere as a competitor?", "DE")
    assert naming_deere.citations == ["[C-1 · Item 1]"] and "Caterpillar" in headline(naming_deere)
    order = answer("List the competitors of Deere", "DE")  # an instruction, not a naming verb
    assert "CNH" in headline(order) and "Caterpillar" in headline(order)


def test_two_steps_shared_competitors(graph, answer):
    result = answer("Which competitors do Caterpillar and Deere both name?", "CAT", "DE")
    assert headline(result).endswith(": Komatsu Ltd.")
    assert sorted(result.citations) == ["[C-1 · Item 1]", "[D-1 · Item 1]"]


def test_links_between_two_companies(graph, answer):
    result = answer("What is the relationship between Caterpillar and Deere?", "CAT", "DE")
    assert result.status == "answered" and len(result.citations) == 2
    assert answer("Is Caterpillar a supplier of Deere?", "CAT", "DE").status == "abstained"


def test_suppliers_and_the_same_link_seen_from_the_other_end(graph, answer):
    result = answer("Who are NVIDIA's suppliers?", "NVDA")
    assert "Micron Technology, Inc., Samsung, TSMC" in headline(result)
    result = answer("Which companies does TSMC supply?")
    assert headline(result).endswith(": NVIDIA")


@pytest.mark.parametrize(("question", "tickers"), [
    ("Which of Walmart's suppliers also supply Costco?", ("WMT", "COST")),
    ("How is Caterpillar exposed to the same component suppliers as Deere?", ("CAT", "DE")),
    ("What is NVIDIA's revenue concentration among its largest hyperscaler customers?", ("NVDA",)),
    ("Trace the supply-chain relationship between Apple and its key component vendors.", ("AAPL",)),
    ("Which companies does Hitachi compete with?", ()),
    ("How much does NVIDIA pay its suppliers?", ("NVDA",)),
    ("Which suppliers and customers do Caterpillar and Deere share?", ("CAT", "DE")),
])
def test_an_empty_result_abstains_with_a_reason(graph, answer, question, tickers):
    result = answer(question, *tickers)
    assert (result.status, result.reason, result.citations) == ("abstained", "no_links", [])
    assert len(result.text) > 40


def test_a_link_from_a_later_filing_is_never_returned(stand_in_chunks, extract, answer):
    stand_in_chunks("CAT", "Item 1", CAT, known="2025-02-14", accession="C-1")
    extract([CAT_REPLY])
    question = "Which companies does Caterpillar name as competitors?"
    assert answer(question, "CAT", as_of=date(2025, 2, 13)).status == "abstained"
    assert answer("Which of our companies name Komatsu?", as_of=date(2025, 2, 13)).status == "abstained"
    assert answer(question, "CAT", as_of=date(2025, 2, 14)).status == "answered"


def test_the_newest_filing_visible_on_the_date_is_quoted(stand_in_chunks, extract, answer):
    stand_in_chunks("CAT", "Item 1", CAT, known="2024-02-14", accession="C-24")
    stand_in_chunks("CAT", "Item 1", CAT, known="2025-02-14", accession="C-25")
    assert extract([CAT_REPLY, CAT_REPLY]).stored == 8
    question = "Which companies does Caterpillar name as competitors?"
    assert answer(question, "CAT").citations == ["[C-25 · Item 1]"]
    assert answer(question, "CAT", as_of=date(2024, 6, 1)).citations == ["[C-24 · Item 1]"]


def test_a_company_is_never_shown_in_the_spelling_of_a_later_filing(stand_in_chunks, extract, answer):
    later = "Global competitors include Kubota plc and Volvo Group."
    stand_in_chunks("CAT", "Item 1", CAT, known="2024-02-14", accession="C-24")
    stand_in_chunks("CAT", "Item 1", later, known="2025-02-14", accession="C-25")
    extract([reply(("competitor_of", later, "Kubota plc", "Volvo Group")), CAT_REPLY])
    question = "Which companies does Caterpillar name as competitors?"
    before = answer(question, "CAT", as_of=date(2024, 6, 1)).text
    assert "plc" not in before and "Kubota" in headline(answer(question, "CAT", as_of=date(2024, 6, 1)))
    assert "Kubota plc" in headline(answer(question, "CAT"))


# ---- another name of the same company, and stored rows from before a rule ----

CLOUD = "Azure competes with companies such as Amazon, Google, and Cisco Systems."
MORE = "We compete with Cisco on security."
CHIPS = "Our competitors include Alphabet Inc., Amazon, and Huawei."


def test_a_company_is_found_under_either_name(stand_in_chunks, extract, answer):
    stand_in_chunks("MSFT", "Item 1", CLOUD, accession="M-1", known="2024-07-30")
    stand_in_chunks("NVDA", "Item 1", CHIPS, accession="N-1", known="2025-02-26")
    extract([reply(("competitor_of", CLOUD, "Amazon", "Google", "Cisco Systems")),
             reply(("competitor_of", CHIPS, "Alphabet Inc.", "Amazon", "Huawei"))], ("MSFT", "NVDA"))
    for name in ("Google", "Alphabet"):
        result = answer(f"Which of our companies name {name} as a competitor?")
        assert "Microsoft, NVIDIA" in headline(result)
        assert "Google (there: Alphabet)" in result.text
    shared = answer("Which competitors do Microsoft and NVIDIA both name?", "MSFT", "NVDA")
    assert headline(shared).endswith(": Amazon, Google")
    before = answer("Which of our companies name Google as a competitor?", as_of=date(2024, 12, 1))
    assert "Alphabet" not in before.text and "Microsoft" in headline(before)


@pytest.fixture
def old_rows(conn, stand_in_chunks, company_id):
    """Rows as they were stored before the alias list and the rule on owners."""
    nodes = {}

    def link(source, target, quote, accession):
        for name in (source, target):
            if name not in nodes:
                ours = {"Caterpillar": "CAT", "Deere": "DE", "Microsoft": "MSFT", "NVIDIA": "NVDA"}.get(name)
                nodes[name] = conn.execute(
                    "INSERT INTO graph_nodes (name, normalized_name, company_id) VALUES (%s, %s, %s)"
                    " RETURNING node_id", (name, normalize(name), ours and company_id(ours))).fetchone()[0]
        conn.execute("INSERT INTO graph_links (source_node, relation, target_node, quote, accession,"
                     " section, knowledge_time, extracted_by) VALUES (%s, 'competitor_of', %s, %s, %s,"
                     " 'Item 1', '2025-02-14', 'test')", (nodes[source], nodes[target], quote, accession))

    for ticker, accession in (("CAT", "C-1"), ("MSFT", "M-1"), ("NVDA", "N-1")):
        stand_in_chunks(ticker, "Item 1", "text", accession=accession)
    for name in ("Deere Construction & Forestry", "CASE", "CNH Industrial N.V.", "Deere", "Doosan Group",
                 "Kubota Corporation", "Komatsu Ltd."):
        link(name, "Caterpillar", PARTS, "C-1")
    for name, quote in (("Google", CLOUD), ("Cisco Systems", CLOUD), ("Cisco", MORE), ("Amazon", CLOUD)):
        link(name, "Microsoft", quote, "M-1")
    for name in ("Alphabet Inc.", "Amazon"):
        link(name, "NVIDIA", CHIPS, "N-1")


def _stored(conn):
    return conn.execute(
        "SELECT t.name, string_agg(s.name, ', ' ORDER BY s.name) FROM graph_links l"
        " JOIN graph_nodes s ON s.node_id = l.source_node JOIN graph_nodes t ON t.node_id = l.target_node"
        " GROUP BY t.name ORDER BY t.name").fetchall()


def test_renormalize_plans_without_writing_then_applies_once(conn, old_rows, answer):
    before = _stored(conn)
    plan = make_plan(conn)
    assert _stored(conn) == before  # a plan writes nothing
    text = "\n".join(plan.lines())
    assert "merge   Google -> Alphabet Inc." in text and "merge   Cisco Systems -> Cisco" in text
    assert "drop    CNH Industrial N.V.: no link left" in text
    assert "5 links removed, 1 moved, 3 companies merged, 3 dropped" in text

    apply_plan(conn, plan)
    assert _stored(conn) == [("Caterpillar", "CASE, Deere, Komatsu Ltd."),
                             ("Microsoft", "Alphabet Inc., Amazon, Cisco"),
                             ("NVIDIA", "Alphabet Inc., Amazon")]
    names = {row[0] for row in conn.execute("SELECT name FROM graph_nodes").fetchall()}
    assert names == {"Alphabet Inc.", "Amazon", "CASE", "Caterpillar", "Cisco", "Deere", "Komatsu Ltd.",
                     "Microsoft", "NVIDIA"}
    assert not make_plan(conn)  # nothing left to do
    assert "Microsoft, NVIDIA" in headline(answer("Which companies name Google as a competitor?"))


# ---- through ask() ----


def test_ask_uses_the_graph_only_when_the_configuration_has_it(conn, graph):
    question = "What is the relationship between Caterpillar and Deere?"
    options = {"as_of": AS_OF, "settings": Settings(), "models": ModelSet(),
               "writer": NullTraceWriter()}
    on = ask(conn, question, configuration="with_graph", **options)
    assert (on.status, on.route, on.reason) == ("answered", "graph", None)
    assert on.trace.stages[0].stage == "graph" and on.trace.stages[0].output["links"]
    assert not on.trace.llm_calls
    for configuration in ("today", replace(get_configuration("with_graph"), graph=False)):
        off = ask(conn, question, configuration=configuration, **options)
        assert (off.status, off.route, off.citations) == ("refused", "graph", [])


def test_routing_does_not_depend_on_the_graph():
    assert classify("Which of Walmart's suppliers also supply Costco?", ["WMT", "COST"]).route == "graph"
    assert get_configuration("today").graph is False
