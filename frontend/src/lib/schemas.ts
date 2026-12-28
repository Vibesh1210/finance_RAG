/**
 * One Zod schema for every data file of plan section 5.3. The build stops if a file does not fit.
 * The shapes are those of the export (src/data/schemas/*.schema.json), which adds some fields to
 * the plan. `strictObject` is used on purpose: a field nobody declared is a mistake in the export
 * or here, and must be noticed. `npm run verify` checks the export against these schemas.
 */
import { z } from 'zod';
import { KEY_STATES } from './key-state';

const date = z.iso.date();
const text = z.string().min(1);
const maybeText = text.nullable();
const count = z.number().int().nonnegative();
const outcome = z.enum(['answered', 'abstained', 'refused', 'clarify']);
const link = z.strictObject({ text, source: text });
const filings = z.record(z.string(), z.strictObject({ ticker: text, company: text, form: text, public_at: text, url: z.url() }));

const header = {
  schema: z.literal(1),
  exported_at: text,
  code_version: text,
  sources: z.array(z.strictObject({ path: text, sha256: z.string().regex(/^[0-9a-f]{64}$/).nullable() })),
  /** Only in the files of src/fixtures. The real export never sets it. */
  fixture: z.literal(true).optional(),
};

export const corpusSchema = z.strictObject({
  ...header,
  counts: z.strictObject({
    filings_registered: count,
    filings_used: count,
    facts: count,
    supersession_links: count,
    companies: count,
    graph_links: count,
    graph_companies: count,
    graph_filings: count,
  }),
  chunk_sets: z.array(
    z.strictObject({
      name: text,
      chunks: count,
      parents: count,
      target_tokens: count,
      overlap_tokens: count,
      parent_target_tokens: count.nullable(),
      average_tokens: z.number().nonnegative(),
      longest_tokens: count,
      status: text,
      has_word_weights: z.boolean(),
    }),
  ),
  companies: z.array(
    z.strictObject({
      ticker: text,
      name: text,
      short_name: text,
      fiscal_years: z.array(z.strictObject({ label: text, start: date, end: date })),
    }),
  ),
});

const stageValue = z.union([z.string(), z.number()]);

export const configurationsSchema = z.strictObject({
  ...header,
  configurations: z.array(
    z.strictObject({
      name: text,
      based_on: text.nullable(),
      plain_name: text,
      purpose: text,
      stages: z.record(z.string(), stageValue),
      changed: z.strictObject({ stage: text, from: stageValue, to: stageValue }).nullable(),
      needs: text.nullable(),
    }),
  ),
});

const answerKeys = z.enum(['draft', 'confirmed']);
const keyStates = z.enum(KEY_STATES);
/** Who checked the answer keys of a set (docs/lld/site_export.md). */
const keyChecks = z.strictObject({
  state: keyStates,
  checks: z.array(z.strictObject({ check: text, on: text, by: text, checked: count, failed: count, written_by: maybeText, sample_of: count.nullable() })),
});
const score = z.strictObject({ value: z.number().nullable(), n: count, display: text });

export const resultsSchema = z.strictObject({
  ...header,
  answer_keys: answerKeys,
  rows: z.array(
    z.strictObject({
      configuration: text,
      question_set: text,
      mode: text,
      run_id: text,
      code_version: text,
      finished_at: text,
      questions: count,
      errors: count,
      answer_keys: answerKeys,
      /** These three are missing in older exports. `judge` and `judge_state` are empty if nobody graded. */
      key_state: keyStates.optional(),
      judge: z.string().nullable().optional(),
      judge_state: z.enum(['tested', 'untested', '']).nullable().optional(),
      status: text,
      reason: z.string(),
      compared_with: maybeText,
      compared_run_id: maybeText,
      scores: z.record(z.string(), score),
      comparisons: z.record(
        z.string(),
        z.strictObject({ better: z.array(text), worse: z.array(text), same: count, verdict: text, chance_by_luck: z.number() }),
      ),
      latency_ms: z.record(z.string(), z.strictObject({ p50: z.number(), p95: z.number() })),
      tokens: z.record(z.string(), count),
      by_group: z.record(z.string(), z.record(z.string(), score)),
      notes: z.string(),
    }),
  ),
  coverage: z.array(z.strictObject({ configuration: text, measured: z.boolean(), sets: z.array(text) })),
  question_sets: z.array(
    z.strictObject({
      name: text,
      key_checks: keyChecks.optional(),
      questions: z.array(z.strictObject({ id: text, question: text, group: text, as_of: date, search_is_scored: z.boolean() })),
    }),
  ),
});

