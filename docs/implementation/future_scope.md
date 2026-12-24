# Future scope: ideas that are not planned

Nothing here is decided. Each entry says what it is, why it is not built, and what would bring it back.
To bring one back, write an ADR (a short record of one decision) and add it to the
[roadmap](roadmap.md). "§" numbers point to the original design, `archive/design_us.md`.

What exists today is in [`docs/production/02_hld.md`](../production/02_hld.md).

## A. Gaps in what is built

| Item | What it is | Why not now | Bring it back when |
|---|---|---|---|
| **Segment figures** | Exact numbers for parts of a company, from the tags inside each filing (§3.2) | Needs a new, error-prone loading step and checks by hand (ADR-0013) | Segment questions need exact numbers, not passages |
| **Share prices** | Answers from daily prices, corrected for splits (§3.5). The tables and the loader exist | No Tiingo key (Tiingo is a free price service) | The key is there |
| **Press-release figures for all ten companies** | Today 63 figures from three companies wait for the owner's check | Gemini's free quota ran out | Questions about first-announced figures matter |
| **"Reported then" beside "reported now"** | One answer that shows the first and the restated value (§4.2) | The database holds both, but no answer shows them together | A test question asks for it |
| **Notes to the financial statements** | Accounting policies, lawsuits, debt terms | About 2,500 more chunks, fragile extraction, and no test question needs them (ADR-0023) | Such questions are added |
| **Tables read as tables** | Today a table in a filing is stored as plain text | Tagged numbers cover the main figures | Questions need details that are not tagged |
| **Management's prepared remarks** | Comments published on companies' own sites | Few and uneven sources | Answers lack management's view |

## B. Larger additions

| Item | What it is | Why not now | Bring it back when |
|---|---|---|---|
| **Logins and permissions** | Access control for the API | It runs on one laptop for one person | Before anyone else can reach it |
| **Answer cache** | Give a stored answer again. The key must hold the question, the as-of date, the configuration and the version of the data | Nothing is slow or repeated enough | Repeated questions, or measured slowness |
| **Queues and schedules for new filings** | Load new filings automatically | The collection is fixed to two fiscal years | The data has to stay current |
| **Live monitoring** | Dashboards, alerts, users' ratings; or alerts about new filings | Dropped in favour of evaluation (ADR-0025) | The service runs all the time |
| **Trace export** | Send traces to a tool such as Langfuse or OpenTelemetry | One person reads them, and a file is enough | Several people need them |
| **Streaming answers** | Show the text while it is written | It conflicts with checking an answer before it is shown | Waiting becomes a problem |
| **Conversation memory** | "And for Costco?" works as a second question | Adds state to every part | A user interface needs it |
| **News** | Selected news sources, with the time each item became public | Licences, and little to learn from it | A question type needs news |
| **Training our own embedder** | Adapt the model that turns text into vectors, and switch indexes safely | A specialised task of its own | Search stops improving by other means |
| **A larger graph** | More relationships, more companies, merged names, perhaps a graph database | The small example comes first | It proves useful on more questions |
| **Vector index for a large collection** | Split by company, smaller vectors, tuned filters | About 7,000 chunks do not need it | Hundreds of companies |
| **Operations for real users** | Detecting missing filings, comparing facts with the source, a practised backup and restore | A learning project on one laptop | Anyone depends on it |

## C. Data that is out of scope by choice

| Item | Why | Look again when |
|---|---|---|
| Transcripts of earnings calls | No official source; sellers restrict their use | At least five test questions need them |
| Prices in real time or within the day | Licensed and expensive | – |
| CUSIP and ISIN numbers | Licensed identifiers | – |
| Figures by country or region | Not loaded | Segment questions need them |
| Proxy statements (form DEF 14A) | Not in the first version | Questions about pay or governance appear |
| More than the ten companies | A fixed list, chosen to be difficult | A deliberate decision to grow |
