/** The picture of the Decisions page: at each fork one way was taken, and the others were turned down. */
import type { z } from 'zod';
import type { decisionsSchema } from './schemas';

export type Decision = z.infer<typeof decisionsSchema>['decisions'][number];
/** A way in a few words. `but` is a condition of the record that must not be lost by the short form. */
export type Way = { name: string; but?: string };

/** Pieces of the recorded text, word for word. A decision that is not listed here shows its whole text. */
const SHORT: Record<string, Way[]> = {
  'decision-1': [{ name: 'Letting an LLM read figures out of passages' }],
  'decision-2': [{ name: 'A default date' }],
  'decision-3': [{ name: 'Separate vector databases and search engines' }],
  'decision-5': [{ name: 'Comparing two changes at once' }],
  'decision-6': [{ name: 'An LLM as the router', but: 'built as an option' }],
  'decision-7': [{ name: 'Relying on instructions in the prompt' }],
  'decision-8': [{ name: 'The tool calling built into a provider' }, { name: 'an agent framework' }],
  'decision-9': [{ name: 'A paid LLM' }],
  'decision-10': [{ name: 'Running every model only inside our own process' }],
  'decision-11': [{ name: 'LangChain and LlamaIndex' }, { name: 'an agent framework' }],
  'decision-12': [{ name: 'Answer keys that name a chunk' }],
  'decision-13': [{ name: 'Langfuse and OpenTelemetry' }],
  'decision-14': [{ name: 'The writer judging itself' }, { name: 'a self-hosted second model' }, { name: 'a paid model' }, { name: 'people only' }],
};

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** The ways that were turned down. Empty when the record names none. */
export function waysNotTaken({ id, turned_down: text }: Decision): Way[] {
  if (!text) return [];
  return (SHORT[id] ?? [{ name: text }]).map((way) => {
    for (const piece of [way.name, way.but]) {
      if (piece && !text.includes(piece)) throw new Error(`decisions.json: "${piece}" no longer stands in the text of ${id}. Review the short form in src/lib/decisions.ts`);
    }
    return { ...way, name: capital(way.name) };
  });
}