const place = z.number().int().positive().nullable();

/** details/scores.json: more about results.json. A row here has the run_id of a row there. */
export const scoreDetailsSchema = z.strictObject({
  ...header,
  answer_keys: answerKeys,
  /** What the code counts, in one sentence for each score. */
  scores: z.array(z.strictObject({ id: text, name: text, of: text, says: text, source: text })),
  rows: z.array(
    z.strictObject({
      configuration: text,
      question_set: text,
      mode: text,
      run_id: text,
      compared_with: maybeText,
      compared_run_id: maybeText,
      /** Search rows. A place counts filing sections; null: none was found; missing: the row has no parent. */
      questions: z.array(z.strictObject({ id: text, first_right_place: place, parent_first_right_place: place.optional() })).optional(),
      /** Rows of whole answers: "17 of 18". */
      counts: z.record(z.string(), z.strictObject({ count, total: count, of: z.enum(['questions', 'companies']), display: text })).optional(),
    }),
  ),
});

/** Every story has the same frame. What `items` holds differs from flow to flow. */
export const storySchema = z.strictObject({
  ...header,
  /** The exporter's code. `code_version` is that of the recorded run, null if nothing was recorded. */
  export_code_version: text,
  code_version: maybeText,
  id: text,
  question: maybeText,
  as_of: date.nullable(),
  run_id: maybeText,
  trace_id: maybeText,
  recorded_at: maybeText,
  label: maybeText,
  items: z.record(z.string(), z.unknown()),
  /** Named texts for the steps, ready to show. */
  values: z.record(z.string(), z.string()),
  /** What a storyboard wanted and does not exist, with the reason. */
  missing: z.array(z.strictObject({ what: text, why: text })),
  filings,
});

const figure = z.strictObject({
  id: text,
  ticker: text,
  metric: text,
  period: text,
  value: z.number(),
  display: text,
  start: date,
  end: date,
  accession: text,
});

/** What the numbers flow needs in `items` (storyboard 3.4). */
export const numbersItemsSchema = z.object({
  words: z.array(z.strictObject({ id: text, text, kind: z.enum(['company', 'metric', 'period', 'harmless']) })).min(1),
  calendar: z.strictObject({ ticker: text, period: text, start: date, end: date }),
  registry: z.strictObject({ ticker: text, metric: text, tag: text }),
  fact: figure,
  fourth_quarter: z.strictObject({
    question: text,
    trace_id: text,
    year: figure,
    quarters: z.array(figure).length(3),
    result: z.strictObject({ value: z.number(), display: text }),
  }),
});

/** The filed totals behind a calculated figure, as a trace holds them. */
export const recordedInputsSchema = z.object({
  numbers: z.array(z.object({
    result: z.object({ inputs: z.array(z.object({ metric_key: text, ticker: text, value: z.string().regex(/^-?\d+$/), period_end: date })).min(1) }),
  })).min(1),
});

const chunkItem = z.object({
  chunk_id: count,
  accession: text,
  section: text,
  form: text,
  public_at: text,
  text: z.string(),
  tokens: count,
  dense_rank: count.nullable(),
  cosine_distance: z.number().nullable(),
  keyword_rank: count.nullable(),
  fused_rank: count.nullable(),
  fused_score: z.number().nullable(),
  rerank_rank: count.nullable(),
  rerank_score: z.number().nullable(),
  passage_id: maybeText,
});

/** What the text flow needs in `items` (plan 5.3). */
export const textItemsSchema = z.object({ chunks: z.array(chunkItem) });

/** What the as-of flow needs in `items` (storyboard 3.8). */
export const asOfItemsSchema = z.object({
  period: z.strictObject({ ticker: text, start: date, end: date }),
  figures: z.array(z.object({ id: z.enum(['original', 'superseding']), display: text, public_at: text, accession: text })).length(2),
  stops: z.array(z.strictObject({ as_of: date, shows: z.enum(['original', 'superseding']).nullable(), display: text })).length(3),
  text: z.object({
    question: text,
    as_of: date,
    documents: z.array(z.object({ kind: z.enum(['press_release', 'report']), accession: text, form: text, public_at: text, visible: z.boolean() })).length(2),
    passages: z.array(z.object({ passage_id: text, accession: text, section: text })).min(1),
  }),
  filter: text,
  /** Why the figure was revised, in the words of the later report. */
  reason: z.strictObject({ accession: text, heading: text, quote: text, separated_sales: z.strictObject({ value: z.number(), display: text }) }),
  /** One recorded question, asked before and after a report was public. */
  askable: z.array(z.strictObject({ question: text, as_of: date, recording: text, status: outcome, trace_id: text, answer: text })).min(1),
});

