# LLD · Model gateway

The model gateway is the only part of the code that talks to a model. Everything else sees four small
interfaces, so a model can move from this laptop to a GPU server by changing a setting, with no change
in the code. This low-level design (LLD) lists the interfaces, the implementations and the errors.

Code: `backend/src/us_rag/models/`. "In-process" means that the model runs inside our own Python
program; "HTTP" means that it runs in a separate server.

## 1. The picture

```text
 settings ─1─► factory ─2─► ModelSet
                             ├─ embedder ──► in-process bge-m3        or  HTTP server
                             ├─ reranker ──► in-process bge-reranker  or  HTTP server   or none
                             ├─ llm ───────► HTTP server  or  Gemini                    or none
                             └─ judge ─────► Gemini                                     or none
 a stage ─3─► one of the four ─4─► result, or a ModelError
```

Arrows: 1 providers, addresses, names; 2 four objects, nothing loaded yet; 3 texts or a prompt; 4 vectors,
scores or a reply.

## 2. The interfaces (`base.py`)

| Role | Call | Gives |
|---|---|---|
| Embedder: text → vector | `embed(texts, *, sparse=False)` | One `Embedding(dense, sparse)` per text: 1,024 numbers and, if asked, word weights |
| Reranker: how well does a passage answer? | `score(question, passages)` | One number per passage, higher is better |
| LLM (large language model) | `complete(prompt, *, system, max_tokens, temperature=0.0, json_mode)` | `LLMReply(text, model, prompt_tokens, completion_tokens, latency_ms, finish_reason)` |
| All | `health()` | `Health(name, address, ok, detail)` |

Rules for each implementation:

- Creating it is cheap. A model is loaded, or a server contacted, only at first use.
- It raises only errors of the family below.
- It can be used by several threads, because the API answers in parallel.

An embedder also has an **identity**, for example `BAAI/bge-m3/in-process/2048/normalized`. It is stored
with each set of vectors. Vectors are only compared within one identity.

## 3. The implementations

| Class | Selected by | Details |
|---|---|---|
| `InProcessEmbedder` | `EMBED_PROVIDER=in_process` (default) | The only one that gives word weights |
| `HttpEmbedder` | `http` | `POST /v1/embeddings`, 32 texts at a time |
| `InProcessReranker` | `RERANK_PROVIDER=in_process` | Question and passage up to 2,048 tokens together. Longer is an error, not a silent cut |
| `HttpReranker` | `http` | `POST /v1/rerank`; reads the reply formats of vLLM and TEI, two common model servers |
| `OpenAICompatibleLLM` | `LLM_PROVIDER=openai_compatible` | `POST /v1/chat/completions`. If the server refuses a separate system message or JSON mode, it asks again without it, at most twice per call. The change is recorded: `adjustments` in the reply and the trace |
| `GeminiLLM` | `LLM_PROVIDER=gemini` | One request, no repeat. **Sends filing text to Google** |
| Stand-ins (`stand_in.py`) | Tests only | Predictable replies without a model |

**The judge** grades answers in the evaluation and is always Gemini. The planned working LLM is Gemma on
an own server, so that writer and judge differ. The working LLM has not been chosen finally.

`ModelServer` (`model_server.py`) is the one place that sends HTTP requests to model servers. It accepts
an address with or without `/v1`, sends each request once, and puts replies back into the order of the
texts. If an entry is missing or appears twice, the whole reply is refused: a score on the wrong passage
would be worse than an error.

**Tried with real models:** both in-process models, and Gemini for the graph extraction, four written answers
and a trial of the agent. The HTTP
clients have only been tested against imitated replies.

## 4. Errors

| Error | Meaning |
|---|---|
| `ModelUnavailable` | Not configured or not reachable, for example a closed SSH tunnel |
| `ModelTimeout` | No reply in time: embedder 30 s, reranker 60 s, LLM 120 s |
| `ModelQuotaExceeded` | HTTP 429, a usage limit. Happened with Gemini's free quota on 24 December 2026. An evaluation stops cleanly and can be continued |
| `ModelBadReply` | A reply that cannot be used, or a refused request |

All are `ModelError(model, address, cause)`. The message names the model, the place and the reason. It
never contains a key or a password from an address.

What happens next is decided by the caller, not here: each lane has its own fallback
([retrieval](retrieval.md#6-when-something-fails), [answering](answering.md#5-when-something-fails)).

**When are models checked?** On `GET /health` and before an evaluation run. The API does not wait for
them at the start, because exact numbers work without any model. The Gemini check only looks for a key;
it makes no call.

## 5. One model at a time (`process_lock.py`)

Each in-process model needs about 2 GB, and this laptop has 8 GB. `hold_model_lock()` takes a file lock
before the weights are loaded and keeps it until the process ends. A second process waits up to 30
minutes. Settings and practice: [runbook, section 9](../04_runbook.md#9-one-model-at-a-time).

## 6. Tests that pin this

`test_models.py` (interfaces, stand-ins) and `test_model_clients.py` (HTTP formats, errors, lock, no
secrets in messages). Gate 3 uses the real embedder.
