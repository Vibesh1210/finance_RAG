# Design notes of the showcase site

For anyone, person or agent, who adds to the site. The plan is [showcase_site_plan.md](showcase_site_plan.md);
this file holds only the choices the plan left open, and how to add things.

## Where things are

| Path | Holds |
|---|---|
| `site.config.ts` | Data folder, base path, site name, navigation |
| `src/styles/tokens.css` | Every colour, size and duration. Use the names, never a raw value |
| `src/styles/scene.css` | The look of boxes, lines and tokens in every picture |
| `src/lib/scene.ts` | Types of a scene, and `checkScene()`, which stops the build on a mistake |
| `src/lib/schemas.ts` | One Zod schema per data file |
| `src/lib/data.ts` | Reads the data at build time, also `src/data/details/`, which says more about entries of the older files under the same ids. Never import it from a `.tsx` island |
| `src/scenes/` | One file per picture. `system-map.ts` is the map; do not move its boxes |
| `src/lib/key-state.ts` | Which answer keys are confirmed, and the words for it. Every "provisional" on the site asks here |
| `src/lib/recording.ts` | Reads a recorded or live reply: answer, citations, passages, trace |
| `src/lib/ask.ts`, `src/lib/ask-data.ts` | The recorded questions: filter and nearest ones (browser), and the list itself (build time) |
| `src/scenes/ask.ts` | "Play this on the map": the steps of any reply, written from its trace |
| `src/components/ask/` | The picker, the replay, and in `live/` what only live mode needs |
| `scripts/numbers-match.ts` | The check of all digits, with the short reviewed list of names such as bge-m3 |
| `src/components/flows/` | What only some flows need: drawings inside a box, tiles, the as-of line, the switch "LLM off" |
| `src/components/results/` | The charts and tables of the Results page |
| `src/lib/node-art.ts` | The kinds of drawings a box can hold |
| `src/lib/decisions.ts` | The ways not taken on the Decisions page, in a few words each |
| `src/components/Note.tsx`, `src/components/PictureNotes.tsx`, `src/scripts/notes.ts`, `src/styles/notes.css` | The cell note: on a box of the page, on a box of a picture, its behaviour, its look |
| `src/components/home/` | The living picture, the squares of the evidence, the doors |
| `src/components/` | `RecordingView` shows a reply, `SceneView` draws, `FlowPlayer` steps, `MapExplorer` opens panels, `PanelView` shows data, `YouAreHere` is the small map, `Fact` and `Term` stand in text |
| `src/layouts/` | `Base` is every page, `Flow` is the page of one flow |

## Choices made

- **Scene types.** Plan 5.3 is kept and extended. A step can carry `notes` (text inside a box), `term` (a glossary
  entry) and `act` (parts of a picture that share one place and take turns). A token has a `tone` and may travel
  `via` a line. A layout has named `spots`, so a token has a place in both drawings.
- **Opening picture.** A scene may have an `opening`: where tokens stand before step 1. It shows for a moment on
  play and replay. It is not a step.
- **Lanes at rest** keep a thin outline in their colour. A lit box adds a thicker outline and the 10 percent fill.
- **`--line-strong`** is a colour between "line" and "quiet text", with 3 to 1 contrast, for resting lines and boxes.
- **Two drawings.** A flow changes to its phone drawing below 700 px of frame width, the map below 960 px. The frame
  decides, not the window.
- **On the map, pointing and pressing differ.** Pointing at a box shows its note, and a press opens its panel. The button has
  `data-note="hover"`, so `scripts/notes.ts` leaves the press to the map. Without JavaScript the press opens the note.
