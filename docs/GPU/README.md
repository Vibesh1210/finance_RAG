# The GPU machine: start the models, step by step

This page is written for the Claude Code session that works **on the GPU machine**, and for the owner who
reads along. A GPU is a graphics processor: the kind of chip that models need to run fast. Follow the steps
in order. Each step ends with "Done when", a result you can see. Do not go on before you have seen it.

**None of these commands has run on a GPU yet.** The parts were tested on a laptop with stand-in models. If a
command fails, read the error, fix the smallest thing that explains it, and write it into the report (step 9).

**The goal:** three models answer on this machine, on addresses that only this machine can reach.

| Model | What it does | Program | Address here |
|---|---|---|---|
| `BAAI/bge-m3`, the embedder | Turns a text into 1,024 numbers (a vector) and into word weights, so that texts can be searched by meaning and by words | Our own server, `make serve-models` | `127.0.0.1:8001` |
| `BAAI/bge-reranker-v2-m3`, the reranker | Reads a question and a passage together and gives one score: does this passage answer it? | The same server | `127.0.0.1:8001` |
| Gemma, the LLM (the model that writes text) | Rewrites questions, writes answers, plans the agent's steps | vLLM, a program that serves an LLM over HTTP | `127.0.0.1:8003` |

The database, the filings and the evaluation stay on the laptop. The laptop reaches the models through an
SSH tunnel: a private, encrypted line between two machines.

```text
 LAPTOP                                    GPU MACHINE
 database, filings, evaluation             models only

 our system ──► localhost:8001 ══ tunnel ══► 127.0.0.1:8001   embedder + reranker
            ──► localhost:8003 ══ tunnel ══► 127.0.0.1:8003   Gemma
```

*To remember:* **the data stays home, the models live on the GPU machine, and one tunnel joins them.**

**Contents:** 1 Rules · 2 Look at the machine · 3 Get the code · 4 Install · 5 Start the embedder and the
reranker · 6 Check them · 7 Start Gemma · 8 Check everything · 9 Write the report · 10 What the owner does
next · 11 What then happens on the laptop · 12 Restart, stop · 13 When something is wrong

---

## 1. Rules for this machine

1. **The models listen on `127.0.0.1` only.** Never start one with `--host 0.0.0.0`. Our model server has no
   login, so anyone who can reach its port can use it.
2. **No key or token goes into a file of this project, a log or the report.** The models of this page need none:
   Hugging Face, the site that hosts them, gives them out without an account. If the owner names a model that
   does need one, the owner logs in by hand (step 7.2). You never see the token.
3. **No `sudo`, no driver, no system package without the owner's yes.** If something is missing, say what and why.
4. **Stop only programs that you started.** The machine may be shared. If the GPU is already in use by
   someone else's program, report it and wait.
5. **Load no data here.** No database, no filings, no evaluation run. Those stay on the laptop.
6. **Do not push.** If a command of this page needs a fix in the code, commit it on a branch named
   `gpu/<topic>` and describe it in the report. The owner pushes.
7. **Do not weaken a check to make it pass.** A failed check is a finding. Report it.
8. **Use the versions that the project locks.** Do not upgrade a package of the project's environment.

Everything you create outside the project goes into one folder, `~/us_rag_gpu/`: the start scripts, the
logs, the report and the environment of vLLM.

---

## 2. Look at the machine

```bash
nvidia-smi --query-gpu=index,name,memory.total,memory.used,driver_version --format=csv
df -h "$HOME"
free -g
uname -sm
command -v git make curl tmux uv
```

What you need:

| What | Needed | If not |
|---|---|---|
| A GPU by NVIDIA that `nvidia-smi` shows | Yes | Stop and tell the owner |
| Free memory on the GPU | About 8 GB for the embedder and the reranker, plus Gemma (table in step 7.1) | Choose a smaller Gemma, or tell the owner |
| Free disk in the home folder | About 20 GB, plus the size of the Gemma model | Set `HF_HOME` to a larger disk (section 13), or tell the owner |
| Linux on `x86_64` | Yes | Tell the owner: the install steps differ |
| `git`, `make`, `curl` | Yes | Tell the owner (rule 3) |
| `tmux` | Useful: it keeps a program running after you log out | Use the `nohup` form in step 5 |
| `uv` | Installed in step 4 | |

Write down the GPU's name, its total memory and the driver version. They go into the report.

**Done when** you know the GPU's free memory and the free disk space, and nothing in the table says stop.

---

## 3. Get the code

