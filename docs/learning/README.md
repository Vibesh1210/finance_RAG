# Learning notes

A learning note explains one idea of the field, such as how a search is scored, in the owner's own words.

- **Each note has** the idea in plain language, one picture to remember, and a few check-yourself questions with
  hidden answers.
- **Good practice boxes.** A block quote that opens with `**Good practice.**` names a practice of the field, what goes
  wrong without it, and how to say it in an interview.
- **No figures or facts of this project.** For those, a note links to the
  [high-level design](../hld.md) or to its [results](../hld.md#125-results-so-far).
- **A lesson from one experiment** goes on that experiment's card instead. The
  [template](../plans/EV1_evaluation_experiments.md#template-for-the-experiment-card) is in the plan of EV1, the
  evaluation experiments.
- Each note is built as a PDF, `<name>.pdf` beside `<name>.md`, by `make docs-pdf`.
- Notes are written one at a time, and each is reviewed with the owner before the next (ADR-0006).

The notes:

- How a RAG system is evaluated: [PDF](how_a_rag_system_is_evaluated.pdf), [Markdown](how_a_rag_system_is_evaluated.md).

`exercises/` holds five small optional Python exercises.