- **The map panel** opens on the side away from the pressed box. On a small screen it is a sheet at the lower edge.
- **Keys** work only while the focus is inside the player, so they never take a key from the page.
- **Theme.** Two states. Choosing the one the system has forgets the choice, and the page follows the system again.
- **Navigation** lists only pages that exist. There are no "soon" labels.
- **Terms** are cell notes in running text. A dotted underline is their mark, because a triangle would push the words apart.
- **No speed control**, because the plan does not ask for one.
- **What travels is a copy.** The original stays in its table, so the way back to the source stays visible. Rows stand in
  a table from the start; a lookup only changes how they look: the row that fits becomes `solid`, the others `faint`.
  A number arrives where it is used, and nothing else moves in that step.
- **Lines may cross lines, never labels.** The line on top has `over: true` and is drawn with a small gap, like a
  bridge. List it after the lines it crosses. If a part of it runs inside a box, it is also drawn above the boxes; all
  other lines lie below them. Resting lines always lie below lit ones. `npm run verify` fails if a line crosses a label,
  also the label of a chip: put a chip beside its line, not on it.
- **On a phone** the step text and the controls are one bar at the lower edge, and the data panel stands between picture
  and bar. If the bar hides the lit boxes, the player scrolls the page just far enough (`useFollow`). It does so only
  after the reader has pressed something, and stops when the reader scrolls. So: light only the boxes of the present
  step, and list the box where the step ends last in `active`. A box taller than the free space is shown from its top. A
  slider under the picture (`extra`) counts as lit. A bar that a page keeps at the upper edge, such as the banner of
  Results, carries `data-top-bar`; the player then keeps the lit boxes below it. A change inside a step, such as a dragged date, never moves the page.
- **Tall pictures on a phone.** Ingestion and chunking are taller than the free space, so the page follows their lit
  boxes. The router fits whole: about 650 units are free above the bar at 390 by 844. Its lit way leads through the
  tests, box by box. The chip travels along a line of its own that is never drawn, because it would cross the labels.
- **The living picture on the home page** is a component of its own (`home/LivingPicture.tsx`, drawn from `src/scenes/home.ts`).
  It plays three recordings once, starts when it is seen, and rests on the first answer. It is the only picture that starts by
  itself, and never with reduced motion. What it shows comes from the recordings; a test compares both.
- **The list of flows shows shapes without words.** So small, a label could not be read. The name and one short line (`short`)
  stand below, and the lead of the page stands in the note. Choose a step for the still that is known by its shape alone.
- **A drawing that never changes gets `still`** (`SceneView`), as in the list of flows. It leaves out what cannot be seen, and
  the site stays under its limit of 5 MB. The players and the maps are also sent as stills (`still={!ready}`) and draw the rest once
  the browser has started them. A new player or map needs the same, or each of its pages grows by the hidden parts.
- **A row of a data panel can be a link:** give it `href`. The router flow leads from each step to the recorded reply.
- **A sentence of a story that is longer than a step may be** is not cut and not retyped: in the checking flow its opening
  is the title of the step and the rest its text.
- **A step can name its own recording.** `recording` on a step replaces the line under the picture. It is written with
  `{values.x}`, like every text of a step.
- **A flow with its own player** (a switch, a slider) puts it into the slot `player` of the layout `Flow`. It wraps
  `FlowPlayer` and hands it another scene; `extra` puts something right under the picture.
- **The page of a flow is its picture.** Title, one sentence, player, folds, the picture to remember, check yourself, sources. The
  explanation stands in the notes of the boxes. What does not fit a note, such as a list of recordings or a long quote, is a fold
  (`<details data-explains>`) in the default slot of `Flow`, right below "All steps in words". The slot `more` stands below the
  folds. `recorded` replaces the sentence "Real questions" in the note of the recording.
- **What a reader must know before trusting a picture stays in sight.** The agent and the graph have hardly been measured, so the
  label of their story is the line `trust` under the title, not a note.
- **The numbers flow has nine steps.** The storyboard's last step does two things, taking three quarters away and
  naming the rest, so it is shown as two pictures.
- **The map's views and failures** are in `src/scenes/map-views.ts`. A state replaces the short line in a box (`says`),
  so the consequence stands where the part is. A stopped box has a dashed outline and says "Stopped".
