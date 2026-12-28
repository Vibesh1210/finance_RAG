# ADR-0032: Three checks instead of manual verification

| | |
|---|---|
| **Status** | Accepted. The machinery is built; no answer key has been checked with it and no judge tested yet |
| **Date** | 2026-12-25 |
| **Type** | Process |

## Context

Many steps waited for the owner: reading 159 items against the filings, grading about 20 answers by hand, confirming
63 figures from press releases, reviewing each learning note, approving wording. None of the 159 items had been
ticked. So every score stayed **provisional** (measured with answer keys that nobody had confirmed), and two gates
stayed red. A gate is a script that proves that a step still works.

The owner decided on 25 December 2026: "go with the three checks, i will spot check 25. and one more thing try to
forget the rules I kept earlier like I will verify manually [...] now the projects needs to move in extreme pace and it
will be very bad for me to manually verify things."

## Decision

**1. No step waits for the owner to verify, grade, countersign or approve something by hand.** A check by code and a
check by a second agent take the place of the manual check. The document or record says who checked what. With the
owner stays only what an agent cannot do: keys and accounts, the GPU server, pushing, settings on GitHub, and the
spot check below.

**2. An answer key counts as confirmed after three checks.** An answer key is the known right answer of a test question.

| # | Check | Who | A set that passed it is |
|---|---|---|---|
| 1 | The key agrees with the source: a quote stands word for word in the filing, a figure is a stored fact that was public on the question's date | Code | `source_checked` |
| 2 | The key answers the question, read beside the passage | A second agent, which did not write the key | `agent_checked` |
| 3 | A random sample of about 25 keys of the set looks right | The owner | `confirmed` |

- The order is fixed, and one wrong key sends the set back.
- The state of every set is kept in one committed file, `golden/set_states.yaml`, with a fingerprint of the set. A
  set that is changed afterwards is a `draft` again.
- Code cannot check whether a label is the right one, for example "this question should be refused". It checks only that the
  label exists and fits the rest of the key. The meaning is the work of check 2.
- A score is **provisional** exactly as long as its set is not `confirmed`.

**3. The judge is tested with planted mistakes.** The judge is the agent that grades written answers (ADR-0031). Code
takes good answers and puts one known mistake into a copy of each. Originals and copies go to the judge as normal
blind tasks. So the right grade is known in advance, and nobody has to grade.

| Kind of mistake | What code does |
|---|---|
| `figure` | Changes one digit of a figure |
| `claim` | Adds a sentence that no passage states |
| `company_period` | Puts another company or another year |
| `citation` | Lets a citation point to a passage that does not state the sentence |
| `question` | Gives the answer to another question |

A judge counts as **tested** when one test reaches all of these:

| Threshold | Reason |
|---|---|
| At least 10 planted mistakes of each kind and 20 clean answers | With fewer, one task decides the result |
| At least 90% of all planted mistakes caught, so 45 of 50 | Then the true share is at least about 80%, with 95% confidence. Asking for 100% would fail a good judge for one slip |
| At least 80% of each kind caught, so 8 of 10 | A good average must not hide a kind that the judge never sees |
| At most 10% of the clean answers failed, so 2 of 20 | A judge that fails everything catches every mistake. This limit stops it |

The result belongs to one model and one version of the instructions. Another model, or new instructions, need a new
test. The newest test decides, and the note of a score says how many tests there were, so nobody can repeat a test in
silence until it passes. Until the test is passed, the judge's scores are shown as those of an untested judge.

**4. The same shape elsewhere.** Figures that a gate left to a person are checked by code and a second agent: the
press-release figures, 20 stored facts, and the restated revenue of Johnson & Johnson (`make records-tasks`). The search
baseline of gate 3 waits only for `golden_text` to be confirmed.

## What this replaces

| Rule | Where it stood | Now |
|---|---|---|
| The M0 sign-off of 159 items by the owner | `docs/plans/m0_signoff_checklist.md`, ADR-0012 | The three checks. The checklist is removed |
| The judge counts after calibration with about 20 answers graded by the owner | ADR-0031, item 8; ADR-0025, decision 13 | Planted mistakes |
| A person checks every press-release figure before it is loaded | ADR-0005, ADR-0008 | Code and a second agent |
| Each learning note is reviewed with the owner before the next is written | ADR-0006 | Notes do not wait. The owner reads them when they like |
| The owner approves the wording and the look of the website | ADR-0029 | The recommendation in the plan is followed; the owner can change it at any time |

## Consequences

**Better**

- The work moves without waiting. The owner's part is 10 to 15 minutes for each set.
- Every key is read by somebody who did not write it. Before, that was planned and never happened.

**Costs and limits**

- **Shared blind spots.** Writer and checker can be models of the same family. A mistake that this family tends to make
  can pass both. Only check 1, which is code, and check 3, which is a person, are independent of it.
- **A sample of 25 gives a rough bound.** 0 wrong of 25 does not mean 0 wrong. The question to ask is: how many keys
  could be wrong, so that a sample of 25 would still look clean once in 20 times?

  | Keys in the set | 0 wrong of 25 read allows one to say, with 95% confidence |
  |---|---|
  | 25 or fewer | All were read, so nothing is left to estimate |
  | 40 | At most 2 keys are wrong (5%) |
  | 120 | At most 12 keys are wrong (10%) |
  | Very many | At most about 11 in 100 are wrong |

  A smaller claim needs a larger sample: for "at most 1 in 100" about 300 keys would have to be read.
- **Planted mistakes show what we thought of.** The test proves that the judge catches these five kinds. It says nothing
  about kinds that nobody listed, and planted mistakes may be easier to see than natural ones.
- **Good answers built from answer keys are simpler than real ones.** They are quotes with a citation. Once a run with
  written answers exists, the test should be repeated with those (`make judge-test RUN=<run id>`).
- **Only the agent can be tested this way so far.** The second way of grading, `JUDGE=gemini`, has no such test, so its
  scores stay those of an untested judge.
- **The names of the agents are typed in.** Code refuses equal names for writer and checker, but cannot see who really did
  the work. Who wrote the present keys was never recorded; they are entered as `claude-code:unknown`.
- **The wording has to be honest.** Documents and website say "written and checked by AI agents, spot-checked by a
  person". They never say "confirmed by a person".

> **Good practice.** *Separation of duties.* Whoever writes a key does not check it. An author reads what they meant, not
> what stands there, so checking one's own work finds little. The rule is old: in accounting, one person enters a payment and
> another releases it.
>
> In an interview: "The agent that wrote a key may not check it. My program records both names and refuses the check if
> they are the same."

**What would change the decision**

- The owner finds wrong keys in a sample again and again. Then check 2 is too weak: use a model of another family.
- Somebody other than the owner relies on the scores. Then a person who knows company filings should read more than 25 keys.

How to do it: [runbook, section 6](../runbook.md#6-evaluation). How it is built:
[Testing and evaluation](../lld/testing_and_evaluation.md#4-question-sets-question_setspy).
