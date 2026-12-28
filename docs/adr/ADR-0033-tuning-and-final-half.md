# ADR-0033: A tuning half and a final half, and the 30-day rule for answer keys

| | |
|---|---|
| **Status** | Accepted and built. The split is drawn and frozen; no score on the set existed at that time |
| **Date** | 2026-12-28 |
| **Type** | Process |

## Context

The larger question set, `generated`, holds 120 questions written by Claude Code agents. Two things had to be
settled before the first score on it.

**Choosing and quoting on the same questions.** The evaluation plan (EV1) tries many settings and keeps the best.
Part of the lead of a winner is luck on exactly these questions. A number quoted from the questions that chose the
winner is too good.

**Keys that accepted too much.** A company often repeats a sentence from report to report. The program that freezes a
set therefore added every other filing that holds the same sentence, as long as it was public on the question's date.
The second agent (check 2 of [ADR-0032](ADR-0032-three-checks-no-manual-verification.md)) read all 120 keys and
refused 16. In 15 of them the reason was the same: the question names a period, and the key also accepted reports of
older periods. A search that returned the wrong quarter would have been scored as right.

## Decision

**1. `generated` is split once into two halves of 60 questions.** Settings are chosen on the tuning half. Numbers that
we quote come from the final half.

- The split is a committed file, `golden/halves.yaml`. A program draws it with a fixed seed and refuses to draw it twice.
- The draw is balanced: each company gives half of its questions to each side, and the kinds of question (reason, risk,
  segment, event, figure) are spread as evenly as that allows.
- A half is asked for by name: `generated_tuning` or `generated_final`. It behaves like a question set of its own, so its
  rows, its comparisons with the parent configuration and its table in the report stay separate.
- The answer keys belong to the whole set. A half has the fingerprint and the state of its set, and only a whole set can
  be checked.
- `golden_text` is not split. Only 26 of its questions can be scored for search. Half of that is 13, where one question
  moves a score by 0.08, and nine configurations had already been measured on all of it.

**2. Another filing counts as the same report only if it became public at most 30 days before the question's date.** A
press release and the quarterly report that follows it are days or weeks apart; two quarterly reports are about 90 days
apart. The filing the question was written from always counts.

## Consequences

- 31 keys lost places from older periods, and one quote was completed by hand (G064). Questions, dates and the quotes
  that the questions were written from did not change otherwise. The 32 changed keys were asked again, and check 2 then
  passed for all 120.
- The rule is strict for a few questions about a lasting event, where an older filing would also be a fair answer. This
  lowers the score of every configuration in the same way, so comparisons stay fair. The score itself is slightly too low.
- With 60 questions one question moves a score by 0.017. Small differences will not be proven on either half, and the
  report says so with its intervals.
- Whoever looks at the final half while choosing destroys it. No program can prevent that. The report shows every run, so
  it can at least be seen.

> **Good practice.** *Let the second reader look for the kind of mistake, not only for single mistakes.* Fifteen refusals with one
> reason are one fault in the program that made the keys. Repairing the rule repaired 31 keys, twice as many as the reader
> had named.
>
> In an interview: "My second check refused 16 of 120 keys. Fifteen had one cause, so I fixed the rule, not the keys, and had
> every changed key checked again."

**Turned down:** three parts instead of two (40 questions each are too few to see a difference); a new draw for each
experiment, called cross-validation (it uses the data better, but there would be no single untouched set to quote);
removing the other places altogether (then a search that returns the press release instead of the quarterly report, with
the same sentence, would be scored as wrong).