- **A reply** has the same frame for all four outcomes: a line on the left, an icon, a word and its meaning. A refusal
  never looks like an error. Long passages show their start and open on request.
- **Future.** A dashed outline means "not built": on the map, as the tag on each card, and in the pitch. The outlines are a
  layer of their own (`src/components/future/`) over the map of `src/scenes/future-map.ts`. On the wide drawing no box moves.
  On the phone drawing the rows move apart to make room. A new card in `future.json` needs a place there in both drawings, or
  the build stops. A card whose "room already left" starts with "None" gets a cross instead of a plug.
- **An outline is a box with a cell note.** While the note is open, the outline is drawn into place and its box is lit. `noteOf()`
  writes the note from the card: what the part is, and as many whole sentences of "Why not yet" as fit into 40 words. The whole
  card stands in a fold below. Its address, `/future/#<id>`, is inside the fold, so the browser opens the fold by itself.
- **The five parts that would strain first** stand on the page in their order. What would change stands in their notes.
- **The pitch** opens with `/future/?card=<id>`. Any link with `data-pitch="<id>"` on that page opens it too.

## The cell note

A box with more to say has a small triangle in its upper right corner, as a cell of a spreadsheet does. This is the one gesture
of the whole site. A page shows few words, and its notes hold the rest.

- **What a note holds:** at most one short title, one to three sentences (40 words at most), and one link. `checkScene()` stops the
  build on a longer note in a picture, and `tests/notes.spec.ts` measures all others.
- **One mechanism.** A button with `popovertarget` and an element with `popover`. The browser opens it on a press, closes it with
  Escape or a press elsewhere, and keeps one open at a time, also without JavaScript. `scripts/notes.ts` only adds the opening on
  hover, the place on a phone and the switch.
- **On a box of a page:** `<Note id="…" title="…" about="…">text</Note>` inside an element with the class `noted`. If the box is a link
  already, or opens a fold, use `press="corner"`: only the corner opens the note. While the fold of a `noted` box is open, pointing
  at it opens no note, because the fold says the same and more.
- **On a box of a picture:** give the node `explain: { title, text, link? }`. The player lays a button over the box in both drawings.
  The text may use `{values.x}`, and a typed digit stops the build.
- **Colour:** the triangle takes the lane of its box, or is grey. It is never red, because red is time. A box of the graph lane has round
  corners, so its triangle stands a little further in.
- **The as-of line can be dragged across boxes that have notes.** On that one step only the corner of a box opens its note.
- **On a phone** the note lies at the lower edge, above the bar of the player, or at the upper edge if the box would be covered.
- **Chrome tries only five other places for a note.** A longer list in `position-try-fallbacks` is cut without a word.
- **A page that moves below a resting pointer opens nothing.** `scripts/notes.ts` counts only a pointer that moved itself.
- **"Show notes" in the header** lays every note open in its place, and every `<details data-explains>` too. The browser remembers it.
  The answers under "Check yourself" stay folded. A new fold that explains something needs `data-explains`; one that hides an
  answer must not have it.
- **Notes of narrow boxes stand together.** Inside a table cell or a small box, a shown note would be a column of single words. So
  the notes of a table or a row of boxes go into one `<div class="picture-notes">` below it, and each has a title that is clear alone.
  A term in running text is the exception: its note follows it directly and appears in brackets.
- **An open note holds a playing picture,** and a new step closes the note.
- **The notes of the other acts** stand below "All steps in words", so every note can be read from any step, on paper and without JavaScript.

## How many words a page shows

`tests/words.spec.ts` counts the visible words of every page and fails above its limit. Not counted: words inside pictures, closed
notes and closed folds. If a text does not fit, it goes into a note, a step or a fold. A page is never made longer by raising its limit.
On a page with tabs the limit holds for every tab, and the test opens each one.

**A shortened quote never loses a condition, a "not" or a date.** Cut where a statement is complete, and add "…".

