/**
 * The two calls of live mode (plan 5.6). The browser talks only to its own address; the development
 * server passes /api/* on. This file is not part of the public build: see `withoutLive` in astro.config.ts.
 */
import { OUTCOMES, type Reply } from '../../../lib/recording';

export const HEALTH_LIMIT_MS = 3_000;
export const ANSWER_LIMIT_MS = 180_000;

export type ModelHealth = { role: string; name: string; ok: boolean; detail: string };
export type Health = { database: boolean; models: ModelHealth[] };
export type Asked = { question: string; as_of: string; configuration?: string };

export type Result =
  | { kind: 'reply'; response: Reply['response'] }
  /** 400, 413 and 422: something in the question has to change. */
  | { kind: 'invalid'; detail: string }
  /** 503: a part is missing, in the words of the API. */
  | { kind: 'missing'; detail: string }
  /** Anything else: no reply, or one that cannot be read. */
  | { kind: 'broken'; detail: string }
  | { kind: 'timeout' }
  | { kind: 'cancelled' };

/** A signal that ends the call after `limit`, or when the reader cancels. */
function limited(limit: number, cancel?: AbortSignal) {
  const controller = new AbortController();
  let late = false;
  const stop = () => controller.abort();
  const timer = setTimeout(() => { late = true; stop(); }, limit);
  cancel?.addEventListener('abort', stop);
  return {
    signal: controller.signal,
    wasLate: () => late,
    done: () => { clearTimeout(timer); cancel?.removeEventListener('abort', stop); },
  };
}

/** Null if the system does not answer in time, or not as it should. */
export async function checkHealth(): Promise<Health | null> {
  const limit = limited(HEALTH_LIMIT_MS);
  try {
    const reply = await fetch('/api/health', { signal: limit.signal });
    const body = await reply.json();
    return reply.ok && typeof body.database === 'boolean' && Array.isArray(body.models) ? body : null;
  } catch {
    return null;
  } finally {
    limit.done();
  }
}

const isReply = (body: Partial<Reply['response']>): body is Reply['response'] =>
  typeof body.status === 'string' && body.status in OUTCOMES && typeof body.text === 'string' && typeof body.route === 'string' && Array.isArray(body.citations);

export async function askLive(asked: Asked, cancel: AbortSignal): Promise<Result> {
  const limit = limited(ANSWER_LIMIT_MS, cancel);
  try {
    const reply = await fetch('/api/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...asked, include_trace: true }),
      signal: limit.signal,
    });
    const text = await reply.text();
    let body: Record<string, unknown> = {};
    try { body = JSON.parse(text) ?? {}; } catch { /* the pass-through answers in plain text if nothing listens */ }
    const detail = typeof body.detail === 'string' ? body.detail : '';
    if (reply.ok && isReply(body)) return { kind: 'reply', response: body };
    if ([400, 413, 422].includes(reply.status) && detail) return { kind: 'invalid', detail };
    if (reply.status === 503 && detail) return { kind: 'missing', detail };
    return { kind: 'broken', detail };
  } catch {
    if (limit.wasLate()) return { kind: 'timeout' };
    return cancel.aborted ? { kind: 'cancelled' } : { kind: 'broken', detail: '' };
  } finally {
    limit.done();
  }
}
