# LLD · Model gateway

The model gateway is the only part of the code that talks to a model. (The judge of the evaluation is an agent that
no code calls; see section 3.) Everything else sees a few small
interfaces, so a model can move from this laptop to a server with a graphics processor (GPU) by changing a
setting, with no change in the code. This low-level design (LLD) lists the interfaces, the
implementations, the format they use over the network, and the errors.

Code: `backend/src/us_rag/models/`. "In-process" means that the model runs inside our own Python program;
"HTTP" means that it runs in a separate server.

| File | Does |
|---|---|
| `base.py` | The interfaces and the errors |
| `factory.py` | Chooses the implementations from the settings: `build_models(settings) -> ModelSet` |
| `in_process_embedder.py`, `in_process_reranker.py` | The models in our own process |
| `http_embedder.py`, `http_reranker.py`, `openai_llm.py` | Clients of a model server |
| `model_server.py` | The sending code that these clients share. **Not a server** |
| `serve_models.py` | **Our own model server** (`make serve-models`) |
| `check_servers.py` | Checks the servers named in the settings with the real clients (`make models-check`) |
| `gemini_llm.py` | Google's Gemini |
| `process_lock.py` | One real model process at a time |
| `stand_in.py` | Small imitations for tests |

## 1. The picture

```text
 settings ─1─► factory ─2─► ModelSet
                             ├─ embedder ──► in-process bge-m3        or  HTTP server
                             ├─ reranker ──► in-process bge-reranker  or  HTTP, or none
                             ├─ llm ───────► HTTP server  or  Gemini, or none
                             └─ judge ─────► Gemini, or none (a second way, not the default)
 a stage ─3─► one of the four ─4─► result, or a ModelError
```

Arrows: 1 providers, addresses, names; 2 four objects, nothing loaded yet; 3 texts or a prompt; 4 vectors,
scores or a reply.

## 2. The interfaces (`base.py`)

| Role | Call | Gives |
|---|---|---|
| Embedder: text → vector | `embed(texts, *, sparse=False)` | One `Embedding(dense, sparse)` per text: 1,024 numbers and, if asked, word weights |
| Embedder, before a long build | `check_sparse()` | Nothing, or an error if this embedder gives no word weights |
| Reranker: how well does a passage answer? | `score(question, passages)` | One number per passage, higher is better |
| LLM (large language model) | `complete(prompt, *, system, max_tokens, temperature=0.0, json_mode=False)` | `LLMReply(text, model, prompt_tokens, completion_tokens, latency_ms, finish_reason)` |
| All | `health()` | `Health(name, address, ok, detail)` |

**Word weights** ("learned sparse vectors") say how much each word of a text matters. The model bge-m3
gives them beside the dense vector. The search version `learned_sparse` compares them.

Rules for each implementation:

- Creating it is cheap. A model is loaded, or a server contacted, only at first use.
- It raises only errors of the family below.
- It can be used by several threads, because the API answers in parallel.
- Too long a text is an error, never cut in silence.

An embedder also has an **identity**, for example `BAAI/bge-m3/in-process/2048/normalized` or
`BAAI/bge-m3/http/2048/normalized`. It is stored with each set of vectors. Vectors are only compared
within one identity. So a new way of running the embedder means a new chunk set.

## 3. The implementations

| Class | Selected by | Details |
|---|---|---|
| `InProcessEmbedder` | `EMBED_PROVIDER=in_process` (default) | Vectors and word weights |
| `HttpEmbedder` | `http` | `POST /v1/embeddings`, 32 texts at a time. Word weights too, if the server sends them |
| `InProcessReranker` | `RERANK_PROVIDER=in_process` | Question and passage up to 2,048 tokens together |
| `HttpReranker` | `http` | `POST /v1/rerank`; reads the reply formats of vLLM and TEI, two common model servers |
| `OpenAICompatibleLLM` | `LLM_PROVIDER=openai_compatible` | `POST /v1/chat/completions`. If the server refuses a separate system message or JSON mode, it asks again without it, at most twice per call. The change is recorded as `adjustments` in the reply and the trace |
| `GeminiLLM` | `LLM_PROVIDER=gemini` | One request, no repeat. **Sends filing text to Google** |
| Stand-ins | Tests only | Predictable replies without a model |