## The Ask page

- **Each recording has its own page:** `/ask/<id>/`, for example `/ask/aapl-q3/`. It works without JavaScript. An address that
  ends in `#map` starts the replay. `/ask/` shows the questions by kind, in tabs. A new file in
  `public/recordings/` that the index lists gets its page and its row by itself.
- **A row is a cell with a note.** It shows the question, how it ended and what the recording teaches. The start of the answer stands
  in the note, cut by `answerStart()` at the end of a sentence. A question asked several times in a row stands there once,
  and pointing at a further reply lights only its own part of the row. The
  usual as-of date is named once at the top, and a row shows its own date only if it is another one.
- **One box filters and asks.** It searches all kinds while the reader types, and the tabs are away for that time. If nothing fits, or the reader presses the button and the
  question is not recorded, the page names the three nearest questions: those that share the most words, each wording once.
- **The replay is built from the trace,** never written by hand. It has only the steps that the trace shows. It starts when the
  reader presses the button, and not with reduced motion.
- **A step of the trace** opens to the fields that went in and came out, and then to its JSON.
- **Live mode is taken out of the build, not hidden.** Without `PUBLIC_LIVE=1`, `astro.config.ts` puts `NoLive.tsx` in the
  place of `live/LiveAsk.tsx`. Keep everything that only live mode needs in `live/` and `live.css`; a test searches the built
  files. `RAG_API_URL` is read in `astro.config.ts` only.
- **"The model is loading"** is a guess of the page, because the API does not say it. It appears after a few seconds, until the
  first reply that used the search. The date field starts empty, because the API has no default date either.
- **Tests of live mode** start a fake API (`tests/fake-api.ts`) and a second server. Ports: `LIVE_PORT` and `FAKE_API_PORT`,
  by default 100 and 200 above `SITE_PORT`.
  That server has a cache folder of its own (`VITE_CACHE_DIR`). Two test runs once shared one: the first renamed files while the
  second read them, and the page of the second stayed empty.

## Places to press, and small text

- A link that stands alone is at least 44 px high, or gets a larger invisible area with `::before`. Links inside a sentence stay as they are.
- No text is shown below 12 px at 360 px width. The check also reads the parts of a label (`tspan`), which can have their own size.

## Add a flow

1. Write `src/scenes/<name>.ts`. Export a function that takes the story and its items and returns `scene`, `panels`
   and `values`. Copy the form of `numbers.ts`.
2. Give every box, line and spot a place in `wide` (760 units across) and in `phone` (360 across). Labels are 14
   units or more, so that they stay above 12 px.
3. Write step texts with `{values.x}`. A typed digit stops the build, and so does a text over 160 characters.
4. If the flow reads special `items`, add a schema for them in `src/lib/schemas.ts`.
5. Add an entry to `src/lib/flows.ts` and a page in `src/pages/flows/` that uses the layout `Flow`. The list
   of flows and the map panels then link to it by themselves. The last number of an entry picks the step for the list.
6. If the page has other parts too, as Results has, add it to `PLAYERS_INSIDE` in `tests/pages.ts`, so that the picture checks reach it.
   The pages of the recordings are in that list by themselves.
7. Run `npm run verify`. It steps through every flow at four widths and fails if a label leaves its box or two chips
   overlap, and on a phone if the lit box is hidden. Then run `npm run shots` and look at the pictures.
8. Give each box that needs one an `explain`, and leave the page itself with the questions, the sources and a fold or two, as
   `router.astro` does. Then add each picture of the flow to `FLOW_PICTURES` in `tests/notes.spec.ts`, with its number of notes.

What a step can do besides lighting boxes and lines:

- `absent` takes boxes out of the picture, `muted` shows them as not used (dashed, quiet text).
- `asOf` names the spot of the as-of line. The layout needs a `sweep`, the area that the line shades to its right.
- A node with the look `axis` is a time line with `ticks`. A layout with `webs` draws many points and links in a box.
- A layout with `tiles` draws small rectangles in a box, to scale: a vector, the chunks of a section, the parts of a filing.
- A line and a token can have their own `lane` colour. A node can belong to several acts: `act: ['lists', 'context']`.