const argument = z.union([z.string(), z.number(), z.array(z.string())]);

/** What the agent flow needs in `items` (storyboard 3.6). */
export const agentItemsSchema = z.object({
  steps: z.array(z.object({ step: count, action: text, arguments: z.record(z.string(), argument), reply: text, result_ids: z.array(text) })).length(3),
  results: z.array(z.object({ id: text, label: text, display: text, computation: maybeText, citations: z.array(text) })).length(3),
  answer: text,
  tools: z.array(text).length(5),
});

/** What the graph flow needs in `items` (storyboard 3.7). */
export const graphItemsSchema = z.object({
  nodes: z.array(z.strictObject({ node_id: count, name: text, one_of_ours: z.boolean() })),
  links: z.array(z.object({ link_id: count, source: count, relation: text, target: count, named_by: count, quote: text, accession: text, section: text, public_at: text })),
  passage: z.object({ accession: text, section: text, text }),
  proposed: z.array(z.strictObject({ relation: text, name: text, quote: text })),
  gate: z.array(text).length(4),
  questions: z.array(z.object({ question: text, links: z.array(count), answer: text })).length(2),
  text_lane: z.object({ question: text, run_id: text, code_version: text, llm: text, answer: text }),
  /** The lane with no model at all, asked again at each export. */
  without_embedder: z.strictObject({ question: text, models: z.array(text).length(0), status: outcome, route: text, answer: text }),
  /** A recorded question that no stored link answers. */
  no_link: z.strictObject({ question: text, as_of: date, recording: text, status: outcome, trace_id: text, answer: text }),
});

/** What the ingestion flow needs in `items` (storyboard 3.1). */
export const ingestionItemsSchema = z.object({
  filing: z.object({ accession: text, company: text, form: text, public_at: text, file: text }),
  facts: z.array(z.object({ tag: text, display: text, start: date, end: date, label_fy: text, label_fp: text, newest_year: z.boolean() })).min(2),
  sections: z.array(z.strictObject({ section: text, part: text, title: maybeText, characters: count, kept: z.boolean() })).min(1),
  chunks_per_section: z.array(z.strictObject({ section: text, chunks: count })),
});

/** What the chunking flow needs in `items` (storyboard 3.2). */
export const chunkingItemsSchema = z.object({
  section: z.strictObject({ accession: text, section: text, title: text, characters: count }),
  chunks: z.array(z.strictObject({ chunk_id: count, start: count, end: count, characters: count, tokens: count, text: maybeText })).min(2),
  overlap: z.object({ chunks: z.array(count).length(2), start: count, end: count, characters: count, text, sentence: text, estimated_tokens: count }),
  border: z.strictObject({ last_chunk: count, section: text, next_chunk: count, next_section: text }),
  chunk_sets: z.array(z.object({
    name: text, chunks: count, parents: count, target_tokens: count, overlap_tokens: count, parent_target_tokens: count.nullable(),
    average_tokens: z.number(), longest_tokens: count, status: text,
  })).length(3),
  vector: z.strictObject({ chunk_id: count, values: z.array(z.number()).length(1024) }),
});

const decision = z.strictObject({ test: count, route: text, lane: z.enum(['refuse', 'ask_back', 'agent', 'text', 'graph', 'numbers']), reason: text });

/** What the router flow needs in `items` (storyboard 3.3). */
export const routerItemsSchema = z.object({
  tests: z.array(z.strictObject({ number: count, title: text, leads_to: decision.shape.lane })).length(8),
  questions: z.array(z.strictObject({ question: text, recording: maybeText, tickers: z.array(text).min(1), agent_off: decision, agent_on: decision })).length(7),
});

export const glossarySchema = z.strictObject({
  ...header,
  terms: z.array(z.strictObject({ id: text, term: text, group: text, meaning: text, source: text })),
});

/** details/glossary.json: the same meanings in parts. A part with a target is a link into our documents. */
export const glossaryDetailsSchema = z.strictObject({
  ...header,
  terms: z.array(z.strictObject({
    id: text,
    parts: z.array(z.strictObject({ text, target: z.strictObject({ document: text, section: maybeText, path: text }).nullable() })).min(1),
  })),
});