An address alone chooses the HTTP version; an address together with a contradicting provider is an error at the
start. **A Gemini key alone never makes Gemini the working LLM**, because that would send filing text to an
outside service without anybody choosing it.

**The judge** grades answers in the evaluation. It is a Claude Code agent, which works on files and not through this
gateway ([Testing and evaluation](testing_and_evaluation.md#7-the-judge-judgepy),
[ADR-0031](../adr/ADR-0031-claude-code-as-judge-and-question-writer.md)). The gateway still offers a judge, `GeminiLLM`,
as a second way. It is used only if a person writes `JUDGE=gemini`. The working LLM is meant to be Gemma on a server
of our own, so that writer and judge differ. Its size has not been chosen.

## 4. The clients and their format

`ModelServer` in `model_server.py` is the one place that sends HTTP requests to model servers. It accepts
an address with or without `/v1`, sends each request once, and puts replies back into the order of the
texts. If an entry is missing or appears twice, the whole reply is refused: a score on the wrong passage
would be worse than an error.

A client keeps its connection open between requests. It drops a connection that was idle for 4 seconds (`IDLE_LIMIT`), because
the servers hang up after 5, and a request must not meet a closing connection.

> **Good practice.** *Open a connection once and use it many times* (connection pooling, or keep-alive). Opening one takes several
> trips between the two machines before any work is done. Measured through our tunnel on 28 December 2026: 0.3 seconds for a request on
> an open connection, 0.9 on a new one. On one machine nobody notices the difference, so the fault shows only after deployment.
>
> In an interview: "My search got seven times slower when the embedder moved to a GPU server. The model was not the reason: each
> request opened a new connection. I found it by timing an empty request."

The format, as our own server speaks it:

```text
 POST /v1/embeddings  {"model", "input": [text, ...], "sparse": true}
   -> {"data": [{"index": 0, "embedding": [1024 numbers],
                 "sparse_embedding": {"indices": [5, 901], "values": [0.21, 0.07]}}, ...]}
 POST /v1/rerank      {"model", "query", "documents": [text, ...]}
   -> {"results": [{"index": 0, "relevance_score": 0.93}, ...]}
 GET  /v1/models      -> {"data": [{"id": name}, ...]}
```

This is the common OpenAI format for embeddings plus two fields of our own. `sparse` asks for word
weights; left out, it means no. `sparse_embedding` holds them: `values[i]` is the weight, above zero, of
the token (a piece of a word) with the number `indices[i]` in the model's vocabulary, counted from 0. A
token that is not listed weighs nothing.

**`check_sparse()`** sends one short text with `sparse` before a long build starts. A server that ignores
the field, as other server programs may, is found at once and named in the error.

## 5. Our own model server

`serve_models.py` offers the in-process embedder and reranker over HTTP, for a machine with a GPU.

```bash
make serve-models                              # both models on http://127.0.0.1:8001
make serve-models PORT=8002 MODELS=reranker    # or embedder, or both
```

```python
create_app(embedder, reranker, *, max_tokens=2048, count=count_tokens) -> FastAPI
```

```text
 laptop: clients ─1─► SSH tunnel, port 8001 ─2─► GPU machine: serve_models
                                                                 │ 3
                                                                 ▼
                                                       bge-m3, bge-reranker
```

Arrows: 1 `EMBED_URL` and `RERANK_URL`, the same address for both; 2 the request format above; 3 the same
in-process classes as on the laptop.

- It loads and tries the models **before** it listens. If one cannot be loaded, it ends with exit code 1.
- Model names, devices and limits come from the settings of the machine it runs on. It ignores the settings
  that choose a provider or an address. `US_RAG_EMBED_MAXLEN` must be the same on both machines, because
  it is part of the identity.
- **There is no login.** It listens on its own machine only, unless told otherwise, and is reached through
  an SSH tunnel (an encrypted connection that makes its port appear on the laptop).

| It answers | When |
|---|---|
| 400 | A text is longer than the limit, or the model gave something unusable |
| 404 | Another model name, or a model that is not served here. The caller would store the results under the wrong name |
| 503 | The model itself failed |

The body of an error is `{"error": {"message": "…"}}`. The steps for the GPU machine are in
[The GPU machine, step by step](../GPU/README.md); the laptop's side is in
[the runbook, "With a GPU machine"](../runbook.md#with-a-gpu-machine).

### The check of the servers

`check_servers.py` (`make models-check`) asks every server named in the settings to do what the system
needs, through `HttpEmbedder`, `HttpReranker` and `OpenAICompatibleLLM`. A pass therefore means that the
system itself can use the server. It loads no model and needs no database, so it runs on the GPU machine and
again on the laptop through the tunnel.

```python
check_all(settings, say=...) -> list[Result]      # Result(role, check, ok, detail)
longest_prompt(settings) -> int                    # about the most tokens one prompt can have
report(settings, results) -> str                   # a Markdown page; never a key
```

| Role | Checks |
|---|---|
| Embedder | answers; 1,024 numbers and word weights, related texts closer than unrelated ones; **a text over the limit is refused, not cut**; speed |
| Reranker | answers; the answering passage scores above an unrelated one; a passage as long as our longest chunk is scored; speed |
| LLM | answers and lists the model; writes; takes a system text; returns JSON; **takes a prompt as long as the agent's, whole**; speed |

- A role without a server (in-process, or switched off) is left out. With no server at all the command ends
  with exit code 2; with a failed check, 1.
- Every check runs, also after a failure, so one run shows all that is wrong.
- The long prompt is `longest_prompt`: twice the context budget, which is what the agent may show
  (`agent/loop.py`), turned from estimated into real tokens, plus 1,000 for the instructions. The check also
  fails if the server reports far fewer prompt tokens than were sent: some servers cut a long prompt without
  an error.
- A changed request (system text moved into the prompt, JSON mode dropped) is a pass and is named in the
  result.

## 6. Errors

| Error | Meaning |
|---|---|
| `ModelUnavailable` | Not configured or not reachable, for example a closed SSH tunnel |
| `ModelTimeout` | No reply in time: embedder 30 s, reranker 60 s, LLM 120 s |
| `ModelQuotaExceeded` | HTTP 429, a usage limit. Happened with Gemini's free quota on 24 December 2026. An evaluation stops cleanly and can be continued |
| `ModelBadReply` | A reply that cannot be used, or a refused request |

All are `ModelError(model, address, cause)`. The message names the model, the place and the reason. It
never contains a key or a password from an address.

What happens next is decided by the caller, not here: each lane has its own fallback
([Retrieval](retrieval.md#6-when-something-fails), [Answering](answering.md#5-when-something-fails)).

**When are models checked?** On `GET /health` and before an evaluation run. The API does not wait for them
at the start, because exact numbers work without any model. The Gemini check only looks for a key; it
makes no call.

## 7. One model at a time (`process_lock.py`)

Each in-process model needs about 2 GB, and this laptop has 8 GB. `hold_model_lock()` takes a file lock
before the weights are loaded and keeps it until the process ends. A second process waits up to 30
minutes. Settings and practice are in the
[runbook, "One model at a time"](../runbook.md#9-one-model-at-a-time).

## 8. Tests that pin this

| File | Pins |
|---|---|
| `test_models.py` | Interfaces, stand-ins, the choice of provider |
| `test_model_clients.py` | HTTP formats, errors, the lock, no secrets in messages |
| `test_serve_models.py` | Our clients against our server over a real local connection, with stand-in models: vectors, word weights, scores, refusals, and a chunk set built and searched over HTTP |

Gate 3 uses the real embedder.

## 9. Known limits

- **Tried with real models:** both in-process models, Gemini, and since 28 December 2026 the HTTP clients, our
  model server on the GPU server, and Gemma 3 12B behind vLLM. All 14 checks of `make models-check` pass through
  the tunnel. No index and no results row has been made with them yet.
- No LLM server has been connected.
- Gemini's free quota ended after about 21 calls on 24 December 2026.
- One request is sent once. A short failure of the network ends the question; nothing is repeated.