A box can hold more than plain notes. Give the node an `art` ([`node-art.ts`](../src/lib/node-art.ts)): a stage name,
a ranked list (`rowSpot()` gives the place of each chip), a ruler, a budget bar, or text with `[[marked]]` words. The
text flow and the checking flow use all of them.

- A chip that stands in several lists gets one token per list. The token of the next list names the places it comes
  `from`, and one copy travels from each.
- `detail` is a second, quieter text in a chip; it can differ between the two drawings.
- A token with the tone `lens` is an empty frame around another token. Only a lens may cover something.

Every style sheet is loaded on every flow page, and flows use the same box names. So a rule for a box or a chip of one flow
starts with its scene, `[data-scene='chunking']`, or with a class of its own.

Boxes never move between steps. If a step needs different boxes, start a new act.

## Add a page

1. Add the page in `src/pages/`, inside the layout `Base`. Set its entry in `NAVIGATION` to `built: true`.
2. Link with `page('/map/')`, which adds the base path, and end the address with a slash.
3. Write a figure as `<Fact id="corpus.counts.facts" />`. In a list, an entry is found by its id, name, ticker or
   configuration: `corpus.chunk_sets.standard.chunks`. Text that comes from a recording or a story stands in an element
   with `data-story`; its numbers are compared with the data files.
4. Write the first use of a term as `<Term id="as-of-date">as-of date</Term>`. Later uses on a page become plain text.
5. A new flow is linked from its map panel by itself: `FLOWS_OF` in `src/scenes/map-panels.ts` lists the names. A new page gets a
   door on the home page in `src/components/home/Doors.astro`: a small picture that moves when it is pointed at, a name, two to four words on what it holds, and a note.

## Tabs

`<nav data-tabs>` holds plain links to the parts of the page, and each part has the class `tab-panel`. `scripts/tabs.ts` makes tabs of
them: arrow keys, Home and End, and any address inside a part opens its tab. Without JavaScript and on paper all parts stand one
below the other. A test that looks at a page with tabs uses `inEveryTab()` from `tests/pages.ts`.

## The Results page

- **Four tabs, one question each:** did a change help (`#scores`), whole answers, learn the scores, how a run works.
- **One vocabulary for luck:** "could be luck", "more than luck", "no difference". A change that is more than luck has filled,
  coloured squares and a triangle. One that could be luck stays grey with an empty circle, so nobody needs a note to tell them apart.
- **The picture opens where there is something to see:** on the first score on which a change is more than luck, else on Recall@10
  (`firstScore()`). The data decides, and the page without JavaScript shows the same score.
- **A row says what it is compared with, if that is not the first row.** Such a row shows "against" and the plain name of its
  partner, and so do its note and its table. Without it, a small change on a weak partner looks like a bad result.
- **Never one total over all kinds of questions.** `WholeAnswers.astro` has a column for each kind, and a kind that failed stands in
  the same row as the others. Runs with the same figures share a column.
- **A new row, a first row, a new score or question set, and confirmed keys need no code.** `src/lib/results.ts` arranges
  whatever `results.json` holds. `tests/growth.spec.ts` builds the site from a copy with a made-up row and proves it.
- **Every score stands beside `beside(provisional, n)`**, the label with the number of questions. Never show one without it.
- **"Provisional" belongs to a question set.** A row is provisional until its `key_state` is `confirmed`; a row without that field
  uses `answer_keys`. So one set can lose the label while the others keep it. The banner and the sentences on Home, About, the
  text flow and in the pitches follow from the same rows (`src/lib/key-state.ts`). Never type the state of the keys into a page.
- **Who wrote and checked what:** AI agents write the questions, the keys and the grades. A key set is confirmed after a check by code,
  a check by a second agent and a sample read by a person. Never write that a person confirmed something before the data says so.