```bash
git clone -b ui1/showcase-site https://github.com/Vibesh1210/finance_RAG "$HOME/finance_RAG"
cd "$HOME/finance_RAG"
git log --oneline -1
```

The work is on the branch `ui1/showcase-site` until it is merged into `main`. If the folder exists already,
run `git pull` in it instead. Run every later command from this folder.

**Done when** `ls` shows `Makefile`, `backend/` and `docs/`.

---

## 4. Install

`uv` is the tool that installs Python and the project's packages. It goes into your home folder and needs no
`sudo`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
```

Then the project's environment. `make sync` installs exactly the versions in `uv.lock`, among them PyTorch
(the library that runs the models) with CUDA (NVIDIA's software for running programs on its GPUs). It
downloads a few gigabytes.

```bash
make sync
uv run --no-sync python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

The second command must print `True`. If it prints `False`, PyTorch cannot see the GPU. The usual cause is a
driver that is too old for this PyTorch. Do not change the lock file and do not install a driver: report the
PyTorch version and the driver version to the owner.

> **Good practice.** *Install from a lock file.* A lock file names the exact version of every package. Without
> it, two machines install slightly different libraries, and the same text can get a slightly different
> vector on each. Then nobody can say whether a score changed because of the idea or because of the machine.
> In an interview: "the model server installs from the same lock file as the application, so a vector made
> on the GPU machine can be compared with one made on a laptop."

**Done when** the last command prints a version and `True`.

---

## 5. Start the embedder and the reranker

Both run in one program, our own model server. It loads the real models before it listens, and it refuses to
start if one of them cannot load.

Write the start script. A script makes a restart one command and records exactly what was started.

```bash
mkdir -p "$HOME/us_rag_gpu/logs"
cat > "$HOME/us_rag_gpu/start_models.sh" <<'EOF'
#!/usr/bin/env bash
# Embedder and reranker on 127.0.0.1:8001. From docs/GPU/README.md, step 5.
export PATH="$HOME/.local/bin:$PATH"
cd "$HOME/finance_RAG" || exit 1
export MODEL_LOCK=off
export US_RAG_EMBED_DEVICE=cuda US_RAG_EMBED_BATCH=32
export RERANK_DEVICE=cuda RERANK_BATCH=16
exec make serve-models
EOF
chmod +x "$HOME/us_rag_gpu/start_models.sh"
```

What the settings mean:

| Setting | Meaning |
|---|---|
| `US_RAG_EMBED_DEVICE=cuda`, `RERANK_DEVICE=cuda` | Run on the GPU. The default is the processor, which is far slower |
| `US_RAG_EMBED_BATCH=32`, `RERANK_BATCH=16` | How many texts go through the model at once. A larger batch is faster and needs more GPU memory. It does not change the results |
| `MODEL_LOCK=off` | The laptop allows one program at a time to hold a model, because it has 8 GB. This machine does not need that |

Do **not** set `US_RAG_EMBED_MAXLEN`. It is the longest text the embedder takes, 2,048 tokens by default (a
token is the unit a model reads, roughly three quarters of a word). It must be the same here and on the
laptop, and the default is the same on both.

If the machine has several GPUs, add `export CUDA_VISIBLE_DEVICES=0` to the script, so that this server uses
the first one and Gemma can have another.

Start it, so that it keeps running after you log out:

```bash
tmux new-session -d -s us_rag_models \
  "bash $HOME/us_rag_gpu/start_models.sh 2>&1 | tee -a $HOME/us_rag_gpu/logs/models.log"
```

Without `tmux`:

```bash
nohup bash "$HOME/us_rag_gpu/start_models.sh" >> "$HOME/us_rag_gpu/logs/models.log" 2>&1 &
```

The first start downloads both models, about 5 GB together. Wait until the server answers:

```bash
curl -s -m 2 --retry 150 --retry-delay 4 --retry-connrefused http://127.0.0.1:8001/v1/models
```

It prints the two model names. If it does not, read the log: `tail -40 "$HOME/us_rag_gpu/logs/models.log"`.
If the log says the GPU is out of memory, halve both batch sizes in the script and start again.

> **Good practice.** *A server without a login listens on the machine itself, and a tunnel carries it.*
> `127.0.0.1` means "this machine only": no other computer can connect. The laptop still reaches it, because
> an SSH tunnel logs in as a user and encrypts everything. Without this, a model server on a public address
> is free computing for anyone who finds the port. In an interview: "internal services bind to localhost;
> access goes through SSH, so we did not have to build a login for a development server."

