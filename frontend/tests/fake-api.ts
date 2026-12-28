/**
 * A small stand-in for the backend, for the tests of live mode. It answers in the shapes of
 * backend/src/us_rag/serve/api.py, with recorded replies. It never starts a model or a database.
 */
import { readFileSync } from 'node:fs';
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import type { Reply } from '../src/lib/recording';

export const recorded = (id: string): Reply => JSON.parse(readFileSync(`public/recordings/${id}.json`, 'utf8'));

type Answer = { status: number; body: unknown } | 'silence';
export type FakeApi = {
  /** What the next questions get. `silence` keeps the line open and says nothing. */
  answer: Answer;
  health: Answer;
  /** The bodies of all questions that arrived. */
  asked: Record<string, unknown>[];
  /** Questions whose caller hung up before the reply. */
  hungUp: number;
  stop: () => Promise<void>;
};

export const HEALTHY: Answer = {
  status: 200,
  body: { database: true, models: [{ role: 'embedder', name: 'BAAI/bge-m3', ok: true, detail: '' }] },
};
export const error = (status: number, kind: string, detail: string): Answer => ({ status, body: { error: kind, detail } });
export const reply = (id: string): Answer => ({ status: 200, body: recorded(id).response });

const bodyOf = async (request: IncomingMessage) => {
  let text = '';
  for await (const part of request) text += part;
  return text ? JSON.parse(text) : {};
};

export async function startFakeApi(port: number): Promise<FakeApi> {
  const send = (response: ServerResponse, answer: Answer) => {
    if (answer === 'silence') return;
    response.writeHead(answer.status, { 'Content-Type': 'application/json' }).end(JSON.stringify(answer.body));
  };
  const server = createServer(async (request, response) => {
    if (request.method === 'GET' && request.url === '/health') return send(response, api.health);
    if (request.method === 'POST' && request.url === '/query') {
      response.on('close', () => { if (!response.writableEnded) api.hungUp += 1; });
      api.asked.push(await bodyOf(request));
      return send(response, api.answer);
    }
    return send(response, error(404, 'invalid_request', 'Not Found'));
  });
  const api: FakeApi = {
    answer: reply('aapl-net-sales-fy2025'), health: HEALTHY, asked: [], hungUp: 0,
    stop: () => new Promise((done) => { server.close(() => done()); server.closeAllConnections(); }),
  };
  await new Promise<void>((ready, fail) => { server.once('error', fail).listen(port, '127.0.0.1', ready); });
  if ((server.address() as AddressInfo).port !== port) throw new Error('the fake API got another port');
  return api;
}
