/** Reads src/made-up: invented figures for teaching. They are kept apart from the export and always shown as made up. */
import { z } from 'zod';
import example from '../made-up/worked-example.json';

const text = z.string().min(1);
const whole = z.number().int().nonnegative();

const workedExampleSchema = z.strictObject({
  made_up: z.literal(true),
  why: text,
  source: text,
  key: z.array(text),
  positions: z.array(z.strictObject({ position: whole, section: text.nullable(), sentence: z.boolean() })),
  scores: z.array(z.strictObject({ score: text, working: text, value: text, looks_at: whole, counts: z.array(whole) })),
  /** Won and lost, to try in the sign test. */
  splits: z.array(z.strictObject({ won: whole, lost: whole })),
});

export type WorkedExample = z.infer<typeof workedExampleSchema>;
export const workedExample = workedExampleSchema.parse(example);