**Done when** the `curl` command prints `BAAI/bge-m3` and `BAAI/bge-reranker-v2-m3`.

---

## 6. Check the embedder and the reranker

`make models-check` uses the same client code that the system on the laptop uses. This machine has no
settings file, so name the servers in front of the command:

```bash
EMBED_URL=http://127.0.0.1:8001 RERANK_URL=http://127.0.0.1:8001 make models-check
```

It runs eight checks and prints `pass` or `FAIL` for each:

| Check | What a pass proves |
|---|---|
| embedder: answers | The server is reached and serves this model |
| embedder: vectors and word weights | Each text gets 1,024 numbers and word weights, and two sentences about the same thing are closer than two unrelated ones |
| embedder: refuses a text that is too long | A text over the limit is refused, not cut |
| embedder: speed | Passages per second. It tells the laptop how long the index will take |
| reranker: answers | The server is reached and serves this model |
| reranker: ranks the answering passage first | The passage that answers scores higher than an unrelated one |
| reranker: reads our longest chunk | A passage of 1,634 tokens, our longest, is scored and not refused |
| reranker: speed | Passages per second |

> **Good practice.** *Refuse, never cut.* A model reads only so many tokens. Many servers quietly drop the
> rest of a text that is too long. The stored vector then stands for the first part only, nothing fails, and
> search is silently worse for exactly the long passages. Our server refuses such a text, and this check
> proves it. In an interview: "silent truncation is the failure I test for first, because it produces wrong
> vectors without any error."

**Done when** it prints `All 8 checks passed.`

---

## 7. Start Gemma

### 7.1 Choose the size

Look at the free memory now, with the first server running: `nvidia-smi`. Choose the first row that fits.

| Free GPU memory now | Model | Memory it needs, without the running requests | Download |
|---|---|---|---|
| 78 GB or more | `google/gemma-4-31B-it` | about 70 GB | 63 GB |
| 64 to 78 GB | `google/gemma-4-26B-A4B-it` | about 58 GB | 52 GB |
| 32 to 64 GB | `google/gemma-4-12B-it` | about 27 GB | 24 GB |
| 14 to 32 GB | `google/gemma-4-12B-it-qat-w4a16-ct` | about 10 GB | 10 GB |
| under 14 GB | none of these | | See 7.5, and ask the owner |

The figures come from Google's page and from the file sizes on Hugging Face, read on 28 December 2026. For
the fourth row Google states no figure, so the size of the files stands there.

The fourth row suits a card with 24 GB. It is **quantised**: most of its numbers are stored with 4 bits instead of
16, so it needs less than half the memory. Google trained this copy for the coarser numbers and made it for vLLM. It
is still a different model from the full one, so the report must say "quantised (w4a16)".

The owner can name another model that vLLM can serve. Whatever runs, its exact name goes into the report: a
score means nothing without the name of the model that produced it.

### 7.2 Only if the model needs a login

Gemma 4 does not: its licence is Apache 2.0, and it can be downloaded without an account. Go on with 7.3.

Some models, Gemma 3 among them, have a licence that has to be accepted once. Only the owner can do that. Ask
the owner to:

1. open the model's page on Hugging Face and accept the licence;
2. create an access token of the kind "read" in the account's settings;
3. log in **in their own terminal on this machine**:

```bash
uvx --from huggingface_hub hf auth login
```

Check it without showing the token:

```bash
uvx --from huggingface_hub hf auth whoami
```

It prints the account's name. On an older version of that tool the commands are `huggingface-cli login`
and `huggingface-cli whoami`.

### 7.3 Install vLLM in an environment of its own

```bash
uv venv "$HOME/us_rag_gpu/vllm-env" --python 3.12
uv pip install --python "$HOME/us_rag_gpu/vllm-env/bin/python" vllm
"$HOME/us_rag_gpu/vllm-env/bin/vllm" --version
```

Do **not** install vLLM into the project's environment. Write the version into the report. Gemma 4 needs a recent
vLLM. On 28 December 2026 the newest was 0.36.0; if the machine offers a much older one, or vLLM says that
it does not know the model, install the newest into this environment.

> **Good practice.** *One environment for each server.* vLLM brings its own version of PyTorch. Installed
> into the project's environment, it would replace the locked one, and the embedder could start to give
> slightly different vectors than the ones already stored. Two environments cost a few gigabytes of disk and
> remove that risk. In an interview: "each model server has its own pinned environment, so upgrading the LLM
> server cannot change the embeddings."

