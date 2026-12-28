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
- Notes do not wait for a review. The owner reads them when they like (ADR-0006, ADR-0032).

The notes:

- How a RAG system is evaluated: [PDF](how_a_rag_system_is_evaluated.pdf), [Markdown](how_a_rag_system_is_evaluated.md).
- How the models of a RAG system are chosen (embedder, reranker, LLM, their families, interview questions):
  [PDF](how_the_models_of_a_rag_system_are_chosen.pdf), [Markdown](how_the_models_of_a_rag_system_are_chosen.md).

`exercises/` holds five small optional Python exercises.
