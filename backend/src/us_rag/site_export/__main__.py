"""The export commands: python -m us_rag.site_export data | results | record | check"""

from __future__ import annotations

import argparse
import sys

from us_rag.db import connect_ro
from us_rag.env import load_env
from us_rag.settings import Settings, load_settings
from us_rag.site_export import check, corpus, recordings, results, stories
from us_rag.site_export.common import Exported, ExportError, write


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="us_rag.site_export", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("data", help="write everything except recordings")
    commands.add_parser("results", help="write configurations.json and results.json")
    commands.add_parser("check", help="check what is written, without writing")
    record = commands.add_parser("record", help="ask questions and save the answers")
    record.add_argument("--ids", required=True, help="'all', 'no-llm', or IDs with commas")
    record.add_argument("--confirm", action="store_true", help="allow the LLM calls")
    record.add_argument("--from-trace", action="store_true",
                        help="ask nothing: export the last saved run of these questions again")
    options = parser.parse_args(arguments)
    load_env()
    settings = load_settings()
    try:
        return {"data": _data, "results": _results, "check": _check, "record": _record}[
            options.command](settings, options)
    except ExportError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


def _save(settings: Settings, exported: Exported) -> None:
    changed = write(exported, secrets=recordings.secrets_of(settings))
    print(f"{'written  ' if changed else 'unchanged'} {exported.path}")


def _results(settings: Settings, _) -> int:
    for build in (results.configurations, results.results):
        _save(settings, build())
    return 0


def _data(settings: Settings, _) -> int:
    for build in check.FROM_FILES:
        _save(settings, build())
    with connect_ro() as conn:
        _save(settings, corpus.corpus(conn))
        for build in stories.STORIES.values():
            _save(settings, build(conn))
    return 0


def _record(settings: Settings, options) -> int:
    chosen = recordings.chosen(options.ids)
    if options.from_trace:
        for spec in chosen:
            _save(settings, recordings.from_old_run(spec, settings, connect_ro) if spec.only_old
                  else recordings.from_saved_trace(spec, settings, connect_ro))
        _save(settings, recordings.index())
        return 0
    calls = min(sum(spec.llm_calls for spec in chosen), recordings.MAX_LLM_CALLS)
    print(f"{len(chosen)} questions, at most {calls} LLM calls")
    if calls and not options.confirm:
        print("Nothing was asked. Add CONFIRM=1 to allow the calls: the free quota is about 20 a day.")
        return 2
    used = recordings.record(chosen, settings, max_calls=calls)
    print(f"{used} LLM calls made")
    return 0


def _check(settings: Settings, _) -> int:
    problems, notes = check.check(recordings.secrets_of(settings))
    for note in notes:
        print(f"note: {note}")
    for problem in problems:
        print(f"wrong: {problem}")
    files = len(check.exported_files())
    print(f"{files} files checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
