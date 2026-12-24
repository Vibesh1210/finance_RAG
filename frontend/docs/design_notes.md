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
| `src/lib/data.ts` | Reads the data at build time. Never import it from a `.tsx` island |
| `src/scenes/` | One file per picture. `system-map.ts` is the map; do not move its boxes |
| `src/lib/recording.ts` | Reads a recorded or live reply: answer, citations, passages, trace |
| `src/lib/ask.ts`, `src/lib/ask-data.ts` | The recorded questions: filter and nearest ones (browser), and the list itself (build time) |
| `src/scenes/ask.ts` | "Play this on the map": the steps of any reply, written from its trace |
| `src/components/ask/` | The picker, the replay, and in `live/` what only live mode needs |
| `scripts/numbers-match.ts` | The check of all digits, with the short reviewed list of names such as bge-m3 |
| `src/components/flows/` | What only some flows need: drawings inside a box, the as-of line, the switch "LLM off" |
| `src/lib/node-art.ts` | The kinds of drawings a box can hold |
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
- **The map panel** opens on the side away from the pressed box. On a small screen it is a sheet at the lower edge.
- **Keys** work only while the focus is inside the player, so they never take a key from the page.
- **Theme.** Two states. Choosing the one the system has forgets the choice, and the page follows the system again.
- **Navigation** lists only pages that exist. There are no "soon" labels.
- **Terms** open with the browser's popover, so they also work without JavaScript.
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
  slider under the picture (`extra`) counts as lit. A change inside a step, such as a dragged date, never moves the page.
- **The home replay** uses the player with `arrange="stacked"`, `wideFrom={960}`, `autoplay` and `main={false}`. It is the
  only one that starts by itself, once, and never with reduced motion.
- **A step can name its own recording.** `recording` on a step replaces the line under the picture. It is written with
  `{values.x}`, like every text of a step.
- **A flow with its own player** (a switch, a slider) puts it into the slot `player` of the layout `Flow`. It wraps
  `FlowPlayer` and hands it another scene; `extra` puts something right under the picture. The slot `more` stands below
  the explanation, and `recorded` replaces the sentence "Real questions, recorded on …".
- **The numbers flow has nine steps.** The storyboard's last step does two things, taking three quarters away and
  naming the rest, so it is shown as two pictures.
- **The map's views and failures** are in `src/scenes/map-views.ts`. A state replaces the short line in a box (`says`),
  so the consequence stands where the part is. A stopped box has a dashed outline and says "Stopped".
- **A reply** has the same frame for all four outcomes: a line on the left, an icon, a word and its meaning. A refusal
  never looks like an error. Long passages show their start and open on request.

## The Ask page

- **Each recording has its own page:** `/ask/<id>/`, for example `/ask/aapl-q3/`. It works without JavaScript. An address that
  ends in `#map` starts the replay. `/ask/` lists all questions with the start of their answers. A new file in
  `public/recordings/` that the index lists gets its page by itself.
- **One box filters and asks.** It filters while the reader types. If nothing fits, or the reader presses the button and the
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

## Add a flow

1. Write `src/scenes/<name>.ts`. Export a function that takes the story and its items and returns `scene`, `panels`
   and `values`. Copy the form of `numbers.ts`.
2. Give every box, line and spot a place in `wide` (760 units across) and in `phone` (360 across). Labels are 14
   units or more, so that they stay above 12 px.
3. Write step texts with `{values.x}`. A typed digit stops the build, and so does a text over 160 characters.
4. If the flow reads special `items`, add a schema for them in `src/lib/schemas.ts`.
5. Add an entry to `src/lib/flows.ts` and a page in `src/pages/flows/` that uses the layout `Flow`. The home page, the list
   of flows and the map panels then link to it by themselves. `still` in the entry picks the step for the list.
6. Run `npm run verify`. It steps through every flow at four widths and fails if a label leaves its box or two chips
   overlap, and on a phone if the lit box is hidden. Then run `npm run shots` and look at the pictures.

What a step can do besides lighting boxes and lines:

- `absent` takes boxes out of the picture, `muted` shows them as not used (dashed, quiet text).
- `asOf` names the spot of the as-of line. The layout needs a `sweep`, the area that the line shades to its right.
- A node with the look `axis` is a time line with `ticks`. A layout with `webs` draws many points and links in a box.
- A line can have its own `lane` colour. A node can belong to several acts: `act: ['lists', 'context']`.

A box can hold more than plain notes. Give the node an `art` ([`node-art.ts`](../src/lib/node-art.ts)): a stage name,
a ranked list (`rowSpot()` gives the place of each chip), a ruler, a budget bar, or text with `[[marked]]` words. The
text flow and the checking flow use all of them.

- A chip that stands in several lists gets one token per list. The token of the next list names the places it comes
  `from`, and one copy travels from each.
- `detail` is a second, quieter text in a chip; it can differ between the two drawings.
- A token with the tone `lens` is an empty frame around another token. Only a lens may cover something.

Every style sheet is loaded on every flow page. A rule for one flow starts with its lane or its own class, because another
flow may use the same box name.

Boxes never move between steps. If a step needs different boxes, start a new act.

## Add a page

1. Add the page in `src/pages/`, inside the layout `Base`. Set its entry in `NAVIGATION` to `built: true`.
2. Link with `page('/map/')`, which adds the base path, and end the address with a slash.
3. Write a figure as `<Fact id="corpus.counts.facts" />`. In a list, an entry is found by its id, name, ticker or
   configuration: `corpus.chunk_sets.standard.chunks`. Text that comes from a recording or a story stands in an element
   with `data-story`; its numbers are compared with the data files.
4. Write the first use of a term as `<Term id="as-of-date">as-of date</Term>`. Later uses on a page become plain text.
5. A new flow is linked from its map panel by itself: `FLOWS_OF` in `src/scenes/map-panels.ts` lists the names. The home
   page lists a page under "Where to go next" once its `NAVIGATION` entry is `built: true`.

## Show a reply of the system

`<RecordingView reply={recording('aapl-q3')} raw={page('/recordings/aapl-q3.json')} />` works in a page and in an island.
`actions` puts buttons below the question.
A live reply has no `filings` and no `passages`: hand over `{ request, response }` and leave the rest out. The display then
shows the filing number without a link, says that passage texts are not included, and has the whole trace in a fold-out.
