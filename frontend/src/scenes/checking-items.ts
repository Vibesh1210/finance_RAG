/** What the checking flow needs from its story. A gap stops the build. */
import { z } from 'zod';

const refused = z.object({ attempt: z.number(), draft: z.string(), failures: z.array(z.object({ kind: z.string(), detail: z.string() })).min(1) });

export const checkingItemsSchema = z.object({
  passage: z.object({ chunk_id: z.number(), passage_id: z.string(), accession: z.string(), section: z.string(), note: z.string(), row: z.string(), digits: z.string() }),
  claims: z.array(z.object({ id: z.string(), claim: z.string(), passes: z.boolean(), reason: z.string().nullable() })),
  refused: z.array(refused).length(2),
  shown_instead: z.object({ status: z.string(), text: z.string(), reason: z.string() }),
  accepted: z.object({ run_id: z.string(), code_version: z.string(), recorded_at: z.string(), draft: z.string(), figures_checked: z.number(), answer: z.string() }),
});
export type CheckingItems = z.infer<typeof checkingItemsSchema>;
