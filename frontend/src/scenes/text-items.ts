/** What the text flow needs from its story and from two recordings. A gap stops the build. */
import { z } from 'zod';

const chunk = z.object({
  chunk_id: z.number(),
  accession: z.string(),
  section: z.string(),
  form: z.string(),
  public_at: z.string(),
  text: z.string(),
  tokens: z.number(),
  dense_rank: z.number().nullable(),
  cosine_distance: z.number().nullable(),
  keyword_rank: z.number().nullable(),
  fused_rank: z.number().nullable(),
  fused_score: z.number().nullable(),
  fusion: z.string().nullable(),
  rerank_rank: z.number().nullable(),
  rerank_score: z.number().nullable(),
});

const run = z.object({
  part: z.enum(['default', 'any_words', 'rerank']),
  run_id: z.string(),
  code_version: z.string(),
  recorded_at: z.string(),
  configuration: z.string(),
  words_found: z.number(),
  passages: z.number(),
  passage_tokens: z.number(),
});

export const textFlowItemsSchema = z.object({
  chunks: z.array(chunk).min(1),
  closest: z.array(z.object({ rank: z.number(), chunk_id: z.number(), cosine_distance: z.number() })).min(1),
  passages: z.array(z.object({ passage_id: z.string(), chunk_id: z.number(), tokens: z.number(), tokens_so_far: z.number() })).min(1),
  runs: z.array(run).length(3),
  written: z.object({
    code_version: z.string(),
    recorded_at: z.string(),
    llm: z.string(),
    draft: z.string(),
    answer: z.string(),
    cited: z.array(z.string()).min(1),
    figures_checked: z.number(),
    attempts: z.number(),
    recording: z.string(),
  }),
});

/** The written answer comes from a run of its own, whose passages stand in another order. */
export const textRecordingSchema = z.object({
  code_version: z.string(),
  recorded_at: z.string(),
  response: z.object({
    reason: z.string().nullable(),
    trace: z.object({ stages: z.array(z.object({ stage: z.string(), output: z.record(z.string(), z.unknown()) })) }),
  }),
});

const contextOutput = z.object({ passages: z.array(z.object({ passage_id: z.string(), accession: z.string(), section: z.string(), chunk_ids: z.array(z.number()).min(1), tokens: z.number() })) });

export type TextFlowItems = z.infer<typeof textFlowItemsSchema>;
export type TextChunk = z.infer<typeof chunk>;
export type RecordedPassage = { label: string; chunk: number; accession: string; section: string };
export type TextRecording = { passages: RecordedPassage[]; reason: string | null; recordedAt: string; codeVersion: string };

export function textRecording(file: unknown): TextRecording {
  const recording = textRecordingSchema.parse(file);
  const context = recording.response.trace.stages.find((stage) => stage.stage === 'context');
  const passages = contextOutput.parse(context?.output).passages
    .map((passage) => ({ label: passage.passage_id, chunk: passage.chunk_ids[0]!, accession: passage.accession, section: passage.section }));
  return { passages, reason: recording.response.reason, recordedAt: recording.recorded_at, codeVersion: recording.code_version };
}

/** The versions of a stage as the configurations file describes them. */
export const versionsSchema = z.object({
  configurations: z.array(z.object({ name: z.string(), purpose: z.string(), needs: z.string().nullable(), changed: z.object({ stage: z.string(), to: z.union([z.string(), z.number()]) }).nullable() })),
});
export type Versions = z.infer<typeof versionsSchema>['configurations'];
