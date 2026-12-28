"""The "which versions" side: configurations.yaml -> Configuration."""

from __future__ import annotations

import pytest

from us_rag.configurations import (
    ConfigurationError,
    get_configuration,
    load_configurations,
    parse_configurations,
)

BASE = """
today:
  router: rules
  rewrite: off
  search: {meaning: on, keyword: all_words}
  rerank: off
  context: top_results
  generate: written
  check: standard
  chunk_set: standard
  agent: off
  graph: off
  limits: {leg_k: 50, search_top_k: 20, passages_k: 8}
"""


def test_yaml_on_and_off_become_names_not_booleans():
    # YAML reads a bare `off` as False; the loader must turn it back into the version "off"
    c = parse_configurations(BASE)["today"]
    assert c.rewrite == "off" and c.rerank == "off"
    assert c.meaning is True and c.agent is False and c.graph is False
    assert (c.leg_k, c.search_top_k, c.passages_k) == (50, 20, 8)


def test_based_on_inherits_everything_else():
    text = BASE + "\nmeaning_only:\n  based_on: today\n  search: {keyword: off}\n"
    c = parse_configurations(text)["meaning_only"]
    assert c.meaning is True and c.keyword == "off"
    assert c.context == "top_results" and c.based_on == "today"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("x:\n  based_on: nowhere\n", "nowhere"),
        ("x:\n  based_on: today\n  rerank: magic\n", "magic"),
        ("x:\n  based_on: today\n  rerankk: off\n", "rerankk"),
        ("x:\n  based_on: today\n  search: {speed: on}\n", "speed"),
        ("x:\n  based_on: today\n  search: {meaning: off, keyword: off}\n", "at least one"),
        ("x:\n  based_on: today\n  context: parent_expansion\n", "parent_child"),
        ("x:\n  based_on: today\n  generate: passages\n  check: with_groundedness\n", "groundedness"),
        ("x:\n  based_on: today\n  limits: {passages_k: 0}\n", "passages_k"),
        ("x:\n  based_on: today\n  limits: {passages_k: 30}\n", "passages_k"),
        ("x:\n  based_on: y\ny:\n  based_on: x\n", "loop"),
        ("x:\n  rerank: off\n", "missing"),
    ],
)
def test_bad_files_stop_with_a_clear_message(body, message):
    with pytest.raises(ConfigurationError, match=message):
        parse_configurations(BASE + "\n" + body)


def test_an_unknown_name_lists_the_known_ones():
    with pytest.raises(ConfigurationError, match="today"):
        get_configuration("no_such_configuration")


def test_the_real_file_has_every_planned_configuration():
    names = set(load_configurations())
    assert names >= {
        "today", "meaning_only", "keyword_any_words", "keyword_learned_sparse", "with_rerank",
        "with_multi_query", "with_hyde", "with_decompose", "with_dedup", "small_chunks",
        "child_chunks", "parent_child", "passages_only", "with_groundedness", "with_model_router",
        "with_agent", "with_graph", "rerank_50", "rerank_50_any_words", "multi_query_checked",
    }


def test_the_larger_pool_reaches_the_reranker():
    c = load_configurations()
    assert c["rerank_50"].search_top_k == 50 > c["with_rerank"].search_top_k
    assert c["rerank_50"].leg_k >= 50  # one search alone can fill the pool
    assert c["rerank_50_any_words"].keyword == "any_words" and c["rerank_50_any_words"].needs_reranker


def test_every_real_configuration_changes_exactly_one_thing_from_its_parent():
    configurations = load_configurations()
    for c in configurations.values():
        if c.based_on is None:
            assert c.name == "today"
            continue
        parent = configurations[c.based_on].as_dict()
        changed = [k for k, v in c.as_dict().items()
                   if k not in ("name", "based_on") and v != parent[k]]
        assert len(changed) == 1, f"{c.name} changes {changed}"


def test_needs_llm_and_reranker():
    c = load_configurations()
    assert not c["passages_only"].needs_llm
    assert c["today"].needs_llm  # it writes answers
    assert c["with_rerank"].needs_reranker and not c["today"].needs_reranker
    assert not c["with_decompose"].rewrite_needs_llm
    assert c["with_hyde"].rewrite_needs_llm and c["multi_query_checked"].rewrite_needs_llm
