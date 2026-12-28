# Frontend plan: a site that shows how the filings system works

**What this is.** The plan for a website that explains the project with pictures and animations, for recruiters and for the owner's own learning. The step is called **UI1**: **u**ser **i**nterface, step **1**.

| | |
|---|---|
| **State** | Approved by the owner on 24 December 2026. Built on the branch `ui1/showcase-site`, not published yet. The questions of [section 8](#8-decisions) are settled |
| **Changed since** | On 28 December 2026 the pages were redesigned at the owner's wish: far less visible text, explanations in notes on the boxes, tabs on Results, Ask and Practice. Where this plan describes the layout of a page differently, the [design notes](design_notes.md) are right |
| **Decision record** | [ADR-0029](../../docs/adr/ADR-0029-showcase-site.md). It replaces an earlier proposal for a small local page built with Streamlit |
| **Place in the order** | [Status](../../docs/status.md#the-steps) |
| **The measuring side** | The step EV1, [evaluation experiments](../../docs/plans/EV1_evaluation_experiments.md), produces the charts of the Results page |

**Paths** are relative to the root of the repository. `lld/…` is short for `docs/lld/…`, and "HLD §8" means section 8 of `docs/hld.md`.

**The product in one paragraph.** A fast static website that explains, with real recorded runs, how a question about a company filing becomes a sourced answer. One map of the system stays in the same place on every page. Nine stepped animations each follow one real question or one real filing through a part of that map. A results page shows what has been measured and what has not. An "ask it" page replays real answers with their sources and their trace (the record of every step). A future page is written as pitch cards. A practice page hides the labels so the owner can redraw everything from memory.

**Two readers, equal weight.** A recruiter gives it two minutes. The owner uses it for months, to learn and to rehearse.

**Words used in this plan**

| Word | Meaning |
|---|---|
| Lane | One complete path from question to answer |
| Trace | One JSON record of everything that happened for one question |
| Chunk | A passage of a filing, the unit that search returns |
| Flow | One stepped animation on the site |
| Island | A small interactive part inside an otherwise plain HTML page |
| Recording | A real answer with its trace, exported once to a JSON file |
| ADR | Architecture decision record: a short note about one decision |
| HLD, LLD | High-level design: the parts and how they work together. Low-level design: one part in detail |
| Configuration | A named choice of one version for each stage of the system. There are 17 |
| Gate | A script that proves a build step still keeps its promises |
| LLM | Large language model: a model that reads and writes text |
| R1 | The step that built the present answering system |
| Provisional | Scored with a question set whose answer keys have not passed the three checks: by code, by a second agent, and by the owner on a random sample |

---

## 1. Approaches

| | A. Static site with islands | B. Single-page application | C. Streamlit page (old proposal) |
|---|---|---|---|
| What it is | Astro writes plain HTML at build time. Preact runs only the players, the map and the ask page | React and a router; everything is drawn in the browser | A Python page over the running system |
| Without a backend | Complete: text and pictures are in the HTML | Works with exported JSON, but a script error shows a blank page | Does not work: needs Python, the database and the models |
| Animation | Full control of SVG and CSS | Full control | Very little; every click reruns the script |
| On a phone | Good; little script to load | Good, with more script | Weak |
| Free permanent hosting | Any static host | Any static host | Needs a running server |
| Weight here | Already on disk: Astro 7.3.5, TypeScript, Playwright and axe are in `frontend/node_modules` (238 MB) from the parked attempt | A new dependency tree | Adds Python packages |
| Cost | Two ideas to learn: pages and islands | More code for routing, titles and loading states | None of the owner's animation request |

**Recommendation: A.** The recruiter's link must never be blank, and most of the site is explanation, which should be HTML. The tools are already on a disk that is nearly full. Approach C does not meet the new request.

### Exact libraries

| Need | Choice | Why it is light enough |
|---|---|---|
| Pages and build | `astro` 7.3.5, pinned as in the parked `package.json` | Installed already. Ships no script by default |
| Interactive parts | `preact` with `@astrojs/preact` | Preact is a few kilobytes in the browser |
| Animation | **No library.** CSS transitions, plus the browser's Web Animations API for a token that travels along a line | Nothing to download. See "one rule" below |
| Diagrams | **No library.** Hand-placed SVG from typed scene files | The largest scene has about 14 boxes. Automatic layout moves boxes when text changes, which destroys the "same place every time" memory aid |
| Charts | Hand-written SVG | The first version needs three simple chart forms. The charts of EV1 (section 2.4) add their forms one at a time |
| Validation | `zod`, already in Astro's tree | Every data file is checked at build time |
| Fonts | `@fontsource-variable/public-sans`, `@fontsource/ibm-plex-mono` (weights 400 and 500) | Self-hosted, Latin subset only, about 100 KB in the browser |
| Tests | `@playwright/test` 1.63.0 and `@axe-core/playwright` 4.13.0, already installed | Chromium is already in the Playwright cache |

**The builder must check at install time** (not verified here, because this was a no-network task):

- that `@astrojs/preact` has a release for Astro 7. If not, mount Preact from ordinary `<script>` modules; Vite compiles the JSX;
- which Chromium revision Playwright 1.63.0 wants: `npx playwright install --dry-run`. Revisions 1208 and 1234 are cached. Do not download another gigabyte if one of them fits.

### The one rule of the animation engine

**A step is a complete picture, not a movement.** Each flow is a list of steps. Each step states which boxes are lit, which lines are drawn, where each token stands and which data panel is open. The player draws step *n*; CSS moves things from the last state to the new one. So pause, back, replay, jumping to a step, a link to a step and reduced motion all work without extra code, and an animation can never end in a half-finished state.

### Can the documents' diagrams be reused?

Partly. The HLD (high-level design, `docs/hld.md`) has 22 diagrams drawn in text characters. `docs/tools/diagram_svg.py` turns them into flat SVG strokes for the PDF. That output has no notion of "the router box", so it cannot be animated. Use it in two ways:

1. as "the original drawing" in a fold-out under each flow, so the site and the document can be compared;
2. as a check: its `_boxes()` method finds boxes and their text. The export writes these labels, and a test fails if a box named in a flow no longer exists in the HLD.

### What to keep from the parked branch `px1/sources-preview`

Keep the tool versions, `package-lock.json` as a starting point, `playwright.config.ts`, and the idea of `scripts/capture-example.py` (it records file hashes with each example). Do not keep the look (green, sidebar, many equal cards) or the "Soon" badges. **Read the branch with `git show`; do not switch to it.**

---

## 2. Site map

Order in the top navigation: **Map · Flows · Results · Ask · Decisions · Future · Practice**. The glossary is in the footer and opens from any underlined term.

Every page has the same skeleton: one-sentence claim, the picture, the explanation, "Picture to remember", "Check yourself" (2 or 3 questions), then "Where this comes from" with links to the repository.

### 2.1 Home, `/`

- **Recruiter:** understands the project in two minutes. **Owner:** the opening of the pitch.

| Element | Content | Source |
|---|---|---|
| Headline | "Ask about a company filing. Get the exact figure with its source, or an honest no." | HLD §2, ideas 1 and 4 |
| Live map | The system map replays Apple's net sales question once, about 20 seconds, with controls | Recording `aapl-net-sales-fy2025` |
| Four facts | 10 companies; 350 filings used; 41,175 facts; 7,037 chunks | `corpus.json`, from the database; HLD §3.2 |
| Why it is hard | Three of the five traps: a computed fourth quarter, a restated figure, a bank without gross margin | HLD §3.3 |
| What is proven | Gate R1 (the script that tests the answering side) 47 of 47; 2,373 tests; 0 leaks from the future in every measured run; 11 of 17 configurations measured, scores provisional | `docs/status.md`; `results.jsonl` |
| Three doors | "Watch a question", "See the results", "What comes next" | – |

**The two minutes:** 0:00 headline and map replay; 0:25 four facts; 0:40 the three traps; 1:10 one flow (finding the chunks); 1:40 results summary; 1:55 future.

### 2.2 The map, `/map`

- **Recruiter:** sees the architecture and clicks what they know. **Owner:** the picture to redraw.

| Element | Content | Source |
|---|---|---|
| System map | All parts of HLD §7 plus loading | HLD §2 and §7 |
| Box panel | What it is for, how it works, the choice made, the code path, a link to its flow | HLD §8.1 to §8.12, §7 "Where the code is" |
| View switch | "One question", "Loading", "Where it runs", "Who talks to it" | HLD §7, §9.5, §15.1, §6 |
| "Break something" | Switch off the LLM, reranker, embedder or database. The map shows which lanes still work and what the user sees | HLD §17 table |
| Data drawer | The tables and how they relate | HLD §10.1; `docs/lld/data_model.md` |

The "break something" switch is worth building well: it shows engineering judgement in one click. Text shown for "LLM off": "Exact figures still work. Text questions return the best passages, with sources."

### 2.3 Flows, `/flows` and `/flows/<name>`

An index with nine small still pictures, then one page per flow. Storyboards are in section 3.

| # | Page | Purpose for a recruiter | Purpose for the owner | Main sources |
|---|---|---|---|---|
| 1 | `ingestion` | Real data work, politely done | Facts and text part ways here | HLD §2, §8.12; `lld/ingestion.md` §1 to §4 |
| 2 | `chunking` | Trade-offs in chunk size | What a chunk, an overlap and a vector are | HLD §8.12, §9.5; `lld/ingestion.md` §4, §8 |
| 3 | `router` | Cheap, readable decisions | The order of the questions | HLD §8.2; `lld/answering.md` §2 |
| 4 | `numbers` | Exactness without a model | Tag, dates, as-of, sentence | HLD §8.3, §9.1; `lld/numbers_engine.md` |
| 5 | `text` | The full six stages, and how chunks are found | The centre of the subject | HLD §8.4, §9.2, §9.4; `lld/retrieval.md` |
| 6 | `agent` | An agent with real guards | Plan, tool, result, check | HLD §8.5, §9.3; `lld/agent_lane.md` |
| 7 | `graph` | Knows when a graph helps | Links that carry a quote | HLD §8.7; `lld/graph_example.md` |
| 8 | `as-of` | No hindsight | The two clocks | HLD §10.4; `lld/data_model.md` |
| 9 | `checking` | Does not trust the model | Draft, check, one retry, or no answer | HLD §8.4.6; `lld/answering.md` §4 |

Two smaller stepped pictures sit inside other pages: **one evaluation run** (HLD §9.6) on Results, and **the model gateway** (HLD §8.8) on the map.

### 2.4 Results, `/results`

- **Recruiter:** sees honest measurement. **Owner:** learns what each score means and what may be claimed.

**This page is the measuring dashboard.** It starts with what is measured today: 11 of the 17 configurations, and 6 shown as "not measured yet". It then grows, chart by chart, into a "Measurements" section as the experiments of EV1 deliver results.

**The page on its first day**

| Element | Content | Source |
|---|---|---|
| Banner, always visible | "Provisional. The answer keys are drafts, and 26 questions are few." | `report.md`; HLD §12.1 |
| Switchboard | 17 rows, one per configuration (a named choice of one version per stage). Columns are the stages. In each row the one changed cell is marked | `configurations.yaml` through `configurations.json` |
| Score plot | One score at a time: a dot per configuration, a line for its parent. Default score: recall@10 | `results.json` |
| Question strip | 26 squares per row: won, lost or tied against the parent, with question numbers | `comparisons` in `results.jsonl` |
| Not measured yet | The six rows stay in place, hatched, each with what it needs | `status.md`, "Not measured" |
| Whole answers | Numbers 17 of 18 with the one miss explained; the text, number and relationship sets | `report.md`; HLD §12.5 |
| Learn the scores | The worked example of HLD §12.3 as a small picture, marked "made-up figures" | HLD §12.3 |
| Sign test | Slider for won and lost; shows the chance of such a split by luck | HLD §12.2 |
| One evaluation run | Ten steps | HLD §9.6 |

Three notes must stand beside the plot, not in a footnote:

- `small_chunks` is the only row where a difference passes the sign test (MRR, 11 won, 2 lost), and with this many comparisons one can pass by luck;
- `with_rerank` was made with an older version of the code, and its time (96.61 s for the middle question) is no fair measure;
- "answered" does not mean "right".

**The charts that EV1 adds**

What each one shows, how its score is computed and when it is done stands in the [EV1 plan](../../docs/plans/EV1_evaluation_experiments.md), under the number given here. It is not repeated.

| Group | Charts (EV1 number) |
|---|---|
| Question sets | What each set contains (1.6) |
| Search | The ladder, a staircase from plain RAG to the best row (2.1); recall curve (2.2); parameter sweeps (2.3); chunk size (2.4); reranker (2.5); two embedding models, optional (2.6); the funnel "where the answer gets lost" (2.7); the vector index (2.8) |
| Answers | Answer quality, with the judge's agreement beside it (3.1, 3.2); grid of planted mistakes (3.3); refusing well (3.4); plain RAG beside our system (3.5); agent steps and success (3.6); router grid (3.7); writers and prompts (3.8) |
| Robustness | Consistency, typos, time travel, planted instructions, repeatability (4.1 to 4.5) |
| Speed, load, cost | Time per stage (5.1); load (5.2); cold start (5.3); cost per answer (5.4); laptop against cloud (5.5); scale (5.6); the decision chart (5.7) |
| Failures and history | Causes of failure (7); each score over time (8.2) |
| Outside proof | The public question set, if the owner wants it (9) |

**Rules for every chart** (from the EV1 plan)

- It carries four lines: how to read it, what we predicted, what we found, the interview question it answers.
- Clicking a question opens its trace: what was searched, found, kept, written and checked.
- A table of questions against configurations (green won, red lost) sits at the centre and links all the charts. Won and lost are also marked by a sign, because colour alone must not carry a meaning (section 4).
- Every score shows its number of questions, and its range once EV1 computes one.
- Scores from draft keys stay labelled provisional. A chart without data shows "not measured yet".

### 2.5 Ask, `/ask`

- **Recruiter:** tries it. **Owner:** opens the record of any step.

| Element | Content | Source |
|---|---|---|
| Mode label | "Recorded on <date>, code <version>" or "Live" | Recording file |
| Question picker | Recorded questions, grouped by what they show, with a filter box | `recordings/index.json` |
| Answer | Status, text, as-of date, reason | `status`, `text`, `reason` |
| Sources | Company, form, section, date it became public, link to sec.gov | `citations`, joined with `filings` |
| Passages | Text of the passages used, with the cited ones first | `passages` |
| Trace | A timeline of stages with times. Opens to details, then to raw JSON | `trace` |
| "Play this on the map" | Replays the lane of this answer | `trace.routing`, `trace.stages` |

If someone types a question that has no recording, the page says: "This copy replays recorded questions. The nearest ones are:" and lists three by shared words. It never invents an answer.

### 2.6 Decisions, `/decisions`

- **Recruiter:** sees reasons. **Owner:** rehearses "why did you…?"

Fourteen decisions from HLD §23. Each opens to: the choice, the reason, what was turned down, what would change it (HLD §11), and the ADR where one exists. Filters: data, search, models, trust, measurement. First on the page are the five that interviewers ask about most: one database (HLD §11.1), rules as router (ADR-0014), our own loop instead of a framework (§11.9, §11.12), figures never from a model, and the optional LLM (ADR-0025).

### 2.7 Future, `/future`

- **Recruiter:** sees that limits are understood. **Owner:** pitches from it.

**The page has one repeated form, the pitch card:**

1. **Say it in one breath**: one spoken sentence.
2. **Today**: what exists.
3. **Next**: what would be added.
4. **Why not yet**: the honest reason.
5. **What would bring it in**: the condition.
6. **The room already left**: which part of the design it plugs into. Pressing it lights that box on the map.

At the top, the system map shows today's parts solid and future parts as outlines. Choosing a card draws its outline into place.

**Group 1: next in line** (HLD §21; `docs/status.md`)

| Card | Today | Next | Why not yet | Brings it in | Room already left |
|---|---|---|---|---|---|
| Models on a GPU server | Embedder and reranker run inside the laptop process | Our model server on a GPU machine | The machine has not been connected | The connection | Every model is reached through one gateway, in-process or over HTTP |
| A hosted LLM | Passages by default; a few answers written by Gemini | Written answers and agent runs without a daily limit | No model or server chosen | The GPU server | The gateway already speaks the OpenAI-style format |
| The six missing rows | 11 of 17 measured | All 17 | One needs word weights, five need an LLM with enough calls | The two cards above | Runner, table and configurations exist |
| A larger, confirmed question set | 26 text questions, draft keys | More questions, written and checked by agents, with a random sample read by the owner | Not written yet; it needs the database | Before any default changes | The generator is built; keys use quotes, so they fit any chunk size |
| Cloud deployment | Laptop only | Build, measure and remove a stack on AWS | Where the models run, and the cost, are open | Its own ADR | Small container without a model; one ordinary PostgreSQL; works without an LLM |

**Group 2: when other people depend on it** (HLD §21.2)

| Card | Today | Why not yet | Brings it in | Room already left |
|---|---|---|---|---|
| Login and permissions | None; listens on this machine only | One user | Before anyone else can reach it | The API is one thin layer; answering uses a read-only database login |
| Answer cache | None | Nothing repeats enough | Repeated questions or measured slowness | Date, configuration and chunk set are already recorded for each answer. A key also needs the data version |
| New filings by themselves | Loaded by hand | The collection is fixed to two fiscal years | Data must stay current | Loading steps skip what is done, so they can be repeated |
| Live monitoring and trace export | One trace per question, in files | One person reads them | The service runs all day | The trace already holds times, tokens and failures |
| Streaming answers | Answer appears when complete | It conflicts with checking first | Waiting becomes a problem | None. Say so: this one costs a design change |
| Follow-up questions | Each question stands alone | Adds state to every part | The system is used in conversation | None in the API today. Say so |

**Group 3: richer data** (HLD §21.1)

| Card | Today | Why not yet | Brings it in | Room already left |
|---|---|---|---|---|
| Exact segment figures | Answered from text | Error-prone loading, checks by hand | Segment questions need exact values | `segment_value` exists and always declines |
| "Reported then" beside "reported now" | Both values are stored | No answer shows them together | A test question asks for it | Old and new rows are linked |
| Press-release figures | 63 rows from three companies wait for a check | Free quota ended | First-announced figures matter | Extraction and loading steps exist |
| Share prices | Tables empty | No access key for the data source | The key | Tables and loader exist |
| Tables read as tables; notes to the statements | Plain text; left out | Fragile extraction; no test question needs them | Such questions fail or are added | Raw filings are kept, so nothing is downloaded again |

**Group 4: larger scale** (HLD §18, marked "estimate, not built")

A slider with two stops: today, and 500 companies over ten years. Chunks go from 7,037 to about 1.8 million, vectors from about 29 MB to about 7 GB. Then the five parts that would strain, in order, with what would change. Further cards: a larger graph; training the embedder; an index split by company.

**Not planned, by choice:** call transcripts, real-time prices, licensed identifiers and more companies, with reasons from HLD §21.3.

**Cloud picture.** A stepped still of the draft in `cloud_migration/RAG_AWS_Deployment_Plan.md` §1: visitor, load balancer, API container, database, secrets, Gemini. It carries the label "Draft. Nothing is deployed." The plan was written before R1 and says the container holds the embedder; the container now holds no model. Show the models as an open question mark, as `docs/status.md` does. Show no cloud cost or speed until one is measured.

### 2.8 Practice, `/practice`

- **Recruiter:** optional. **Owner:** the reason to come back.

| Tool | How it works |
|---|---|
| Redraw mode | Any picture with its labels hidden. Press a box to reveal it, or drag labels into place. On a phone: choose the label from a list. Also reached by a "Hide labels" button on every flow |
| Next step? | The flow stops and asks "What happens next?" with three choices taken from its own steps |
| Check yourself | Questions with hidden answers, first those in §10 of a removed learning document (`git show b3de050:docs/learning_docs/00_how_to_understand_this_project.md`), checked against the HLD |
| Pitch rehearsal | A timer for 30 seconds, 2 minutes, and the future. Shows key words first and the full text on request |
| Memory wall | All "pictures to remember" on one printable page |

Progress is kept in the browser's local storage only. The pitch text is written from the HLD, and it does not wait for an approval. An older pitch can serve as a start (`git show b3de050:docs/learning_docs/project_story.md`), but parts of it describe the older plan: it says trends are not wired up and that a demo is planned.

### 2.9 Glossary, `/glossary`, and About, `/about`

- **Glossary:** HLD §24. The first use of a term on each page is underlined and explained in place.
- **About:** what is recorded, when, with which code version; what "provisional" means; the sentence "Not investment advice"; contact links if the owner wants them.

### 2.10 Where each of the 22 HLD diagrams goes

| HLD diagram | Page | HLD diagram | Page |
|---|---|---|---|
| §2 summary | Home | §8.12 indexing | Chunking |
| §6 context | Map, "Who talks to it" | §9.1 number sequence | Numbers |
| §7 architecture | Map | §9.2 text sequence | Text |
| §8.2 router | Router | §9.3 agent sequence | Agent |
| §8.3 numbers lane | Numbers | §9.4 no LLM | Text, "LLM off" |
| §8.4 text lane | Text | §9.5 indexing sequence | Chunking |
| §8.4.2 search | Text, step 3 on | §9.6 evaluation run | Results |
| §8.5 agent lane | Agent | §10.1 data | Map, data drawer |
| §8.7 graph | Graph | §10.4 two clocks | As-of |
| §8.8 gateway | Map, gateway panel | §12 evaluation | Results |
| §8.9 configuration | Results | §15.1 laptop | Map, "Where it runs" |

---

## 3. Storyboards

### 3.0 Rules for all flows

**Layout.** Wide screen: picture on the left (two thirds), step text and data panel on the right (one third), controls under the picture. Above the picture, a small copy of the system map with the present part lit: "you are here".

**Controls.** Back, play or pause, next, replay, step dots, "Hide labels". Keys: left and right arrows, space, `R`, `L` for labels. The step is in the address (`?step=4`), so the owner can open a pitch at an exact picture.

**Timing.** The picture changes in 450 ms. A token travels for 700 ms. When playing, a step stays for 1.2 s plus 55 ms per character of its text. Recorded times are shown as text ("recorded: 16.9 ms"), and the page says that playback is slowed down.

**Text.** At most two lines per step, at most 160 characters. Lines in quotation marks below are the text to show.

**Colour.** Each lane has one colour on the whole site. Red-pink belongs to time, that is to the as-of date.

**Recording label.** Each flow names its run and code version in small text under the picture.

---

### 3.1 Ingestion: one filing becomes facts and text

**Example.** Apple's annual report for fiscal 2025, accession number (the SEC's ID for a filing) `0000320193-25-000079`, public on 31 October 2025 at 10:01:26 UTC, file `aapl-20250927.htm`. Source: `blobs/submissions/CIK0000320193.json`; `lld/ingestion.md`.

**Scene.** Left: SEC. Centre: a stack "raw files". Then two tracks: upper "facts" (blue), lower "text" (amber). Right: one database box.

| Step | What changes | Text |
|---|---|---|
| 1 | SEC box lights. The address card with a contact name and "8 requests a second" appears | "The SEC publishes every filing for free. Our program gives a contact address and stays below the allowed speed." |
| 2 | A document token travels to "raw files" and stays there | "The report is downloaded once and kept as it is. Nothing has to be fetched twice." |
| 3 | A red-pink stamp "public 31 Oct 2025" lands on the document | "Its public time is noted. This stamp decides later who may see it." |
| 4 | The document splits: a small table card goes up, a page goes down | "Now it parts ways. Tagged numbers go up, sentences go down." |
| 5 | The upper card shows tag, 416,161,000,000, 29 Sep 2024 to 27 Sep 2025 | "The SEC tags each figure. This one is Apple's revenue, with its first and last day." |
| 6 | A false label "fy / fp" is struck through; the dates light up | "Labels in the data describe the report, not the number. Only the dates are trusted." |
| 7 | Lower page: four sections light (1, 1A, 7, 7A); the financial statements are greyed | "Four sections of text are kept. The statements are left out, because their numbers came through the tags." |
| 8 | Both cards enter the database, each still wearing the stamp | "Both end in one database, each with the time it became public." |

**Picture to remember:** "One filing, one stamp, two tracks."
**Data gap:** the full list of sections with their lengths must be exported from the stored filing.

---

### 3.2 Chunking and indexing: a section becomes searchable

**Example.** Item 1A (risks) of the same Apple report. Chunks 268 and 269 are neighbours, and the recorded answer to question F23 holds the text of both.

**Scene.** A tall page strip on the left. Three rulers beside it. On the right a grid of small squares, 32 by 32, for 1,024 numbers.

| Step | What changes | Text |
|---|---|---|
| 1 | The strip of Item 1A appears, with its real length | "This is the risk section of one report. It is far too long to compare with a question." |
| 2 | Paragraphs stack into a block until a line marked 800 | "Paragraphs are packed until about 800 tokens. A token is roughly three quarters of a word." |
| 3 | The block becomes chunk 268. The next begins higher up; the shared text is shaded | "The next chunk repeats the end of the last one, so a thought at the border is not lost." |
| 4 | The shared sentence is shown in both: "Additionally, the Company's new products often utilize custom components available from only one source." | "Here is the real overlap between chunks 268 and 269." |
| 5 | A wall appears between Item 1A and the next section | "A chunk never crosses into another section. Every citation can name its section." |
| 6 | The rulers slide in: 800, 400, 200 inside 1,000 | "Three ways of cutting are stored side by side: 7,037 chunks, 11,932 chunks, or 24,674 small ones inside 4,226 larger ones." |
| 7 | Chunk 268 enters the embedder; the grid fills with its real vector | "A model turns the text into 1,024 numbers that stand for its meaning. That list is a vector." |
| 8 | Text, filing, section, public time and vector drop into one row. A counter of 16 fills, then "complete" | "Chunks are saved in groups of 16. Search refuses a set that is not complete." |

**Picture to remember:** "Cut inside the section, overlap the edges, keep the stamp."
**Accuracy note.** The overlap is made of whole paragraphs until at least 100 estimated tokens are reached (`ingest/narrative.py`), so in this pair the repeated part is longer than 100 tokens. Do not label it "100".
**Data gap:** the vector values are not in any file. They must be exported.

---

### 3.3 Router: which way does a question go?

**Example.** Seven real questions fall through the same column of tests. Six are recorded.

**Scene.** A vertical column of the eight tests from HLD §8.2, exits on the right. Exits are coloured by lane. Question cards wait at the top.

| Step | Question card | Falls to | Text |
|---|---|---|---|
| 1 | (all) | Company names light up | "First, code finds the companies. 'CAT' counts only in capitals, so a cat stays a cat." |
| 2 | "What is Apple's CUSIP number?" | Test 1, refuse | "Out of scope: this kind of number is not stored. Refusing is a correct result." |
| 3 | "Compare ExxonMobil's revenue to Chevron's for fiscal 2024." | Test 2, ask back | "Chevron is not one of the ten companies, so the system says so." |
| 4 | "How fast did NVIDIA's revenue grow in fiscal 2025?" | Test 3, agent (if on) | "This needs a calculation, so it goes to the agent, if the agent is switched on." |
| 5 | "What risks did Apple disclose about its supply chain and manufacturing concentration?" | Test 4, text lane | "'Risks' and 'disclose' ask about words, so the filings are searched." |
| 6 | "What was Apple's Q3 2024 revenue?" | Test 6, ask back | "Fiscal or calendar quarter? The two differ, so the system asks." |
| 7 | "What was Apple's iPhone revenue?" | Test 7, text lane | "The facts hold company totals only. A total here would be a right number for the wrong question." |
| 8 | "What was Apple's total net sales for fiscal year 2025?" | Test 8, numbers lane | "A company, a figure and a period, with nothing left over. This one gets an exact lookup." |

Test 5 (suppliers and competitors) is lit in passing with the note "graph, if on; otherwise refused".
**Picture to remember:** "Fall until something catches you. The dangerous questions are caught first."
**Data gap:** the iPhone question is in the HLD but has no recorded trace. No model that writes is needed to record it.

---

### 3.4 Numbers lane: an exact figure without a model

**Example.** "What was Apple's total net sales for fiscal year 2025?", as of 1 March 2026. Recorded: 16.9 ms, run `20261223T222928Z_today_golden_numbers`. Second part: Caterpillar's fourth quarter of 2024, same run.

**Scene.** The question as words in a row. Below it three table cards: calendar, registry, facts. A sentence frame at the bottom.

| Step | What changes | Text |
|---|---|---|
| 1 | Each word drops into a tray: company, metric, period, harmless | "Every word must be accounted for. One unknown word is enough to hold back the figure." |
| 2 | "fiscal year 2025" opens the calendar card: 29 Sep 2024 to 27 Sep 2025 | "The dates are looked up in a table. Apple's year is not the calendar year." |
| 3 | "net sales" opens the registry card: `RevenueFromContractWithCustomerExcludingAssessedTax` | "A list says which tag Apple uses. For Apple, net sales and revenue are the same line." |
| 4 | Tag, dates and as-of date slide together into the facts card. One row lights | "Tag, dates and as-of date must all fit. One row is left: 416,161,000,000." |
| 5 | The row, still with its filing ID, drops into the sentence frame | "Code fills a fixed sentence. No model took part." |
| 6 | The answer: "AAPL's net sales for FY2025 was $416,161 million" with its source | "The filing ID travels with the number from start to end." |
| 7 | New card: Caterpillar, fourth quarter. A full-year bar of 64,809 | "Second case: nobody files a fourth quarter alone. The year is filed." |
| 8 | Three pieces are cut off: 15,799, 16,689, 16,106. The rest is 16,215 | "Code subtracts three quarters from the year: $16,215 million. All four filings are cited." |

**Fold-out, the honest miss:** this is the one number of 18 that the evaluation counts as wrong. The draft key says $16,200 million, a rounded figure from the press release (HLD §12.5).
**Picture to remember:** "Words into trays, three lookups, one sentence."

---

### 3.5 Text lane: six stages, and how chunks are found

**This is the main flow. Build it first after the numbers lane.**

**Example.** Question F23: "What risks did Apple disclose about its supply chain and manufacturing concentration?", as of 1 March 2026. Three recorded runs of the same question:

| Part | Run | What it shows |
|---|---|---|
| Default search | `20261223T222647Z_today_golden_text` | Search by words finds nothing |
| Search by any word | `20261223T222647Z_keyword_any_words_golden_text` | Two lists and their fusion |
| Reranking | `20261223T204340Z_with_rerank_golden_text` | New order after a careful reading |

**Scene.** Six stage boxes in a row at the top. Below: two columns of ranked chips ("by meaning", "by words"), a third column "fused", then eight passage slots with a budget bar. A chip shows chunk number, form and year, and section. **A chip keeps its identity in every step**, so the eye can follow it. Follow chip 151 in full colour; the rest are quieter.

| Step | What changes | Text |
|---|---|---|
| 1 | Question with a stamp "as of 1 Mar 2026" and a tag "Apple" | "The question carries two limits: only Apple, and only what was public by this date." |
| 2 | **Rewrite.** The box opens, shows four versions, "off" is chosen | "Stage 1 can reword the question. By default it does not." |
| 3 | **Search by meaning.** The question becomes a vector. Chips line up on a ruler of measured distance | "The question becomes a vector too. The 50 chunks closest in meaning come back." |
| 4 | Left column fills: 269, 151, 268, 261, 168, 159, 226, 236… | "Ranked by meaning, chunk 269 is first and chunk 151 is second." |
| 5 | **Search by words.** Setting "all words": the right column stays empty | "By default a chunk must hold every important word. For this question none does." |
| 6 | Setting changes to "any words". The column fills; 151 is first, 226 second, 261 fifth, 269 ninth | "Asking for some of the words finds chunks. Now chunk 151 is first." |
| 7 | **Fusion.** Two lines run from 151's places into the third column: 1/62 + 1/61 = 0.0325 | "Only positions count: 1 / (60 + position) from each list, added up." |
| 8 | Third column settles: 151, 226, 261, 269, 268… | "Chunk 151 wins, because two different methods agree. This is reciprocal rank fusion." |
| 9 | **Rerank.** New label: "separate run, started from the meaning list". Pairs question + chunk pass a lens | "A slower model can read the question and each chunk together, and score the pair." |
| 10 | Chips reorder: 226 from 7th to 1st, 155 from 19th to 5th, 269 from 1st to 6th | "Chunk 155 climbs from 19th to 5th. Chunk 269 falls from 1st to 6th." |
| 11 | **Context.** Back in the fused run. Eight chips drop into slots; the bar fills to 4,889 of 6,000 | "At most eight passages, at most 6,000 tokens. A passage is never cut." |
| 12 | **Generate.** Passages get labels p1 to p8. Draft text with labels | "An LLM may write only from these passages, and names one after each statement." |
| 13 | **Check.** Labels and figures are compared with the passages; then labels become filings | "Code checks every citation and figure. Then the labels become real filings." |

**The switch "LLM off"** replaces steps 12 and 13 with one: the best three passages, reason `no_llm`. "No model wrote anything. You get the best three passages with their sources." This is the default today (HLD §9.4).

**Side panel: other versions.** `decompose` (one search per company), `parent_child` (search small, read large) and `dedup` (drop repeats only if the numbers repeat too) each get a still picture and their results row. `multi_query` and `hyde` (search with an imagined answer) get a still and the label "not measured yet".

**Honest note on the page.** In this run the right section is found (third in the fused list), but neither of the two sentences in the draft answer key is among the eight passages. That is a real result and a good example of why sentences are scored as well as sections.

**Picture to remember:** "Two searches, one list, a second reading, eight passages, then write and check."

**Data gaps**

- Steps 12 and 13 have no recording for this question. One Gemini call is needed.
- Until then, use the recorded written answer to "How did Apple's gross margin in fiscal 2025 compare with fiscal 2024?" (run `20261223T223202Z_with_agent_multi_step`; 4 figures checked, passed) as "a second question". **Label it with its code version.** The router has changed since: today this question goes to the agent, or to the numbers lane when the agent is off.
- Distances for step 3 are not in the trace. They must be exported.
- The rerank run used estimated token counts and passed on seven passages, 5,991 of 6,000. Do not mix its passages with step 11.

---

### 3.6 Agent lane: plan, call, check

**Example.** "How fast did NVIDIA's revenue grow in fiscal 2025?" Recorded on 24 December 2026 with a real LLM: three replies, 4.65 s, run `20261224T112755Z_with_agent_multi_step`.

**Scene.** Centre: "our loop" with six step lamps. Left: the LLM. Right: five tools. Below: a shelf for results.

| Step | What changes | Text |
|---|---|---|
| 1 | Question enters the loop. Six lamps, all off | "An agent is an LLM that picks the next step itself. It gets six steps, no more." |
| 2 | LLM returns a card: `{"action": "get_series", "company": "NVDA", "metric": "revenue", "last_n": 3}`. Lamp 1 | "The LLM asks for a tool. It does not get to run anything." |
| 3 | Our code adds a stamp "as of 1 Mar 2026" to the card | "Code adds the date. A request that names a date itself is refused." |
| 4 | The tool returns two results to the shelf: r1 = 60,922 and r2 = 130,497 (million dollars) | "Two years are loaded, so two figures come back, named r1 and r2." |
| 5 | Card: `{"action": "calculate", "operation": "percent_change", "inputs": ["r1", "r2"]}`. Lamp 2 | "It may ask for a calculation, but only with names. It cannot type in a number." |
| 6 | Code computes; r3 = 114.2% goes on the shelf, tied to r1 and r2 | "Code does the arithmetic: r3 is 114.2 percent." |
| 7 | Card "finish" with its sentence. Lamp 3. Lines run from each figure to r3 and its inputs | "The LLM writes the sentence. Code compares each figure with the result it cites." |
| 8 | Answer with the source filing | "Four figures checked, all supported. Three of six steps used." |

**Label on the page:** "One question answered with a real LLM. This lane has no results row and is off by default. The rules have become stricter since this run."
**Picture to remember:** "The model points, the code fetches, the code counts, the code checks."

---

### 3.7 Graph lane: links that carry a quote

**Example.** "Which companies name Costco as a competitor?" and "Who are NVIDIA's suppliers?", both recorded with `with_graph` on 24 December 2026.

**Scene.** Upper half "built once, by hand"; lower half "for every question". Points are companies, lines are links.

| Step | What changes | Text |
|---|---|---|
| 1 | A passage of NVIDIA's annual report with one sentence lit | "Some facts are relationships. This sentence names suppliers." |
| 2 | An LLM proposes a link to Micron and one to SK Hynix, each holding the sentence | "An LLM proposes links, once, while building. Each must carry its sentence." |
| 3 | A gate of four checks: word for word, names the company, holds no figure, not the filer itself | "Code keeps a link only if the sentence really stands in the filing and names the company." |
| 4 | The links settle: 129 links, 106 companies | "What passes is stored: 129 links between 106 companies, from 7 filings." |
| 5 | Question "Who are NVIDIA's suppliers?" Seven points light: Fabrinet, Hon Hai, Micron, Samsung, SK Hynix, TSMC, Wistron | "To answer, code follows the links. No model is needed." |
| 6 | One line is pressed; its quote and filing open | "Every name comes with the sentence that says so." |
| 7 | Question "Which companies name Costco as a competitor?" An arrow points from Walmart to Costco | "Direction matters. Walmart names Costco, in a filing of March 2024." |
| 8 | Beside it, the answer from the text lane: Walmart, Target, Kroger, Amazon | "The text lane turned the question round: it listed whom Costco names. The graph kept the direction." |

**Label:** "Four questions, chosen to fit the stored links. This shows that the lane works, not that a graph is better."
**Picture to remember:** "A line between two names, with a sentence hanging on it."
**Data gap:** the extraction log holds no refused link, so step 3 shows the checks without a refused example.

---

### 3.8 The as-of rule: two clocks

**Example.** Johnson & Johnson's revenue for the first half of 2023. First value $50,276 million, public 31 July 2023, filing `0000200406-23-000082`. Restated value $42,413 million, public 25 July 2024, filing `0000200406-24-000075`. Source: `fixtures/supersession_confirmed.json`.

**Scene.** Two horizontal lines. Upper: "what the number is about", with a bar from 2 Jan to 2 Jul 2023. Lower: "when the world could know it". A vertical red-pink line, the as-of date, can be dragged.

| Step | What changes | Text |
|---|---|---|
| 1 | The upper bar appears | "First clock: the period the number is about. Here, the first half of 2023." |
| 2 | On the lower line a card: $50,276M, 31 Jul 2023 | "Second clock: when it became public. Johnson & Johnson reported it on 31 July 2023." |
| 3 | A second card: $42,413M, 25 Jul 2024. A link joins the two | "A year later the company revised it, after separating a business. Nothing is erased; a new row is added." |
| 4 | The as-of line stands at 1 Jan 2024. The second card is behind it, in the shade | "Asked as of January 2024: $50,276 million. The revision did not exist yet." |
| 5 | The line moves to 1 Jan 2025. The first card steps back | "Asked as of January 2025: $42,413 million. Both answers are right for their date." |
| 6 | The line can be dragged. Before 31 July 2023: "nothing public yet" | "Drag the date. Before the first report, the honest answer is that nobody knows." |
| 7 | New lane: Caterpillar, first quarter 2024. Press release 25 Apr, full report 1 May, line at 28 Apr | "The same rule guards text. On 28 April the press release may be used, the report may not." |
| 8 | The filter is drawn inside the database query | "The date is part of every query, so no code can forget it." |

**Picture to remember:** "What it is about, when it was known. The red line decides what you may see."

**Notes**

- This Johnson & Johnson figure **cannot be asked** on the Ask page: fiscal 2023 is not in the loaded calendar, and the numbers lane declines totals over two quarters. The page shows stored rows, and must say so.
- No second agent has checked this case yet (`make records-tasks KIND=restatement`). Until then the export says so, and the page shows its sentence.
- Step 7 is recorded: question F01, as of 28 April 2024. Its passages come from the press release `0000018230-24-000016` and an earlier one.

---

### 3.9 Checking: a draft is not an answer

**Example A, documented.** A table that contains `416,161` and says "(in millions)" (`lld/answering.md` §4).
**Example B, recorded.** The agent's first trial on 23 December 2026, when the check refused a correct answer twice.

**Scene.** A draft sentence in the middle, the cited passage below, a lens that moves from claim to claim.

| Step | What changes | Text |
|---|---|---|
| 1 | Draft with label [p1] beside the passage | "What a model writes is a draft. Nobody sees it until code has read it." |
| 2 | Lens on [p1]: it exists | "Does the citation point to a passage it was given?" |
| 3 | Lens on `$416,161 million`: digits match, note "(in millions)" lights | "Do the digits stand there? Is the scale the same?" |
| 4 | Four versions side by side: `416,161` passes, `$416,161 million` passes, `$416,161 billion` fails, `$416.2 billion` fails | "A wrong scale fails. So does rounding, because rounding is arithmetic." |
| 5 | A failed draft goes back with its reasons; one lamp "second try" | "If it fails, the model gets the reasons and one more try." |
| 6 | Second failure: the draft is torn away. "I found some data, but could not write a reply that it supports." | "If it fails twice, there is no answer. A wrong draft is never shown." |
| 7 | Example B: the draft "grew by 114.2% … [r3]" was refused, although it was right | "The check can also be too strict. This correct answer was refused twice." |
| 8 | The new rule: r3 stands for r1 and r2. The same sentence passes | "The rule was corrected: a cited calculation stands for its inputs. The question was then answered." |
| 9 | "Net income was 416,161 million" passes, with a warning mark | "Known limit: the check sees that a number is in the source, not what it means." |

**Picture to remember:** "Draft, lens, one more try, or nothing."
**Rule for step 7.** The API leaves refused drafts out of a trace on purpose. This flow is the only place on the site that shows one, and it is labelled "refused draft, shown to explain the check".

---

### 3.10 One evaluation run (on Results)

**Example.** `small_chunks` against `today`, run `20261223T222647Z_small_chunks_golden_text`.

| Step | Text |
|---|---|
| 1 | "A row starts with a named configuration. It differs from its parent in one thing: chunks of 400 tokens." |
| 2 | "Is everything here that this row needs? If not, the row says 'not run'." |
| 3 | "26 questions go through the same code as a user's question." |
| 4 | "Each is compared with the parent: 11 won, 2 lost, 13 tied." (squares F01 to F28 turn over) |
| 5 | "Could that be luck? For 11 against 2 the chance is about 2 percent, below the limit of 5." |
| 6 | "With this many comparisons, one can still pass by luck. It needs a second set of questions." |

**Picture to remember:** "Change one thing, ask the same questions, count who won."

---

### 3.11 Storyboard data at a glance

| Flow | Real data on disk now | Must be exported or recorded |
|---|---|---|
| Ingestion | Filing, tagged figures, public time | Section lengths |
| Chunking | Text of chunks 268 and 269 | One vector; chunk positions |
| Router | Six of seven questions | iPhone question |
| Numbers | Complete | – |
| Text | Stages 1 to 4, three runs | Passage texts, distances, one written answer |
| Agent | Complete | Fresh run later, with today's rules |
| Graph | Complete | List of links for the picture |
| As-of | Complete | – |
| Checking | Complete | – |

---

## 4. Visual design direction

### The idea

**The map never moves.** The site has one drawing of the system. Every page shows it, large or small, with the same boxes in the same places. That is how the owner will remember it, and it gives a visitor a sense of place. All other design choices stay quiet so that this one can work.

The tone is a well-kept engineering record: plain surfaces, thin lines, exact numbers, visible sources. It should look like a tool made by someone who cares, not like a product launch.

### Typography

| Use | Font | Size (wide / phone) |
|---|---|---|
| Page title | Public Sans, 650 weight, tight line height 1.1 | 44 / 30 px |
| Section title | Public Sans 620 | 26 / 22 px |
| Body | Public Sans 400, line height 1.6, at most 68 characters | 17 / 16 px |
| Step text | Public Sans 450 | 20 / 18 px |
| Labels in pictures | Public Sans 550 | 14 px, never below 12 px as displayed |
| Filing IDs, tags, JSON | IBM Plex Mono 400 | 14 / 13 px |

Public Sans was made for US government websites, which suits a site about filings, and it reads well in small labels. All figures use tabular numerals, so columns line up. No all-capital labels with wide spacing, no numbered eyebrows above headings.

### Colour

Colour carries meaning. Surfaces are neutral, and only lanes and time have colour.

| Role | Light | Dark | Also marked by |
|---|---|---|---|
| Page | `#F3F5F7` | `#10171E` | |
| Surface | `#FFFFFF` | `#18222B` | |
| Line | `#CBD3DA` | `#33414D` | |
| Text | `#16222E` | `#E6ECF1` | |
| Quiet text | `#51606E` | `#9DABB8` | |
| Numbers lane | `#1D5FB8` | `#7DB2F5` | Square corner, letter N |
| Text lane | `#A85400` | `#F0A65A` | Lined edge, letter T |
| Agent lane | `#8A3A86` | `#DE93D8` | Double edge, letter A |
| Graph lane | `#0A7264` | `#5CC9B6` | Round corner, letter G |
| Time, as-of date | `#C0243C` | `#FF7F8E` | Always a vertical line or a stamp |

Measured contrast of every text and lane colour on both page and surface is at least 4.8 to 1 in light and 6.6 to 1 in dark. The pale line colour is decoration only; where an outline is the only sign of a control, use the quiet text colour. Lane fills are the lane colour at 10 percent over the surface. Outcomes (answered, no support, refused, asked back) use words and icons, not extra colours.

### Space and layout

- 4 px base; steps 4, 8, 12, 16, 24, 32, 48, 72, 104.
- Content width 1,160 px; reading column 680 px; pictures may use the full width.
- Corners 4 px on boxes, 6 px on panels. No shadows except on open menus. No card inside a card.
- Sections are separated by space and a thin line, not by boxes.

### Boxes and lines

- **Box:** surface fill, 1.5 px outline, name in bold, one short line below it.
- **Active box:** lane outline 2.5 px and lane fill. **Resting box:** normal. **Not in use for this question:** 45 percent opacity with a dashed outline.
- **Off by default:** a small word "off", never only a paler colour.
- **Line:** 1.5 px, right angles with 6 px corners, filled arrowhead. Lines never cross a label. Active lines are drawn from start to end.
- **Token** (what travels): a small rounded chip with a word or number in it, never an anonymous dot.
- **Stamp:** as-of dates and public dates look like a date stamp in the time colour, everywhere.

### Position of the map

Wide screen, drawing area 1,200 by 760:

| Box | x | y | width | height |
|---|---|---|---|---|
| Ways in (Python, API, MCP, evaluation) | 330 | 20 | 540 | 64 |
| Configuration | 40 | 130 | 230 | 84 |
| Router | 485 | 130 | 230 | 84 |
| Trace | 930 | 130 | 230 | 84 |
| Numbers lane | 40 | 275 | 250 | 110 |
| Agent lane | 320 | 275 | 235 | 110 |
| Graph lane | 585 | 275 | 160 | 110 |
| Text lane, with six small stages | 775 | 275 | 385 | 110 |
| Model gateway | 320 | 445 | 700 | 70 |
| PostgreSQL with pgvector | 40 | 565 | 1,120 | 70 |
| Loading: SEC, raw files, facts, chunks | 40 | 680 | 1,120 | 60 |

The numbers lane reaches the database on the left and the text lane on the right, past the gateway, as in HLD §7. The graph lane also reads the database; route its line behind the gateway and let it appear only when active.

**Phone, drawing area 360 wide:** the same order from top to bottom. The four lanes become four full-width rows in the same order. Same colours, letters and names.

### Motion

| Thing | Duration | Curve |
|---|---|---|
| Box lights or rests | 200 ms | ease-out |
| Line is drawn | 450 ms | `cubic-bezier(.4, 0, .2, 1)` |
| Token travels | 700 ms | `cubic-bezier(.4, 0, .2, 1)` |
| Chips reorder | 600 ms, 25 ms apart | the same |
| Panel text changes | 150 ms fade | linear |

- **Never moves:** boxes, their labels, the controls, page text while someone reads. No scroll effects, no background motion, no bouncing, no counting-up numbers.
- **Plays by itself:** only the home replay, once, when it is in view, with a visible pause button. All other flows wait for the reader.
- **Reduced motion:** steps change at once with no travel. Nothing plays by itself. Lines appear complete. Everything can still be stepped through.
- Animate only `transform`, `opacity` and the dash offset of a line.

### Accessibility

- Target: WCAG 2.2 level AA.
- Each picture has a text version: an ordered list of its steps, in the HTML from the start and reachable by a link. Without JavaScript this list and a still picture are what the visitor sees.
- Step text is announced politely to screen readers when the reader steps by hand, not while playing.
- All boxes that open something are real buttons. Focus is always visible. Touch targets are at least 44 px.
- The as-of line has buttons and arrow keys as an alternative to dragging.
- Colour is never the only sign: letters, edges and words repeat it.

### Phone layout

- One column. The picture is on top and stays in view; the step text is under it; controls sit at the bottom edge within reach of the thumb.
- Wide scenes have a second drawing for phones, not a shrunken one. The text flow shows one list at a time and uses a "from 19th to 5th" mark on the chips.
- The switchboard becomes one block per configuration: name, "changes: keyword search to any words", score, state.
- Swiping sideways never replaces a button.

### Light and dark

Both follow the visitor's system setting, with a switch in the header. Light is the reference design, because recruiters often share screens and the owner will print the memory wall.

### One screen in detail: `/flows/text`, step 8, wide screen, light

The page is pale grey-blue. At the top left, "Filings Q&A" in dark ink; on the right, seven plain links, with "Flows" underlined. Below stands the title "How the right passages are found", and one line of quiet text: "One real question, recorded on 23 December 2026. Playback is slowed down."

To the right of the title is the small system map, 220 px wide. Every box is grey except the text lane, which is amber.

Under it the picture fills two thirds of the width on white. A row of six stage names runs along its top; "Search" is amber and underlined. Below are three columns. The left, "By meaning", lists chips 269, 151, 268, 261. The middle, "By words", lists 151, 226 and others. Each chip shows its number in mono and "2024 annual report, risks" in small text. Chip 151 is solid amber in both lists; the others are white with thin outlines. Two amber lines leave the two 151 chips and meet in the right column, "Fused", where 151 has just arrived at the top with "1/62 + 1/61 = 0.0325" beside it.

The right third is empty space with three things: the step text in 20 px, "Chunk 151 wins, because two different methods agree. This is reciprocal rank fusion."; the underlined term with its meaning; and a quiet line "Step 8 of 13".

Along the bottom run a back arrow, a round play button, a forward arrow, thirteen small dots with the eighth filled, and "Hide labels" on the far right. There is no gradient, no illustration and no shadow. The only strong colour is the path of one chunk.

---

## 5. Data contract

### 5.1 Principle

All facts come from exported JSON files that are committed to git. This matters because the material they come from is **not** in git: `traces/`, `evaluation_results/runs/` and `blobs/` are ignored, and the database is on the laptop. A build on GitHub sees only what was exported.

- Exporting is code in `backend/` (ADR-0022: calculations and database access stay there). It uses the read-only login.
- The site shows values. It does not calculate scores, sums or ranks. Fusion scores, token sums and distances are all exported.

### 5.2 The export commands

New module `backend/src/us_rag/site_export/`, with tests, and four targets in the `Makefile`:

| Command | Does | Needs |
|---|---|---|
| `make site-data` | Writes everything except new recordings | Database, files on disk |
| `make site-record IDS=…` | Asks listed questions through the real API code and saves answers with traces | Database, embedder; LLM only for questions marked so |
| `make site-results` | Only `configurations.json` and `results.json` | `results.jsonl`, `configurations.yaml` |
| `make site-check` | Checks every number, link and hash without writing | Exported files, repository |

`make site-results` is the export command of the EV1 plan. As EV1 delivers results, it also writes the per-question records and the traces that the charts open, because those files are not in git.

`site-record` prints how many LLM calls it will make and stops unless `CONFIRM=1` is given, because the free quota is about 20 calls a day. It holds one model at a time, as the laptop requires.

### 5.3 Files

Folder `frontend/src/data/` is read at build time. Folder `frontend/public/recordings/` is loaded when needed. Each file starts with:

`{"schema": 1, "exported_at": "…", "code_version": "…", "sources": [{"path": "…", "sha256": "…"}]}`

**`corpus.json`**: from the database, `universe.json`, `fiscal_calendars`

| Field | Content |
|---|---|
| `counts` | `filings_registered`, `filings_used`, `facts`, `supersession_links`, `companies`, `graph_links`, `graph_companies` |
| `chunk_sets[]` | `name`, `chunks`, `parents`, `target_tokens`, `overlap_tokens`, `average_tokens`, `status`, `has_word_weights` |
| `companies[]` | `ticker`, `name`, `fiscal_years[]` with `label`, `start`, `end` |

**`configurations.json`**: from `configurations.yaml`, read with `load_configurations()`

| Field | Content |
|---|---|
| `[].name`, `based_on`, `plain_name`, `purpose` | `plain_name` and `purpose` are written by hand |
| `[].stages` | Resolved version of every stage |
| `[].changed` | `{stage, from, to}`: the one change |
| `[].needs` | What is missing, for rows without a result |

**`results.json`**: from `evaluation_results/results.jsonl`, using the report's own `read_rows` and `newest_rows`, so site and report choose the same rows

| Field | Content |
|---|---|
| `answer_keys` | `"draft"` or `"confirmed"`; decides the banner. `confirmed` means: passed all three checks |
| `key_state`, `judge`, `judge_state`; for each question set `key_checks` | Who checked the keys and how far; who graded, and whether that judge is tested. Exported as soon as `results.schema.json` names them ([Site export](../../docs/lld/site_export.md#3-how-it-works)) |
| `rows[]` | `configuration`, `question_set`, `mode`, `run_id`, `code_version`, `finished_at`, `questions`, `errors` |
| `rows[].scores` | name → `{value, n, display}` |
| `rows[].comparisons` | score → `{better: ["F13"], worse: ["F08"], same: 21, verdict}` |
| `rows[].latency_ms`, `tokens`, `by_group`, `notes` | As stored |
| `coverage[]` | One entry for each of the configurations: `measured` true or false, `sets[]` |

**A new row appears by running `make site-results`.** No page changes. If `answer_keys` becomes `confirmed`, the banner changes by itself.

**`stories/<flow>.json`**: from named runs and rows

| Field | Content |
|---|---|
| `id`, `question`, `as_of`, `run_id`, `trace_id`, `recorded_at`, `code_version` | Origin |
| `items` | What the scene shows: chunks, figures, links or dates, each with an ID and a source |
| `values` | Named values that step texts may use |
| `label` | Warning text, for example "older rules" |

For the text flow, `items.chunks[]` holds `chunk_id`, `accession`, `section`, `form`, `public_at`, `text`, `tokens`, `dense_rank`, `cosine_distance`, `keyword_rank`, `fused_rank`, `fused_score`, `rerank_rank`, `rerank_score`, `passage_id`.

**`scenes/<flow>.ts`**: written by hand, typed

```ts
type Step = {
  id: string; title: string; text: string;      // text may contain {values.x}
  active: NodeId[]; lines: LineId[];
  tokens: { id: string; at: NodeId | [number, number]; label: string }[];
  panel?: { kind: "table" | "passage" | "json" | "formula"; ref: string };
  source: string;                                // for example "HLD 8.4.2"
};
type Scene = { wide: Layout; phone: Layout; nodes: Node[]; lines: Line[]; steps: Step[]; remember: string };
```

**`recordings/index.json`** and **`recordings/<id>.json`**

| Field | Content |
|---|---|
| `id`, `group`, `teaches` | For the picker |
| `request` | `question`, `as_of`, `configuration` |
| `response` | **Exactly the body of `POST /query` with `include_trace: true`**: `status`, `route`, `text`, `citations`, `reason`, `trace_id`, `trace` |
| `filings` | accession → `ticker`, `company`, `form`, `public_at`, `url` |
| `passages` | chunk ID → `text`, `accession`, `section` |
| `recorded_at`, `code_version`, `llm` | Origin |

Because `response` has the shape of the live reply, the Ask page has one display for both modes. Live replies have no `filings` or `passages`; the page then shows citations as text and says that passage texts are not included.

**`glossary.json`** from HLD §24; **`decisions.json`** from HLD §23 and the ADR index, with hand-written "what would change it" from HLD §11; **`future.json`** with the six fields of the pitch card and a `source` for each; **`diagrams.json`** with labels and SVG of the 22 HLD drawings; **`status.json`** with test and gate counts from `status.md`, each with its line.

### 5.4 What the real response looks like

Facts from `backend/src/us_rag/serve/api.py` and `trace.py`:

- The reply has **no field for exact values**. They are in `trace.numbers`, so they arrive only with `include_trace: true`.
- `trace` holds: `question`, `as_of`, `configuration`, `models`, `trace_id`, `started_at`, `trace_version`, `code_version`, `chunk_set`, `routing`, `stages[]`, `numbers[]`, `llm_calls[]`, `checks[]`, `agent_steps[]`, `fallbacks[]`, `outcome`, `total_ms`.
- Each stage: `stage`, `version`, `attempt`, `ms`, `input`, `output`, `error`.
- Chunks appear as IDs only, without text. That is why recordings need `passages`.
- The API leaves unchecked model text out of a trace and puts a fixed note in its place. `agent_steps[].arguments` can therefore be a text instead of an object. The page must handle both.

### 5.5 The recorded questions

| ID | Question (as of 1 March 2026 unless noted) | Shows | Exists | LLM calls |
|---|---|---|---|---|
| `aapl-net-sales-fy2025` | What was Apple's total net sales for fiscal year 2025? | Exact figure | Yes | 0 |
| `cat-q4-2024` | What did Caterpillar report as its fourth-quarter 2024 revenue? | Subtraction, four sources | Yes | 0 |
| `jpm-revenue` | What was JPMorgan Chase's total net revenue for fiscal year 2025? | A warning with the figure | Yes | 0 |
| `aapl-msft` | Compare Apple's and Microsoft's total revenue for fiscal year 2025. | Two companies | Yes | 0 |
| `aapl-cash-q3` | What was Apple's operating cash flow in the third quarter of fiscal 2025? | Calculated from totals | Record | 0 |
| `aapl-before` | What was Apple's revenue for fiscal year 2025? as of 1 Oct 2025 | Nothing public yet | Record | 0 |
| `aapl-risks` | F23, supply chain risks | Passages | Yes | 0 |
| `aapl-risks-anyword` | F23 with `keyword_any_words`, passages only | Two lists | Search part exists | 0 |
| `aapl-risks-written` | F23 with an LLM | Written and checked | Record | 1 or 2 |
| `msft-ai-risks` | What risks did Microsoft disclose related to artificial intelligence? | Passages | Yes | 0 |
| `cat-april` | F01, as of 28 April 2024 | Press release only | Yes | 0 |
| `aapl-iphone` | What was Apple's iPhone revenue in fiscal 2025? | No total for a part | Record | 0 |
| `nvda-growth` | How fast did NVIDIA's revenue grow in fiscal 2025? | Agent | Yes, older rules | 3 to 6 to repeat |
| `nvda-growth-noagent` | The same, agent off | Falls back, says so | Record | 0 |
| `nvda-suppliers`, `cost-named` | Graph questions R01 and R04 | Links with quotes | Yes | 0 |
| `cost-named-text` | R04 answered from passages | Direction lost | Yes | 0 |
| `aapl-q3` | What was Apple's Q3 2024 revenue? | Asks back | Yes | 0 |
| `jpm-margin` | Compare JPMorgan's gross margin to Apple's for fiscal 2025. | A bank has none | Yes | 0 |
| `aapl-cusip`, `tsla`, `nvda-price` | Three questions outside the scope | Refusal | Yes | 0 |

"Yes" means that a trace exists on disk from 23 or 24 December. **Record all of them once more in one session with one code version,** where the LLM column is 0, so the page is consistent. Keep an old recording only for LLM questions, and label it. The refused draft in flow 3.9 comes from the trace file and goes into `stories/checking.json`, not into a recording.

### 5.6 Live mode

- **Off in the public build.** It is switched on by a build setting, `PUBLIC_LIVE=1`; without it the live code is not in the bundle.
- **How it connects.** The owner runs the site on the laptop with `npm run live`. The development server passes `/api/*` on to the address in `RAG_API_URL` (default `http://127.0.0.1:8000`). The browser sees one address only.
- **Why this way.** The API sends no CORS headers (the permission a browser needs to call another address). It also has no login, and a page served over HTTPS may not call a plain HTTP address. A local pass-through avoids all three problems, and no backend change is needed.
- **Calls.** `GET /api/health` with a limit of 3 seconds at page load, then `POST /api/query` with `question`, `as_of` (required), optional `configuration`, and `include_trace: true`. Limit 180 seconds, with a cancel button.

| Situation | What the visitor sees |
|---|---|
| Public site | Recorded mode. No mention of an error |
| Live, health fails | "The system is not running here. Showing recorded answers." Picker works |
| 200 with any of the four outcomes | The answer. A refusal is displayed as a result, not as an error |
| 400, 413, 422 | The `detail` text beside the question field |
| 503 `model_unavailable`, `database_unavailable`, `not_ready` | What is missing, in the API's own words, and the nearest recording |
| Time limit reached | "No answer after 180 seconds", retry, nearest recording |
| First text question | "The model that reads text is loading. This can take a minute." |

### 5.7 Nothing secret reaches the browser

1. Recordings pass through the API's own cleaning (`without_model_text`, `clean_all`).
2. Export writes a fixed list of fields. Unknown fields stop it.
3. A scan of all exported files fails on keys, e-mail addresses, `/Users/`, database addresses, private network addresses and the word `password`.
4. `RAG_API_URL` is read by the development server only. Settings that start with `PUBLIC_` are the only ones a browser can see, and only `PUBLIC_LIVE` exists.
5. The public pages may connect only to their own address (Content Security Policy).
6. No analytics, no cookies, no outside fonts.

---

## 6. Hosting

| Option | Cost | For | Against |
|---|---|---|---|
| **GitHub Pages** | Free for public repositories | Sits beside the code; the existing GitHub checks can deploy it | Address contains the repository name; headers cannot be set |
| Cloudflare Pages | Free tier | Works with a private repository; headers can be set | One more account |
| Netlify or Vercel | Free tier | Easy previews | One more account; limits on use |

**Recommendation: GitHub Pages,** if the repository `finance_RAG` is or will be public. With a private one: Cloudflare Pages. Check the current terms before choosing; they were not looked up for this plan.

- The site is built on GitHub from committed files. No database, model or key is needed there.
- Set Astro's `base` to `/finance_RAG/`. The link check must run against this base.
- **Nothing of R1 has been pushed yet.** Publishing needs the owner's push and pull request first.

**When the cloud stack is up.** It exists only while the owner works, accepts only the owner's address, and speaks plain HTTP. So:

1. The public site does not change and does not depend on it.
2. The owner runs `RAG_API_URL=http://<load balancer> npm run live` and demonstrates live on the shared screen.
3. After a measuring night, `make site-results` and new cloud figures go into the site as recorded results with their date.
4. A public live box would need HTTPS, a login or a rate limit, a spending limit and a permanent backend. That is a separate decision, and the answer today is no.

---

## 7. Build plan

**How the effort was estimated.** These are rough estimates. Time for an AI coding agent working on this laptop: writing the code, building, running checks and fixing. It leaves out the owner's review and waiting for the LLM quota. The laptop should run only one browser test at a time.

| Phase | What is built | Agent time | After | Parallel with |
|---|---|---|---|---|
| 0 | Decisions and place in the order | Owner | – | – |
| 1 | Export commands and data files | 45 to 75 min | 0 | 2 |
| 2 | Site skeleton, design tokens, map, player | 45 to 60 min | 0 | 1 |
| 3 | First slice: home, map, numbers flow, one recording | 30 to 45 min | 1, 2 | – |
| 4 | The other eight flows | 75 to 120 min | 3 | 5, 6 |
| 5 | Results, decisions, glossary | 30 to 45 min | 3 | 4, 6 |
| 6 | Ask page, live mode | 30 to 45 min | 3 | 4, 5 |
| 7 | Future and practice | 45 to 60 min | 4 | – |
| 8 | Full checks, phone pass, publish | 45 to 75 min | all | – |

Total: about 6 to 9 hours of agent time, less if phases 4 to 6 run side by side.

### Phase 0: agree

- **Done on 24 December 2026:** the step has its name (UI1), a place in the [order of steps](../../docs/status.md#the-steps) and a decision record, [ADR-0029](../../docs/adr/ADR-0029-showcase-site.md), which says that the site replaces the older Streamlit proposal. This file is the plan.
- **Settled:** section 8, and the branch, `ui1/showcase-site`.
- **Done when:** both open points are closed.

### Phase 1: data

- `site_export` module, tests, make targets, first full export.
- **Done when:** all files pass their schema; `results.json` agrees with `report.md` in every shown score; 17 configurations are present, 6 marked unmeasured; the secret scan passes; a second export without changes gives the same content.

### Phase 2: skeleton

- Check free disk first (3.5 GB on 24 December). Reuse the lock file. Add only Preact and two fonts.
- Layout, both themes, map (wide and phone), player with all controls, glossary term, reduced motion.
- **Done when:** a test scene can be stepped, played, replayed, linked and used by keyboard; with JavaScript off, the step list and a still are visible; axe finds no serious problem.

### Phase 3: first slice

- Home, map with panels and "break something", numbers flow, one recorded question.
- **Done when:** it works on a laptop and a phone, and a second agent has compared look, tone and pace with this plan. Phase 4 does not wait for the owner, who can ask for a change at any time.

### Phase 4: flows

- Order: text; as-of; checking; agent; router; ingestion; chunking; graph. Up to three agents: (text, checking), (as-of, agent, graph), (router, ingestion, chunking). Each flow is its own scene and story file, so they do not collide.
- **Done when:** each step matches its storyboard; every value comes from the story file; texts are at most 160 characters; phone drawing exists; each flow has its remember line and check questions.

### Phase 5: results, decisions, glossary

- This phase builds the Results page of the first day (section 2.4). The charts of EV1 follow as their results arrive. The time in the table is for the page of the first day. The EV1 plan gives a rough estimate of about one day for the export and all its charts.
- **Done when:** adding a made-up row to a test copy of `results.jsonl` fills the hatched row without a code change; removing it brings the hatching back; the provisional label is visible in every screenshot of a score.

### Phase 6: ask

- **Done when:** all recordings open; an unknown question offers three recorded ones; each row of the live table in 5.6 is tested against a small fake API; the public bundle contains no live code.

### Phase 7: future and practice

- **Done when:** each future card has six filled fields and a source; "not built" is visible on the page; redraw mode works on every flow by touch and by keyboard; a second agent has checked the pitch words against the HLD.

### Phase 8: publish

- **Done when:** all checks below pass, the site opens from its public address on a real phone, and the owner has tried the two-minute path on someone who does not know the project.

### Automated checks (`npm run verify`, and a GitHub job for `frontend/`)

| Check | How |
|---|---|
| **Numbers match** | Figures in page text are written as `<Fact id="…">`, which reads the exported data. A script lists every other digit in the built HTML and fails unless it is on a short, reviewed list (years, step numbers). `make site-check` compares exported values with their sources |
| Sources still say this | Each HLD section used has a stored hash. If it changes, the check names the pages to review |
| HLD boxes exist | Labels in scenes against `diagrams.json` |
| Data shapes | Zod at build time |
| Links | All internal links, anchors and `?step=` links in `dist/`, with the base path. Outside links are checked for form only, never by calling the SEC |
| Reduced motion | Playwright with the setting on: no running animation after a step, nothing plays by itself |
| Phone width | Screenshots at 360, 390, 768 and 1,440 px, light and dark; fails if the page scrolls sideways or a label is displayed below 12 px |
| Accessibility | axe on every page; a keyboard-only run through one flow |
| No backend | All outside requests blocked: every page still complete, no error in the console |
| No JavaScript | Each flow shows its step list |
| Secrets | Scan of `src/data`, `public` and `dist`, plus the existing `secrets` job |
| Weight | At most 70 KB of compressed script per page, 300 KB for the first view, 5 MB for the whole site |

---

## 8. Decisions

**Settled on 25 December 2026.** Since that day no step waits for the owner's approval ([ADR-0032](../../docs/adr/ADR-0032-three-checks-no-manual-verification.md)). An open question follows its
recommendation. The owner sees the site as it grows and can change any of these at any time.

| # | Question | Decision | How it was settled |
|---|---|---|---|
| 1 | Is this the replacement for the Streamlit demo page, and where in the order does it stand? | Yes. It is built beside the cloud step | Recommendation |
| 2 | Where is it hosted? | GitHub Pages. The repository is public | The owner, 24 December 2026 |
| 3 | When is the branch pushed? | Before phase 8. Nothing can be published until then. **Only the owner can push** | Stays with the owner |
| 4 | Do name, GitHub link, LinkedIn and e-mail appear? | Name, GitHub and LinkedIn, on About and in the footer. No e-mail address or phone number in the page | Recommendation |
| 5 | Is the live question box ever public? | No. Live mode only on the owner's screen | Recommendation |
| 6 | Light or dark by default? | Follow the visitor's system; light is the reference | Recommendation |
| 7 | May provisional scores be shown in public? | Yes. Only with the label and the number of questions beside each score, and none on the first screen except "11 of 17 measured" | The owner, 24 December 2026 |
| 8 | May about 5 to 10 Gemini calls be used for recordings? | Yes: one written answer first, then the agent with today's rules | Recommendation |
| 9 | Site name | "Filings Q&A" | Recommendation |
| 10 | Is the refused draft shown in the checking flow? | Yes. It is the best story in the project: the check was too strict, and it was corrected | Recommendation |
| 11 | Who checks the Johnson & Johnson case, a main example? | Code and a second agent, not the owner ([steps](../../docs/runbook.md#check-figures-that-a-gate-waits-for)). Until then the page says that no second agent has checked it | ADR-0032 |
| 12 | Are practice and pitch rehearsal public? | Practice yes; pitch rehearsal only in the local build | Recommendation |

**What the site says about the answer keys.** "Written and checked by AI agents, spot-checked by a person", once a set has passed the
three checks. It never says "confirmed by a person", because no person reads every key.

> **Good practice.** *Say who checked, and how much.* A bare "verified" lets the reader assume more than was done, and the claim falls
> apart at the first question. The exact sentence is shorter to defend.
>
> In an interview: "My page says that a person read 25 random keys, not that a person confirmed the set."

---

## 9. Risks, and what is left out

### Risks

| Risk | What the plan does |
|---|---|
| The site says something the system no longer does | Hashes of HLD sections, exported values, code version on each recording |
| Recordings of different ages contradict each other | One recording session; older ones only for LLM questions, labelled |
| A visitor takes provisional scores as results | Label beside every score, notes beside the plot, no headline score |
| Animations take over the project | One player for all flows; no new effects per flow |
| Too much for a recruiter | Home works alone. Everything else is one click deeper |
| Disk runs full | Reuse installed tools; check free space before each phase; no second browser download |
| Memory: 8 GB | Export, model and browser tests run one after the other |
| Quota ends in the middle of recording | LLM questions are recorded one at a time and saved at once |
| Long quotations from filings | Show only passages used in an answer, each with its source and a link to the SEC |
| It looks like advice | "Sourced information, not investment advice" with every answer, as in the system itself |
| The cloud plan is older than the system | Shown as a draft, without its costs |

### Left out on purpose

- A public live question box, accounts, and any storage outside the visitor's browser.
- Scores or claims about answer quality, until EV1 has tested the judge (its step 3.1): no judge has been tested and no answer graded yet.
- Cloud speed and cost, until measured.
- A browser for all filings, facts or chunks.
- An editor for diagrams, or automatic layout.
- 3D, sound, video and scroll-driven storytelling. A recorded two-minute video can be made from the finished site.
- Translation, a blog, a comment function.
- Learning notes rendered as pages. The site links to them; two copies would drift apart.

### Differences found between documents and code

Corrected on 24 December 2026, after a check against the code:

1. HLD §8.1 said that `POST /query` returns exact values. The reply has no such field; they are only in the trace.
2. The overlap of the chunk set `standard` was described as "about 100" tokens. The code repeats whole paragraphs until at least 100 estimated tokens are reached, so it is often more.
3. The learning documents that described the older plan in places were removed (ADR-0030).

Still open, whether or not the site is built:

4. The cloud plan expects a container that holds the embedder. The present container holds no model.