- **What a score is called and what it counts** comes from `details/scores.json`, one sentence for each score. Never type such a
  sentence into a page. `data.ts` hands the texts over (`scoreTexts`), and an island gets them as a prop. A score without a
  sentence appears under its own key.
- **A place counts filing sections, not chunks.** A pressed square says where the first right section stood, here and for the
  parent (`placeInWords`). The parent's place belongs to the run that the row was compared with, which can be an older one.
- **A count stands beside its share,** as in "17 of 18". The two can have different units: companies are counted over all
  questions, and their share is an average of one share per question. "Outcome as expected" exists only as a count.
- **Won is blue with a plus, lost is amber with a minus.** The plan says green and red, but those two tokens are hard to tell
  apart with colour blindness. The sign in the square says it too.
- **Charts** are made of boxes on the page, so one drawing fits every width and all words stay HTML text. Each has a title with the
  finding, and a table.
- **A chart of EV1** gets a component in `src/components/results/` and leaves the list in `src/lib/coming.ts`.
- **Invented figures** stand in `src/made-up/` and are shown with the words "made up".

## Decisions and About

- **Decisions are forks of one road.** The solid line runs through every choice, and a dashed line leaves it for what was turned down.
  The note of a box holds the reason, its fold the whole record. An address such as `/decisions/#decision-6` opens that fold.
- **A dashed way is a piece of the record, word for word** (`SHORT` in `src/lib/decisions.ts`). The build stops if the record no longer
  holds it. A condition stands beside it (`but`), as in "built as an option". A new decision needs no code: it shows its whole text
  until it gets a short form.
- **About is a sheet:** a row for each question, a cell for each answer, a note in every cell. In the row "What you see here" the edge
  of a cell says how a thing came about: solid is real, double is recorded, dashed is made up.

## The practice tools

- **One tab for each tool.** The first shows all pictures without their words, as the exercise does, and the note of a picture is
  its line to remember. The questions are one fold for each flow, with a dot for each question: empty, half ("again") or full ("knew it").
- **Redraw mode and "What happens next?" live in the player**, in `src/components/practice/`. `usePractice()` in
  `src/lib/practice-mode.ts` loads them when they are first needed. `?practice=redraw` and `?practice=next` open them from a link.
  Every new flow gets both without extra code, and `src/lib/practice.ts` puts it on the Practice page and the wall.
- **What is asked** comes from the scene: `redrawPictures()` takes one picture for each act, and asks for each named box once.
  A box without a name stays as it is. An act with fewer than three new names is left out.
- **"Hide labels" starts with revealing, a link from Practice with placing.** Stepping, playing and replaying bring the labels back.
- **Right and wrong** are shown by a tick, and by a cross with a struck label. They have no colour of their own.
- **The questions** of all flows stand in `src/lib/questions.ts`. A flow page shows its group with `<Questions of="numbers" />`.
  Do not change the `id` of a question: the browser remembers it.
- **The pitch texts** stand in `src/practice/pitches.json`. An AI agent wrote them, and the page says so. `{keys}`
  becomes the sentence about the state of the answer keys. The build stops if a text is too long for its time or holds a typed digit.
- **The wall** prints two pictures on each A4 sheet. `KEY_STEP` in `src/lib/practice.ts` picks the still of a flow.
- **On a phone the page scrolls** so that neither the list of labels nor a bar with `data-top-bar` covers the box in question.
- **Progress** is one entry, `practice`, in the local storage (`src/lib/progress.ts`).

## Show a reply of the system

`<RecordingView reply={recording('aapl-q3')} raw={page('/recordings/aapl-q3.json')} />` works in a page and in an island.
`actions` puts buttons below the question.
A live reply has no `filings` and no `passages`: hand over `{ request, response }` and leave the rest out. The display then
shows the filing number without a link, says that passage texts are not included, and has the whole trace in a fold-out.
