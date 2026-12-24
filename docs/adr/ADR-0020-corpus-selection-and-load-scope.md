# ADR-0020: Which filings and facts are loaded, and how a fourth quarter gets its dates

| | |
|---|---|
| **Status** | Accepted |
| **Date** | Decided in July 2026; written down 2026-09-26 |
| **Type** | Data |

## Context

Three questions needed a fixed answer:

1. Which filings belong to the collection, when every company's fiscal year starts on another date?
2. Which facts (tagged numbers) are loaded, when the SEC's feed holds everything a company ever filed?
3. Where do the dates of a fourth quarter come from, when no filing reports it alone?

## Decision

**1. Filings.** Each company has its own window, from the start of its fiscal 2024 to the end of its
fiscal 2025. Both dates come from the company's own reported annual periods and are compared with the
dates entered by hand. A mismatch stops the load (`CorpusError`).

- Annual and quarterly reports (10-K, 10-Q and their amendments) are included when the period they
  report ends inside the window.
- Event reports (8-K and amendments) are included when the SEC accepted them between the start of
  fiscal 2024 and the acceptance of the fiscal 2025 annual report. Otherwise the press release about
  the last quarter would be missed, because it comes out after the year ends.

**2. Facts.** A number is loaded when at least one filing of the collection reports it. The latest
earlier version of the same number, from before the window, is loaded too, as "what was reported
then". Its filing is registered with its dates only (`corpus = FALSE`, no file).

**3. Fourth quarter.** Its dates are what remains of the reported fiscal year after the reported third
quarter. Both limits are reported dates. No calendar formula is used (rule U8).

## Consequences

- Restatements of earlier periods can be seen, because the old value is there. This is how Johnson &
  Johnson's restatement was found.
- 389 filings are registered: 350 with their files and 39 with dates only. 41,175 facts are loaded.
- Code that counts filings or cuts them into chunks must use `documents.corpus`, because the 39 have
  no file.
