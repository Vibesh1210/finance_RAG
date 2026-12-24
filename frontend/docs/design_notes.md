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
| `scripts/numbers-match.ts` | The check of all digits, with the short reviewed list of names such as bge-m3 |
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
  bridge. List it after the lines it crosses. `npm run verify` fails if a line crosses a label.
- **On a phone** the step text and the controls are one bar at the lower edge, and the data panel stands between picture
  and bar. If the bar hides the lit boxes, the player scrolls the page just far enough (`useFollow`). It does so only
  after the reader has pressed something, and stops when the reader scrolls. So: light only the boxes of the present
  step, and list the box where the step ends last in `active`.
- **The home replay** uses the player with `arrange="stacked"`, `wideFrom={960}`, `autoplay` and `main={false}`. It is the
  only one that starts by itself, once, and never with reduced motion.
- **The numbers flow has nine steps.** The storyboard's last step does two things, taking three quarters away and
  naming the rest, so it is shown as two pictures.
- **The map's views and failures** are in `src/scenes/map-views.ts`. A state replaces the short line in a box (`says`),
  so the consequence stands where the part is. A stopped box has a dashed outline and says "Stopped".
- **A reply** has the same frame for all four outcomes: a line on the left, an icon, a word and its meaning. A refusal
  never looks like an error. Long passages show their start and open on request.

## Add a flow

1. Write `src/scenes/<name>.ts`. Export a function that takes the story and its items and returns `scene`, `panels`
   and `values`. Copy the form of `numbers.ts`.
2. Give every box, line and spot a place in `wide` (760 units across) and in `phone` (360 across). Labels are 14
   units or more, so that they stay above 12 px.
3. Write step texts with `{values.x}`. A typed digit stops the build, and so does a text over 160 characters.
4. If the flow reads special `items`, add a schema for them in `src/lib/schemas.ts`.
5. Add an entry to `src/lib/flows.ts` and a page in `src/pages/flows/` that uses the layout `Flow`.
6. Run `npm run verify`. It steps through every flow at four widths and fails if a label leaves its box or two chips
   overlap. Then run `npm run shots` and look at the pictures.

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

## The Results page

- **A new row, a first row, a new score or question set, and confirmed keys need no code.** `src/lib/results.ts` arranges
  whatever `results.json` holds. `tests/growth.spec.ts` builds the site from a copy with a made-up row and proves it.
- **Every score stands beside `beside(provisional, n)`**, the label with the number of questions. Never show one without it.
- **A score has a name and one sentence** in `src/lib/scores.ts`. An unknown one appears under its own key until it gets them.
- **Won is blue with a plus, lost is amber with a minus.** The plan says green and red, but those two tokens are hard to tell
  apart with colour blindness. In the plot the shape says it too.
- **Charts** place marks by percent, so one drawing fits every width and all words stay HTML text (`results/marks.tsx`).
  Each has a title with the finding, and a table.
- **A chart of EV1** gets a component in `src/components/results/` and leaves the list in `src/lib/coming.ts`.
- **Invented figures** stand in `src/made-up/` and are shown with the words "made up".

## Show a reply of the system

`<RecordingView reply={recording('aapl-q3')} raw={page('/recordings/aapl-q3.json')} />` works in a page and in an island.
A live reply has no `filings` and no `passages`: hand over `{ request, response }` and leave the rest out. The display then
shows the filing number without a link, and the raw trace in a fold-out.