### 7.4 Start it

vLLM takes a fixed share of the GPU's memory when it starts. Our first server already holds a part, so tell
vLLM how much it may take:

```text
share = (total GPU memory - 8 GB) / total GPU memory, rounded down to two decimals

  24 GB card:  (24 - 8) / 24 = 0.66
  48 GB card:  (48 - 8) / 48 = 0.83
  80 GB card:  (80 - 8) / 80 = 0.90
```

If Gemma has a GPU of its own, use 0.90.

Write the script. This one is for the fourth row on a card with 24 GB. Put in your model, a short name for it, and
your share:

```bash
cat > "$HOME/us_rag_gpu/start_llm.sh" <<'EOF'
#!/usr/bin/env bash
# Gemma on 127.0.0.1:8003. From docs/GPU/README.md, step 7.4.
exec "$HOME/us_rag_gpu/vllm-env/bin/vllm" serve google/gemma-4-12B-it-qat-w4a16-ct \
  --host 127.0.0.1 --port 8003 \
  --served-model-name gemma-4-12b-4bit \
  --reasoning-parser gemma4 \
  --max-model-len 16384 \
  --gpu-memory-utilization 0.66
EOF
chmod +x "$HOME/us_rag_gpu/start_llm.sh"
```

| Option | Meaning |
|---|---|
| `--host 127.0.0.1` | This machine only (rule 1) |
| `--port 8003` | The port the runbook reserves for the LLM. If it is taken, choose another and say so in the report: the owner's tunnel command changes with it |
| `--served-model-name` | The name the laptop will use as `LLM_MODEL`. Keep it short, and keep the size in it, and "4bit" if it is quantised |
| `--reasoning-parser gemma4` | Gemma 4 can think before it answers. By its page, the 12B and larger ones put an empty thinking block before the answer even when thinking is off. This option takes the block out. Left in, it would stand in front of our JSON and break it. Leave the option out for a model that is not a Gemma 4 |
| `--max-model-len 16384` | The longest prompt plus answer, in tokens. Our agent can send about 11,000 tokens and the answer may take 1,024. A smaller value fails the check in step 8. A larger one costs GPU memory |
| `--gpu-memory-utilization` | The share from above |

Options of vLLM change between versions. If one is refused, read `vllm serve --help` and use the option that
has this meaning.

```bash
tmux new-session -d -s us_rag_llm \
  "bash $HOME/us_rag_gpu/start_llm.sh 2>&1 | tee -a $HOME/us_rag_gpu/logs/llm.log"
```

Without `tmux`, use `nohup` as in step 5, with `llm.log`. The first start downloads the model, which can take
a long time. Wait until it answers:

```bash
curl -s -m 2 --retry 450 --retry-delay 4 --retry-connrefused http://127.0.0.1:8003/v1/models
```

It prints the short name you chose. If it never does: `tail -60 "$HOME/us_rag_gpu/logs/llm.log"`.

> **Good practice.** *Give every model a memory budget.* Two servers on one GPU do not share politely: the
> second one to start takes what it is told to take, or fails. Decide the split before starting (here: 8 GB
> for search models, the rest for the LLM) and write it into the start script. Without a budget, the system
> works until the day a restart happens in the other order. In an interview: "we set explicit GPU memory
> shares per server, so start order does not decide who gets the memory."

**Done when** the `curl` command prints your model's short name.

### 7.5 If nothing fits, or vLLM cannot be installed

Ask the owner before you take this path, because it changes what is measured. Ollama is a program that serves
small and quantised models with an OpenAI-style address (`http://127.0.0.1:11434`). Its installer needs
`sudo` (rule 3). Two things matter if it is used:

- its default context is short and it **cuts a long prompt without an error**. Start it with a context of at
  least 16,384 tokens. The check in step 8 catches a cut prompt;
- the report must say "quantised", with the model's exact tag.

---

## 8. Check everything

Run all fourteen checks and write the result to a file. Use your model's short name:

```bash
EMBED_URL=http://127.0.0.1:8001 RERANK_URL=http://127.0.0.1:8001 \
LLM_URL=http://127.0.0.1:8003 LLM_MODEL=gemma-4-12b-4bit \
make models-check REPORT="$HOME/us_rag_gpu/server_report.md"
```

The six checks of the LLM:

| Check | What a pass proves |
|---|---|
| answers and lists the model | The server is reached and lists exactly the name in `LLM_MODEL` |
| writes | It returns text |
| takes a system text | Instructions that stand before the question are accepted. If the result says "our client had to change the request", that is fine: the client put them into the prompt |
| returns JSON | It can answer in JSON, the form our router and agent read |
| takes a prompt as long as the agent's | A prompt of about 11,000 tokens is read **whole**. It fails if the server refuses it, and also if the server counts far fewer tokens than were sent |
| speed | Tokens per second |

Then make sure nothing listens to the outside:

```bash
ss -ltnp | grep -E ':(8001|8003) '
```

Both lines must show `127.0.0.1`. A line with `0.0.0.0` or `*` breaks rule 1: stop that server and fix its
start script.

> **Good practice.** *Check the contract with the real client, at both ends.* These checks do not ask "does
> the server reply?" but "can our own code use it?". The laptop runs the same checks again through the
> tunnel. If they pass here and fail there, the fault is in the tunnel or the laptop's settings, not in the
> models. Without this, a broken setup shows itself hours later as strange scores. In an interview: "one
> contract check runs on the server and again from the client side, so a failure tells me which half to
> look at."

**Done when** it prints `All 14 checks passed.` and both ports listen on `127.0.0.1`.

---

## 9. Write the report

The file `~/us_rag_gpu/server_report.md` now holds the check results. Add this section at its end, with the
real values. It is what the session on the laptop needs to continue, and what makes later scores repeatable.

```text
## The machine and what runs on it

- GPU: <name>, <total memory> GB, driver <version>
- Project: branch <name>, commit <short hash>
- PyTorch: <version>, CUDA available: True
- Embedder and reranker: started with ~/us_rag_gpu/start_models.sh
  batches: embedder <n>, reranker <n>
- LLM: <full model name>, served as <short name>
  precision: full | quantised (<tag>)
  server: vLLM <version>, context <n> tokens, memory share <n>
- GPU memory in use after both started: <n> of <n> GB
- Ports: embedder and reranker 8001, LLM 8003
- Problems and what fixed them: <none | list>
- Changes to the code: <none | branch gpu/<topic>, commit, what and why>
```

Then show the whole report to the owner. Write no token and no password into it.

> **Good practice.** *Record the machine with the result.* The same question can get a different answer from
> a 12-billion and a 31-billion-parameter model, and from a full and a quantised copy of the same model. A
> score without the model's exact name, size, precision and server cannot be repeated or compared. In an
> interview: "every evaluation run stores the model identity and the code version next to the score."

**Done when** the owner has the report.

---

## 10. What the owner does next

1. **Open the tunnel** on the laptop and leave that terminal open. It makes the two ports of this machine
   appear on the laptop under the same numbers:

   ```bash
   ssh -N -L 8001:localhost:8001 -L 8003:localhost:8003 <user>@<gpu-server>
   ```

   Port 8000 is left alone, because the laptop's own API uses it.

2. **Start Docker Desktop** on the laptop. The database runs in it.

3. **Put four lines into `.env.dev`** on the laptop, with the short name from the report:

   ```text
   EMBED_URL=http://localhost:8001
   RERANK_URL=http://localhost:8001
   LLM_URL=http://localhost:8003
   LLM_MODEL=gemma-4-12b-4bit
   ```

   A URL alone selects the server. If the file has a line `EMBED_PROVIDER=`, `RERANK_PROVIDER=` or
   `LLM_PROVIDER=` with another value, remove that line, or the system stops with a message that says so.

4. **Give the report to the Claude Code session on the laptop** and say that the tunnel is open.

---

## 11. What then happens on the laptop

The session on the laptop does this. It is listed here so that the whole path is in one place.