export const decisionsSchema = z.strictObject({
  ...header,
  decisions: z.array(
    z.strictObject({
      id: text,
      title: text,
      group: z.enum(['data', 'search', 'models', 'trust', 'measurement']),
      choice: text,
      reason: text,
      asked_often: z.boolean(),
      turned_down: maybeText,
      turned_down_source: maybeText,
      would_change: maybeText,
      would_change_source: maybeText,
      adr: maybeText,
      source: text,
    }),
  ),
  adrs: z.array(z.strictObject({ id: text, title: text, type: text, path: text })),
});

export const futureSchema = z.strictObject({
  ...header,
  groups: z.array(z.strictObject({ id: text, title: text })),
  cards: z.array(
    z.strictObject({
      id: text,
      group: text,
      title: text,
      /** The box of the HLD drawing that the card plugs into. */
      part: maybeText,
      one_breath: link,
      today: link,
      next: link,
      why_not_yet: link,
      brings_it_in: link,
      room_left: link,
    }),
  ),
  scale: z.strictObject({
    label: text,
    today: text,
    later: text,
    sizes: z.array(z.strictObject({ what: text, today: text, later: text })),
    strains: z.array(z.strictObject({ order: count, strain: text, change: text })),
    source: text,
  }),
  left_out: z.array(z.strictObject({ topic: text, why: text, brings_it_in: maybeText, source: text })),
});

export const diagramsSchema = z.strictObject({
  ...header,
  diagrams: z.array(z.strictObject({ id: text, section: text, title: text, labels: z.array(text), text, svg: text, note: maybeText, source: text })),
});

export const statusSchema = z.strictObject({
  ...header,
  last_updated: date,
  entries: z.array(
    z.strictObject({
      id: text, label: text, value: count, total: count.nullable(), display: text, all_passed: z.boolean(), path: text, line: count.nullable(), text,
    }),
  ),
});

export const recordingIndexSchema = z.strictObject({
  ...header,
  groups: z.array(z.strictObject({ id: text, title: text })),
  recordings: z.array(
    z.strictObject({
      id: text,
      group: text,
      teaches: text,
      question: text,
      as_of: date,
      configuration: text,
      recorded: z.boolean(),
      status: outcome.nullable(),
      route: maybeText,
      recorded_at: maybeText,
      code_version: maybeText,
      llm: maybeText,
      label: maybeText,
      reason_not_recorded: maybeText,
    }),
  ),
});

export const recordingSchema = z.strictObject({
  ...header,
  export_code_version: text,
  code_version: maybeText,
  id: text,
  group: text,
  teaches: text,
  request: z.strictObject({ question: text, as_of: date, configuration: text }),
  /** Exactly the body of POST /query with include_trace: true. */
  response: z.strictObject({
    status: outcome,
    route: text,
    text,
    citations: z.array(text),
    reason: maybeText,
    trace_id: text,
    trace: z.record(z.string(), z.unknown()),
  }),
  filings,
  passages: z.record(z.string(), z.strictObject({ text: z.string(), accession: text, section: text })),
  recorded_at: maybeText,
  llm: maybeText,
  label: maybeText,
  notes: z.array(text),
});

/** File name → schema. A JSON file that matches no entry stops the build. */
export const FILE_SCHEMAS: Record<string, z.ZodType> = {
  'corpus.json': corpusSchema,
  'configurations.json': configurationsSchema,
  'results.json': resultsSchema,
  'glossary.json': glossarySchema,
  'decisions.json': decisionsSchema,
  'future.json': futureSchema,
  'diagrams.json': diagramsSchema,
  'status.json': statusSchema,
};

/** The files in details/. They say more about entries of the files above, under the same ids. */
export const DETAIL_SCHEMAS: Record<string, z.ZodType> = {
  'scores.json': scoreDetailsSchema,
  'glossary.json': glossaryDetailsSchema,
};

export type ScoreDetails = z.infer<typeof scoreDetailsSchema>;
export type GlossaryPart = z.infer<typeof glossaryDetailsSchema>['terms'][number]['parts'][number];
export type Story = z.infer<typeof storySchema>;
export type NumbersItems = z.infer<typeof numbersItemsSchema>;
export type Recording = z.infer<typeof recordingSchema>;
export type AsOfItems = z.infer<typeof asOfItemsSchema>;
export type AgentItems = z.infer<typeof agentItemsSchema>;
export type GraphItems = z.infer<typeof graphItemsSchema>;
export type IngestionItems = z.infer<typeof ingestionItemsSchema>;
export type ChunkingItems = z.infer<typeof chunkingItemsSchema>;
export type RouterItems = z.infer<typeof routerItemsSchema>;
export type Glossary = z.infer<typeof glossarySchema>;