| # | What | Command | Needs |
|---|---|---|---|
| 1 | The same fourteen checks, now through the tunnel | `make models-check` | Tunnel |
| 2 | Build the search index again with this embedder, with word weights | `make index SET=standard SPARSE=1` | Embedder, database |
| 3 | Freeze and check the larger question set | [Runbook, section 6](../runbook.md#6-evaluation) | Database |
| 4 | Search experiments: chunk sizes, reranker, both searches together, settings | [EV1, step 2](../plans/EV1_evaluation_experiments.md#step-2-search-experiments) | Embedder, reranker |
| 5 | Answer experiments, graded by a Claude Code agent | [EV1, step 3](../plans/EV1_evaluation_experiments.md#step-3-answer-experiments) | Gemma |

> **Good practice.** *A new embedder means a new index.* Vectors made by two different setups cannot be
> compared: the same sentence lands in a different place. So the system names every stored set of vectors
> after the embedder that made it, builds the new set beside the old one, and refuses to search a set with
> another embedder. Without that, search would quietly mix two spaces and return nonsense with good-looking
> scores. In an interview: "the index is versioned by embedder identity; switching models builds a new index
> instead of overwriting the old one."

How the clients and the server fit together is described in the
[model gateway](../lld/model_gateway.md). Where the project stands is in the [status](../status.md).

---

## 12. Restart, stop

After a reboot nothing runs. The models are on disk already, so a start takes a minute or two.

```bash
tmux new-session -d -s us_rag_models \
  "bash $HOME/us_rag_gpu/start_models.sh 2>&1 | tee -a $HOME/us_rag_gpu/logs/models.log"
tmux new-session -d -s us_rag_llm \
  "bash $HOME/us_rag_gpu/start_llm.sh 2>&1 | tee -a $HOME/us_rag_gpu/logs/llm.log"
```

Start them in this order, then run step 8 again.

| To | Command |
|---|---|
| See what runs | `tmux ls` and `nvidia-smi` |
| Read a log | `tail -40 "$HOME/us_rag_gpu/logs/models.log"`, or `llm.log` |
| Stop Gemma | `tmux kill-session -t us_rag_llm` |
| Stop the embedder and the reranker | `tmux kill-session -t us_rag_models` |
| Update the code | Stop both, `git pull`, `make sync`, start both, step 8 |

Stopping the embedder while the laptop builds an index stops that build. It can be started again and goes
on where it stopped.

---

## 13. When something is wrong

| What you see | Likely cause | What to do |
|---|---|---|
| `torch.cuda.is_available()` prints `False` | The driver is too old for this PyTorch, or the machine has no NVIDIA GPU | Report both versions to the owner. Do not change the lock file |
| The log says `CUDA out of memory` at the start of the first server | Another program holds the GPU | `nvidia-smi` shows it. Rule 4 |
| `CUDA out of memory` during the speed check | The batch is too large for this card | Halve `US_RAG_EMBED_BATCH` and `RERANK_BATCH`, start again |
| vLLM stops with a message about memory | The share is too large, or the model too big | Lower `--gpu-memory-utilization`, or take the next smaller model |
| vLLM says the context does not fit into memory | Too little memory is left for 16,384 tokens | Take the next smaller model. Do not lower the context under 13,000 |
| The download of the LLM fails with 401 or 403 | This model needs a licence and a login. Gemma 4 does not: check the name first | Step 7.2 |
| `models-check`: `writes` or `returns JSON` fails, and the text is empty or starts with `<\|channel>` | The thinking block of Gemma 4 is not handled | Start with `--reasoning-parser gemma4`. If it is there and the text is empty, start without it. Say in the report which one worked |
| `No space left on device` | The home folder is small | Stop, put `export HF_HOME=/path/on/a/larger/disk` into both start scripts, start again |
| `models-check`: `cannot connect` | The server is not running, or still loading | Read its log. Wait for the `curl` of step 5 or 7.4 |
| `models-check`: `this server serves X, not Y` | The model name in the request differs from the one served | For the LLM: `LLM_MODEL` must be the short name. For the others: do not set `EMBED_MODEL` or `RERANK_MODEL` |
| `refuses a text that is too long` fails | `US_RAG_EMBED_MAXLEN` was set here to another value | Remove it from the script and start again |
| `takes a prompt as long as the agent's` fails | The context of the LLM server is too short, or the server cuts prompts | Start it with `--max-model-len 16384` |
| `address already in use` | The port is taken | Another port in the start script. Say so in the report |
| On the laptop: checks pass here, fail there | The tunnel is closed, or `.env.dev` names another port | Step 10 |
| On the laptop: the tunnel opens, but a request ends with `connection reset` | The command names the machine (`-L 8001:<gpu-server>:8001`). The models listen only on that machine's own `localhost` | Log in **to** the GPU machine and write `localhost`: `-L 8001:localhost:8001`. If it is reached through another machine: `ssh -N -J <user>@<first-machine> <user>@<gpu-server> -L 8001:localhost:8001 -L 8003:localhost:8003` |
| On the laptop: `bind: Address already in use` | Another program holds the port. VS Code forwards ports by itself while it is connected to the server | `lsof -nP -iTCP:8001 -sTCP:LISTEN` names the program. Use VS Code's port, or take another number on the left: `-L 39001:localhost:8001`, and the same number in `.env.dev` |
