# How the models of a RAG system are chosen

**RAG** means retrieval-augmented generation: a program searches a set of documents, and a language model
writes an answer from the short pieces of text, the **passages** or **chunks**, that the search found.

Most such systems use three models. This note explains how each one works, which families exist, and how to
choose. It ends with interview questions and full answers.

The worked examples use made-up figures. Facts about named models come from their publishers' pages, read on
**28 December 2026**; the sources are listed near the end. This field changes within months, so read the page
again before you decide.

## Three models, three jobs

> **Picture to remember.** The embedder works twice. It is the same model both times.
>
> ```text
> ONCE, when the documents are indexed
>
>   documents ──► chunks ──► 1 EMBEDDER ──► a vector for each ──► store
>                                                                   │
> FOR EVERY QUESTION                                                │
>                                                                   ▼
>   question ──────────────► 1 EMBEDDER ──► one vector ────────► search
>                                                                   │
>                                                          50 chunks│
>                                                                   ▼
>   answer ◄─── 3 LLM ◄─── the best 8 chunks ◄─────────────── 2 RERANKER
> ```

| Model | Its job | Reads | Gives |
|---|---|---|---|
| **1 Embedder** | makes texts comparable | one text at a time | a list of numbers, the **vector** |
| **2 Reranker** | puts the finds in a better order | the question and one chunk together | one score |
| **3 LLM**, large language model | writes the answer | the question and the best chunks | text |

Think of a library. The embedder gives every book its place on the shelves. The reranker is the librarian who opens
the 50 books you were handed and sorts them. The LLM reads the best eight and writes your answer.

The three are chosen separately. They need not come from one publisher.

> **Good practice.** *Every stage can only lose, never add.* The reranker cannot bring back a chunk that the search
> missed, and the LLM cannot use a chunk that the reranker dropped. So look at the stages from left to right when an answer is wrong.
>
> In an interview: "I check the search before I blame the LLM."

---

## The embedder: from text to vector

An **embedder** turns a text into a fixed number of numbers. That list is its **vector**, also called an
**embedding**. Texts with a similar meaning get vectors that point in a similar direction.

> **Picture to remember.** Many token vectors go in, one text vector comes out.
>
> ```text
> "Sales rose"  ──►  Sales │ rose        1  cut into tokens
>                      │      │
>                      ▼      ▼
>                   ┌────────────┐
>                   │   model    │       2  each token reads the others
>                   └──┬──────┬──┘
>                      ▼      ▼
>                     ██     ██          3  one vector for each token
>                      │      │
>                      └──┬───┘
>                         ▼
>                       ████             4  POOLING: one for the text
> ```

A **token** is a word or a piece of a word. **Pooling** is step 4: it makes one vector out of many. There are
three usual ways, and the model's page says which one it was trained with:

| Pooling | The text's vector is | Seen in |
|---|---|---|
| **Mean** | the average of all token vectors | MiniLM, E5, Nomic |
| **CLS** | the vector of a special first token | BGE, GTE, Arctic |
| **Last token** | the vector of the final token | Qwen3-Embedding, Jina v5 |

The wrong pooling gives no error, only worse results.

**Why it is called a bi-encoder.** "Bi" means two: question and chunk go through the model **separately** and
meet only afterwards, when their vectors are compared. That is why every chunk can be prepared in advance.

### How it learns

It sees pairs that belong together, such as a question and the text that answers it. The training pulls their
vectors together and pushes others apart. This is **contrastive learning**.

> **Picture to remember.** Three pairs in one batch. Only the diagonal belongs together.
>
> ```text
>                 passage A    passage B    passage C
>              ┌────────────┬────────────┬────────────┐
>  question A  │  CLOSER    │   apart    │   apart    │
>              ├────────────┼────────────┼────────────┤
>  question B  │   apart    │  CLOSER    │   apart    │
>              ├────────────┼────────────┼────────────┤
>  question C  │   apart    │   apart    │  CLOSER    │
>              └────────────┴────────────┴────────────┘
> ```

- **In-batch negatives** are the answers to the other questions. They come for free, so large batches help.
- **Hard negatives** are wrong passages that look right. For "sales in 2024", a passage about sales in 2023 is one.
  They teach the fine differences.

### Two ways to build one

**Parameters** are the learned numbers inside a model. More of them need more memory and time.

| | From an encoder | From an LLM |
|---|---|---|
| **Starts as** | a model made for reading, such as **BERT** or **XLM-RoBERTa**, its relative for 100 languages | a model made for writing, such as Qwen3 |
| **A word sees** | the words on both sides | mostly the words before it |
| **Parameters** | 20 to 600 million | 600 million to 8 billion |
| **Good at** | speed, low memory | long input, instructions |
| **Examples** | MiniLM, E5, BGE, GTE, Arctic | Qwen3-Embedding, Jina v5 |

---

## Three kinds of output

> **Picture to remember.** One text, three ways to describe it.
>
> ```text
>                      ┌─► DENSE         ████████           one vector
>                      │                 meaning
>                      │
> "net sales fell" ────┼─► SPARSE        net 0.4 sales 0.9  a weight for
>                      │                 fell 0.7           each word
>                      │
>                      └─► MULTI-VECTOR  ████  ████  ████   one vector for
>                                        net   sales fell   each token
> ```

| Output | Finds | Weak at | Cost |
|---|---|---|---|
| **Dense** | other words, same meaning: "revenue" for "sales" | rare names, codes, exact numbers | small and fast |
| **Learned sparse** | the exact word, weighted by how much it matters | the same meaning in new words | an index for words |
| **Multi-vector** | fine matches, word by word | storage | a vector for each token |

- **BM25**, the older word search, uses a counting formula and no model. **SPLADE** is a learned sparse model that also adds
  related words.
- **ColBERT** made multi-vector search known. For each token of the question it takes the best match in the passage and adds
  these up: **late interaction**.
- **Hybrid search** runs dense and word search side by side and joins the lists. The two fail on different questions.

> **Good practice.** *Keep BM25 as the baseline.* The authors of the BEIR comparison of search methods call it a robust
> baseline: it needs no training and no GPU. If a new embedder does not beat it on your questions, you have learned something cheaply.
>
> In an interview: "I compare every embedder with plain BM25 first, and I usually run both together."

---

## Comparing and storing vectors

**Cosine similarity** compares directions: 1 means the same direction, 0 means unrelated. The **dot product** multiplies
the numbers in pairs and adds them up, so long vectors score higher. **Normalising** divides a vector by its length, so that its
length becomes 1. After that, dot product and cosine give the same result.

> **Worked example.** Two vectors with two numbers each: a = (3, 4) and b = (4, 3). Both have length 5.
>
> - **Dot product:** 3 × 4 + 4 × 3 = **24**.
> - **Cosine:** 24 ÷ (5 × 5) = **0.96**.
> - **Normalised first:** (0.6, 0.8) and (0.8, 0.6). Dot product: 0.48 + 0.48 = **0.96**, the same as the cosine.

A similarity of 0.8 has no fixed meaning. One model gives 0.8 to unrelated texts, another hardly ever reaches it.
Compare scores only within one model.

### How many numbers

The **dimension** is how many numbers a vector has, often 384 to 4,096. More can hold finer differences, but
memory and search time grow with it, and the gain gets smaller.

**Matryoshka** vectors are named after the Russian dolls. The model is trained so that the first part of the vector
works by itself. You keep the first 256 of 1,024 numbers, normalise again, and lose a little quality. With a model that
was not trained this way, cutting loses much more.

**Quantisation** stores each number with fewer bits. Full numbers take 32 bits, which is 4 bytes.

> **Worked example.** One million chunks, 1,024 numbers each.
>
> | Kept as | Bytes for each vector | One million vectors | Smaller by |
> |---|---|---|---|
> | full numbers, 32 bits | 1,024 × 4 = 4,096 | 4.1 GB | |
> | half precision, 16 bits | 1,024 × 2 = 2,048 | 2.0 GB | 2 times |
> | **int8**, 8 bits | 1,024 | 1.0 GB | 4 times |
> | **binary**, 1 bit | 1,024 ÷ 8 = 128 | 0.13 GB | 32 times |
>
> The search index, the texts and the details of each chunk come on top.

Check the limits of your database as well. The index of pgvector, the vector extension of PostgreSQL, takes up to 2,000
dimensions with full numbers and 4,000 in half precision.

> **Good practice.** *Search small, then rescore.* Find 100 candidates with binary vectors, then sort those 100 again with more
> exact ones. This is called **rescoring**. Without it, the small vectors decide the final order, and that is where they are weakest.
>
> In an interview: "Quantised vectors for the first search, exact vectors for the last few. I check recall before and after."

---

## Four traps that give no error

All four make the search worse, and no message appears.

> **Picture to remember.** Silent cutting.
>
> ```text
> chunk of 900 tokens   ██████████████████████████████████████████████
> the model reads 512   ██████████████████████████┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄
>                                                 └── never searched ──┘
> ```

1. **Text longer than the input.** Every model has a longest input. Many programs cut the rest without a word. Count
   tokens with the model's own tokenizer, and treat a text that is too long as an error.
2. **A missing prefix.** Some models want a few words before the text. E5 wants `query:` before a question and
   `passage:` before a passage. Nomic wants `search_query:` and `search_document:`. Others, such as Qwen3-Embedding,
   take an instruction before the question. `bge-m3` needs nothing.
3. **No normalising.** A dot product then favours long vectors. Vectors shortened the Matryoshka way must be
   normalised again.
4. **Mixed models.** Vectors of two models cannot be compared, even if both have 1,024 numbers. Each model draws a map of
   its own.

**So a new embedder means computing every vector again**, and all the questions must switch at the same moment. The same holds
when you change the prefix, the pooling or the chunks. There are rare exceptions: Voyage states that the vectors of
its `voyage-4` models fit together.

> **Good practice.** *Store the model's name and version beside each vector.* Then code can refuse to compare two kinds. When you
> change the model, build the new set next to the old one, compare both on the same questions, and switch only then.
>
> In an interview: "A new embedder is a data migration, not a change of a setting."

---

## Families of embedders

**Open weights** means that you may download the model and run it yourself. Always read the licence: MIT and Apache 2.0 allow
business use, CC BY-NC does not.

| Family, publisher | Typical model | Dimensions | Longest input, tokens | Licence |
|---|---|---|---|---|
| **Sentence-Transformers**, an open library | `all-MiniLM-L6-v2` | 384 | 256 | Apache 2.0 |
| | `all-mpnet-base-v2` | 768 | 384 | Apache 2.0 |
| **E5**, Microsoft | `e5-large-v2` | 1,024 | 512 | MIT |
| **BGE**, BAAI | `bge-m3` | 1,024 | 8,192 | MIT |
| **GTE**, Alibaba | `gte-modernbert-base` | 768 | 8,192 | Apache 2.0 |
| **Nomic Embed**, Nomic AI | `nomic-embed-text-v2-moe` | 768 | 512 | Apache 2.0 |
| **Jina**, Jina AI | `jina-embeddings-v5-text-small` | 1,024 | 32,768 | CC BY-NC 4.0 |
| **Arctic Embed**, Snowflake | `arctic-embed-l-v2.0` | 1,024 | 8,192 | Apache 2.0 |
| **Qwen3-Embedding**, Alibaba | 0.6B, 4B and 8B | 1,024, 2,560, 4,096 | 32,000 | Apache 2.0 |
| **EmbeddingGemma**, Google | `embeddinggemma-2` | 768 | 8,192 | Apache 2.0 |

What each is known for:

| Family | Known for |
|---|---|
| **Sentence-Transformers** | The library that made text vectors easy to use. MiniLM has only 23 million parameters: the usual first try, fast on a laptop. Its page says it was trained on more than 1 billion pairs |
| **E5** | Learning from a very large set of pairs collected from the web. The prefixes. One of the first embedders built on an LLM, `e5-mistral-7b-instruct` |
| **BGE** | A large family with rerankers to match. `bge-m3` gives dense, sparse and multi-vector output at once |
| **GTE** | Small modern encoders with a long input. The authors of Qwen3-Embedding name GTE-Qwen as its predecessor |
| **Nomic Embed** | Weights, code and training data are all public. Version 2 is a mixture of experts, explained in the LLM part. The older version 1.5 reads 8,192 tokens |
| **Jina** | Long input; separate modes for search, matching and classifying. The newest, v5.1, also reads images, video and sound. Business use needs a paid licence |
| **Arctic Embed** | Search only, with vectors that can be made very small. Built on the same base as `bge-m3` |
| **Qwen3-Embedding** | LLM-based, three sizes, takes an instruction, lets you choose the vector's length |
| **EmbeddingGemma** | Small enough for a phone. Version 2 also reads images, video and sound. Its page warns against 16-bit `float16` numbers: the results get worse without an error |

**Paid services.** You send text and get vectors back. Nothing to host, but the text leaves your machines and the provider can retire the model.

| Provider | Model | Dimensions | Longest input, tokens | Known for |
|---|---|---|---|---|
| **OpenAI** | `text-embedding-3-large` | 3,072, can be shortened | 8,192 | Widely used. The small one has 1,536 |
| **Cohere** | `embed-v5.0-pro` | 2,048, or 256 to 1,536 | 128,000 | Text, images and mixed PDF pages |
| **Voyage**, part of MongoDB | `voyage-4-large` | 1,024, or 256 to 2,048 | 32,000 | Models for one field: finance, law, code |
| **Google** | `gemini-embedding-2` | 3,072, or fewer | 8,192 | Text, images, video and sound |

Anthropic offers no embedder of its own; its documentation points to Voyage.

---

## The family tree of bge-m3

**BGE** stands for BAAI General Embedding. **BAAI** is the Beijing Academy of Artificial Intelligence, a research institute.

> **Picture to remember.** The family tree of bge-m3.
>
> ```text
>  XLM-RoBERTa large          Meta's encoder: 100 languages, 512 tokens
>          │
>          │  BAAI stretches the input to 8,192 tokens
>          ▼
>  bge-m3-retromae ───────────────► arctic-embed-l-v2.0   (Snowflake)
>          │
>          │  contrastive training on pairs, then on all three outputs
>          ▼
>       bge-m3 ───────────────────► bge-reranker-v2-m3    (a reranker)
> ```

The three M's:

- **Multi-Functionality:** dense, sparse and multi-vector output from one run.
- **Multi-Linguality:** more than 100 languages.
- **Multi-Granularity:** from a sentence to a document of 8,192 tokens.

It has about 568 million parameters and makes its dense vector by CLS pooling. All three outputs were trained together, and they taught each
other: the combined score of the three served as the teacher of each one. The paper calls this **self-knowledge distillation**.

Its relatives in the BGE family:

| Model | What is different |
|---|---|
| `bge-large-en-v1.5` | older, English only, reads 512 tokens, dense output only |
| `bge-multilingual-gemma2` | built on an LLM: 9 billion parameters, 3,584 dimensions |
| `bge-reranker-v2-m3` | not an embedder: it scores a question and a passage together |

BAAI's page for `bge-m3` recommends hybrid search followed by a reranker.

---

## Rankings, special models and fine-tuning

**MTEB**, the Massive Text Embedding Benchmark, is the best-known public ranking of embedders. **MMTEB** adds many more
languages. It cannot tell you which one is best for you:

- **The average mixes tasks.** For RAG, look at retrieval only. MTEB's authors found no method that wins on all tasks.
- **Your texts are different.** FinMTEB, a study of financial texts, found that general results say little about financial ones.
- **The test is public.** A model may have seen its texts in training.
- **The rank hides the price:** size, speed, longest input, licence.

> **Good practice.** *A ranking makes the shortlist, your own questions make the decision.* Take two or three candidates that fit your
> limits, embed the same chunks with each, and compare recall@k on about 100 questions of your own.
>
> In an interview: "The leaderboard tells me what to test, not what to use."

**Models for one field.** In finance, "interest" is money. FinMTEB found that models adapted to finance did better than the general models
they came from; its authors had built one themselves. Two examples: `voyage-finance-2`, a paid service, and
`FinLang/finance-embeddings-investopedia`, an open model for research only that reads 512 tokens. **FinBERT** is not a search model: it is used to
judge whether a financial text sounds positive or negative.

**Fine-tuning** trains a finished model a little further on your own pairs. First try better chunks, hybrid search and a reranker. It is worth it when:

1. the search misses because of **meaning**, and you have measured that;
2. you have some thousand good pairs, hard negatives, and separate test questions;
3. you accept that every vector must be computed again, after each round.

---

## The reranker: a second, closer look

> **Picture to remember.** Four ways to compare a question with a passage.
>
> ```text
> 1  BI-ENCODER               2  LATE INTERACTION
>    the embedder                ColBERT
>
>  question   passage          question    passage
>     │          │                │           │
>  ┌──▼──┐    ┌──▼──┐          ┌──▼──┐     ┌──▼──┐
>  │model│    │model│          │model│     │model│
>  └──┬──┘    └──┬──┘          └──┬──┘     └──┬──┘
>     █ ─ cosine ─ █             ███ ─ match ─ █████
>
>  meet at the end             meet word by word, at the end
>
>
> 3  CROSS-ENCODER            4  LLM AS RANKER
>    the reranker
>
>  question + passage         question + many passages
>          │                            │
>     ┌────▼────┐                 ┌─────▼─────┐
>     │  model  │                 │    LLM    │
>     └────┬────┘                 └─────┬─────┘
>          ▼                            ▼
>      one score                  "order: 3, 1, 2"
>
>  meet at the start          meet at the start, all together
> ```

| | Passages prepared in advance? | Accuracy | Cost per question | Used for |
|---|---|---|---|---|
| **1 Bi-encoder** | yes | good | very low | searching everything |
| **2 Late interaction** | yes, with much storage | better | low to medium | searching, or reranking |
| **3 Cross-encoder** | no | better still, as a rule | one model run for each pair | 20 to 100 candidates |
| **4 LLM as ranker** | no | can be very good | highest; the order may change between runs | a few candidates |

A **cross-encoder** reads the question and one passage as one text, so every word of one can look at every word of the
other. It can see that the passage names another year. The bi-encoder made the passage's vector long before the question existed.

### Why not use it on everything?

> **Worked example.** One pair takes 5 milliseconds.
>
> | Pairs to score | Time for each question |
> |---|---|
> | 50 candidates | 0.25 seconds |
> | 1,000,000 chunks | 5,000 seconds, about 83 minutes |
>
> Nothing can be prepared, because each score needs the question.

The paper that introduced Sentence-BERT gives a real case: finding the most similar pair among 10,000 sentences took about 65 hours
by reading them in pairs, and about 5 seconds with vectors. So we use two steps: a cheap search over everything, then an exact look at a few.
This is called **retrieve and rerank**.

### How many candidates?

A common start is 50 candidates, of which 5 to 10 go to the LLM. More candidates raise the ceiling, because the right chunk is more
likely among them, but time grows with every pair. More is not always better either: the study *Drowning in Documents* found that
rerankers can get worse when they score very many documents.

> **Good practice.** *Measure the ceiling before you buy the reranker.* Compare recall@10 with recall@50. If the right chunk is in the first
> 50 but not in the first 10, a reranker can help. If it is not in the 50 either, only a better search helps.
>
> In an interview: "Recall at 50 is the ceiling. The gap between 10 and 50 is what a reranker can win."

### What the score means

The raw result of a cross-encoder can be any number. A formula, the **sigmoid**, often squeezes it between 0 and 1. On BAAI's page,
−8.19 becomes 0.0003 and 5.26 becomes 0.995.

- **It means:** this passage fits better than that one, for this question.
- **It does not mean:** 0.9 is 90% likely to be right. It also does not mean that the statement in the passage is true.
- **Scores of two models** cannot be compared.
- **A fixed limit**, such as "drop all below 0.5", must be tested on your own questions. Some providers, such as Cohere, state that
  their scores are made to allow one limit for all questions. Test that too.

### When it does not help

- The right chunk was not found at all.
- The first search already puts it on top.
- The passages are longer than the reranker's input, so it judges only their beginning.
- Texts or language differ from its training data. Many rerankers learned from web searches.
- The answer must be there in a fraction of a second, and there is no GPU.

---

## Families of rerankers

| Family, publisher | Typical model | Parameters | Longest input, tokens | Licence |
|---|---|---|---|---|
| **MiniLM**, Sentence-Transformers | `ms-marco-MiniLM-L6-v2` | 23 million | 512 | Apache 2.0 |
| **BGE**, BAAI | `bge-reranker-v2-m3` | 568 million | 8,192 by its settings file | Apache 2.0 |
| **Jina**, Jina AI | `jina-reranker-v3.5` | 0.6 billion | 131,000, whole list | CC BY-NC |
| **Mixedbread** | `mxbai-rerank-base-v2` | 0.5 billion | 32,768 by its settings file | Apache 2.0 |
| **Qwen3-Reranker**, Alibaba | 0.6B, 4B and 8B | 0.6 to 8 billion | 32,000 | Apache 2.0 |
| **Cohere** | `rerank-v5.0-pro` | not stated | 32,000 | paid |
| **Voyage** | `rerank-3` | not stated | 32,000 | paid |

| Family | Known for |
|---|---|
| **MiniLM** | Tiny, fast, English. Trained on **MS MARCO**, a public set of real web searches. Newer from the same library: `ettin-reranker` |
| **BGE** | `bge-m3` trained further, for many languages. The example on its page cuts at 512 tokens: set the limit yourself |
| **Jina** | **Listwise**: reads many passages together and compares them. The others are **pointwise**: one passage, one score |
| **Mixedbread** | Built on a small LLM, more than 100 languages |
| **Qwen3** | An LLM: the score is how strongly it leans to "yes". Takes an instruction |
| **Cohere** | Paid. Splits documents that are too long and scores the parts |
| **Voyage** | Paid. Takes up to 1,000 documents in one call |

---

## The LLM: what matters in a RAG system

Here the LLM does not need to know the world. It has to read passages and write from them. So the usual tests, such as school
knowledge or mathematics, say little. Look at these instead:

| Property | The question to ask |
|---|---|
| **Staying with the source** | Does it add facts that are in no passage? Does it say "not in the documents" when that is true? |
| **Following instructions** | Does it cite as told, in the length and form you asked for? |
| **Valid JSON and tool calls** | Can a program read its output every time? **JSON** is a strict text format for programs. A **tool call** is a request, in such a format, to run a function |
| **Usable context** | How much can it read before it starts to miss things? This is often less than the page states |
| **Size and speed** | Does it fit your GPU, with several users at once? |
| **Licence and privacy** | May you use it for business? May the texts leave your machines? |

The **context** is everything the model reads and writes in one call: instructions, question, passages, answer.

> **Good practice.** *Let the server force the form, and check the content yourself.* Servers such as vLLM can hold the output to a JSON
> **schema**, a description of the allowed fields. That makes the form valid. It does not make the numbers inside true.
>
> In an interview: "Structured output guarantees that I can parse the answer, not that I can trust it."

### Base or instruct

A **base** model has only learned to continue text. An **instruct** model (`-it`, `-Instruct`) was then trained to follow requests. For RAG, take
instruct. The base model is a starting point for training of your own. Many new models also **think**: they write a hidden draft before the
answer. That helps with hard questions, and costs time and tokens on easy ones. Check whether it can be turned down.

### Open weights or an API

| | Open weights on your own GPU | A provider's API |
|---|---|---|
| **Data** | stays with you | goes to the provider, under a contract |
| **Cost** | the GPU, busy or not | for each token |
| **Limits** | your hardware | the provider's rate limits |
| **Version** | changes when you change it | the provider retires old ones |
| **Quality** | good, below the largest closed models, as a rule | the largest models |
| **Work** | you run and repair the server | almost none |

An API is often cheaper for few questions. Your own GPU pays off when it is busy, or when the texts must not leave.

---

## Will it fit? Memory arithmetic

Two things fill the memory of the GPU: the weights, and a notebook for each running request.

**Weights** = parameters × bytes for each. 16 bits are 2 bytes, 8 bits are 1 byte, 4 bits are half a byte.

**The KV cache** is the notebook. For every token it has read, the model keeps two sets of numbers, the **key** and the **value**, so that it need not read
the text again for each new word. It grows with the length of the text and with the number of users.

> **Worked example.** A model with 8 billion parameters, 32 layers, 8 key-value heads of 128 numbers each. All of these are in the model's settings file.
>
> - **Weights at 16 bits:** 8 billion × 2 = **16 GB**.
> - **Cache for each token:** 2 (key and value) × 32 × 8 × 128 × 2 bytes = 131,072 bytes, about **0.13 MB**.
> - **One request of 8,000 tokens:** 8,000 × 0.13 MB, about **1 GB**.
> - **Ten such requests at once:** about **10.5 GB**.

> **Picture to remember.** Does it fit on a card with 24 GB?
>
> ```text
>                   █ weights    ┄ cache for ten requests
>
>                                         24 GB
>                                           │
> 16-bit weights    ████████████████┄┄┄┄┄┄┄┄│┄┄   26.5 GB   too big
>  8-bit weights    ████████┄┄┄┄┄┄┄┄┄┄      │     18.5 GB   fits
>  4-bit weights    ████┄┄┄┄┄┄┄┄┄┄          │     14.5 GB   fits
> ```

Smaller weights do not make the cache smaller. Leave some room free as well: the server needs memory of its own. If the embedder and the reranker
share the card, add them: at 568 million parameters and 16 bits, each needs about 1.1 GB.

**Quantisation of an LLM** stores the weights with fewer bits. 8 bits usually lose little. 4 bits can lose more, and small models suffer more than
large ones. Some publishers train for it: Google offers 4-bit versions of Gemma 4 made with **quantisation-aware training**, which
prepares the model for the coarser numbers.

> **Good practice.** *Test the version you will run.* The scores on a model's page often belong to the full version. A 4-bit copy is a different model: it may
> still write well and break your JSON more often.
>
> In an interview: "I evaluate the quantised model, on the server and with the settings that I will use in production."

### Dense or mixture of experts

A **dense** model uses all its parameters for every token. A **mixture of experts**, MoE, has many small specialist blocks and uses only a few
for each token.

> **Picture to remember.** All the experts live in the house. Only a few get up for each token.
>
> ```text
>               ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐ ┌────┐
> token ──►     │    │ │████│ │    │ │    │ │    │ │████│ │    │ │    │  ──► next
>               └────┘ └────┘ └────┘ └────┘ └────┘ └────┘ └────┘ └────┘
>
>               MEMORY: all 8 are loaded         SPEED: only 2 work
> ```

So a name such as "26B A4B" means: 26 billion parameters in memory, about 4 billion active for each token. It is as **fast** as a small model and as
**heavy** as a large one.

---

## Two old arguments: long context, fine-tuning

**"Models read a million tokens now. Why search at all?"**

> **Worked example.** Reading costs $1 for one million tokens.
>
> | For each question | Tokens read | Cost | For 10,000 questions |
> |---|---|---|---|
> | All documents in the prompt | 500,000 | $0.50 | $5,000 |
> | RAG, the best 8 chunks | 5,000 | $0.005 | $50 |

Long prompts are also slow, and most collections are larger than any context. With passages you can show the source, and leave out what a
user must not see. And models can overlook things: *Lost in the Middle* (2023) found that they used facts in the middle of a long text worst. Newer models may do better, so test yours.

The two work together: a larger context has room for more chunks.

**"Why not fine-tune the LLM on our documents?"**

> **Picture to remember.** Fine-tuning changes how it speaks. RAG changes what it can look up.
>
> ```text
>                     facts that change          fixed behaviour
>                     prices, reports, rules     tone, format, special task
>                            │                          │
>                            ▼                          ▼
>                           RAG                   FINE-TUNING
>                     new document: add it        new behaviour: train again
>                     shows its source            shows no source
> ```

Facts trained into a model cannot be cited or deleted, and soon they are old. Fine-tune when good prompts do not bring the format you need. A cheap way
is **LoRA**: it trains a small add-on and leaves the original weights as they are.

---

## Families of LLMs

Sizes are in billions of parameters, written B. The newest generation on 28 December 2026:

| Family, publisher | Sizes | Longest context, tokens | Licence |
|---|---|---|---|
| **Gemma 4**, Google | E2B, E4B, 12B, 31B; 26B MoE with 4B active | 128,000 (E2B, E4B), else 256,000 | Apache 2.0 |
| **Qwen**, Alibaba | Qwen3.5: 9B. Qwen3.8: 27B. Qwen4: 35B MoE with 3B active | 262,144; Qwen4 1,048,576 | Apache 2.0 |
| **Llama 4**, Meta | Scout 109B and Maverick 400B, both MoE with 17B active | 10 million; 1 million | Meta's own |
| **Muse Glimmer 1.5**, Meta | 30B | 1 million | Apache 2.0 |
| **Mistral** | Ministral 3: 3B, 8B, 14B. Small 4: 119B MoE with 6.5B active | 256,000 | Apache 2.0 |
| **gpt-oss**, OpenAI | 21B with 3.6B active; 117B with 5.1B active, both MoE | 131,072 | Apache 2.0 |
| **Phi-4**, Microsoft | mini 3.8B; 14B | 128,000; 16,000 | MIT |
| **DeepSeek V4.1 Flash** | 552B MoE with 8B to 16B active, plus a lookup memory of 196B | 1 million | MIT |

| Family | Known for |
|---|---|
| **Gemma** | Many sizes from phone to server. Version 4 has a built-in place for system instructions and tool calls. Older versions had Google's own terms instead of Apache 2.0 |
| **Qwen** | New versions very often, in many sizes. Its pages stress tools and agents, programs in which the LLM chooses the next step |
| **Llama** | The name that made open weights popular. Its licence asks for the words "Built with Llama", and very large companies need a separate one. The newest version is from April 2025; for a small dense model there is the older `Llama-3.1-8B` |
| **Muse Glimmer** | Meta's newer open line, made for agents and coding |
| **Mistral** | Tool calls and JSON output are named on its pages. Its largest model has a licence of its own |
| **gpt-oss** | OpenAI's open models. The smaller one runs within 16 GB. They need a special message format called **harmony**; a server that does not know it gives broken output |
| **Phi** | Small models, trained partly on text written by other models. Mainly English |
| **DeepSeek** | Very large models with free licences. Far too big for one GPU, so most people use them through an API |

**Closed models**, only through an API:

| Provider | Current models | Longest context, tokens |
|---|---|---|
| **OpenAI** | GPT-6.3 Astra, GPT-6.2 Sol, GPT-6.1 Terra, GPT-6 Luna | 1.05 million |
| **Anthropic** | Claude Fable 5.2, Opus 5.6, Sonnet 5.6, Haiku 5.5 | 1 million |
| **Google** | Gemini 4 Carbon, Gemini 4 Neon, Gemini 3.5 Flash-Lite | about 1 million (Carbon) |

Each provider sells a range: large and slow for hard questions, small and cheap for many easy ones. For RAG, start with the small one and go up only if your test asks for it.

---

## How to choose

> **Picture to remember.** Hard limits first, your own test last.
>
> ```text
> ┌────────────────────────────────────────────────────────────────┐
> │ 1  HARD LIMITS    throw out what cannot work                   │
> │    language, longest input, licence, memory, privacy           │
> └──────────┬──────────────────────────────────────────┬──────────┘
>            └──┐                                    ┌──┘
>            ┌──▼────────────────────────────────────▼──┐
>            │ 2  SHORTLIST    two or three candidates  │
>            │    model pages, public rankings          │
>            └──────┬────────────────────────────┬──────┘
>                   └──┐                      ┌──┘
>                   ┌──▼──────────────────────▼──┐
>                   │ 3  YOUR TEST               │
>                   │    your questions, one     │
>                   │    change at a time        │
>                   └─────────────┬──────────────┘
>                                 ▼
>              4  the smallest one that is good enough
> ```

| | What you measure in step 3 | Costly to change later? |
|---|---|---|
| **Embedder** | recall@k: is the right chunk among the first k? | **Yes:** every vector again |
| **Reranker** | does the order get better, and how much time does it add? | No, a setting |
| **LLM** | faithful, correct, well cited, valid format, speed | Little: prompts need new tests |

Take most care with the embedder. And change one model at a time, or you will not know which one helped. How to run the test:
[How a RAG system is evaluated](how_a_rag_system_is_evaluated.md).

> **Good practice.** *Write down why, and what would change your mind.* A short decision record names the choice, the options turned down, and the sign that would
> reopen it. Without it, the next person repeats the search.
>
> In an interview: "I chose it for these limits, I tested it against two others, and this result would make me change it." Say only the parts you really did.

---

## Interview questions

Answer aloud first, in 20 to 60 seconds. Then look. Each answer also has the follow-up that usually comes next, and a mistake to avoid.

### The embedder

<details>
<summary><b>1.</b> What does an embedder do in a RAG system?</summary>

"It turns a text into a list of numbers, a vector, so that texts with a similar meaning lie close together. It works at two moments. When we index the documents, it
makes a vector for every chunk, once. Later it makes a vector for every question, and we look for the chunks whose vectors are closest. Both must be made by the same model, because each
model has its own map."

**Follow-up: "Does it write anything?"** No. It only gives numbers. The LLM writes the answer from the text of the chunks, not from the vectors.

**Mistake to avoid:** saying that the LLM reads the vectors.
</details>

<details>
<summary><b>2.</b> Which family is bge-m3 from, and what do the three M's mean?</summary>

"It is from the BGE family of BAAI, the Beijing Academy of Artificial Intelligence. It is an encoder model, built on XLM-RoBERTa large, whose input was stretched from 512 to 8,192 tokens. The three
M's are multi-functionality, multi-linguality and multi-granularity: it gives dense, sparse and multi-vector output in one run, it covers more than 100 languages, and it reads anything from a sentence to a long
document. It has 1,024 dimensions, about 568 million parameters and the MIT licence."

**Follow-up: "What else did you consider?"** Name two or three with a reason each: Qwen3-Embedding for longer input and instructions, E5 as a classic that reads only 512 tokens, a paid
service if the texts may leave the house.

**Mistake to avoid:** "It is the best one." Say which needs it meets.
</details>

<details>
<summary><b>3.</b> Which families of embedders do you know, and how do they differ?</summary>

"I sort them into three groups. The first is built on encoders: MiniLM from the Sentence-Transformers library, E5 from Microsoft, BGE from BAAI, GTE from Alibaba, Arctic from Snowflake. They are small and
fast. The second is built on LLMs, such as Qwen3-Embedding and the newest Jina models. They read longer texts and take instructions, but need more memory. The third is paid services: OpenAI, Cohere, Voyage and Google.
Inside a group I compare longest input, languages, dimensions and licence."

**Follow-up: "Which one is the best?"** There is no best one without the texts. I name my limits, take two or three that fit, and test them on my own questions.

**Mistake to avoid:** a list of names without saying what makes them different.
</details>

<details>
<summary><b>4.</b> What is the difference between a bi-encoder and a cross-encoder?</summary>

"A bi-encoder reads question and passage separately and compares two vectors. The passages can be prepared in advance, so it can search millions of them quickly. A cross-encoder reads the question and one passage
together and gives a score. It sees how the words relate, so it is usually more exact, but nothing can be prepared. So we use the first to find 50 candidates and the second to sort them."

**Follow-up: "Is there something in between?"** Yes, late interaction, as in ColBERT. It keeps one vector for each token, prepared in advance, and matches word by word. It costs much more storage.

**Mistake to avoid:** calling both "embedding models". A cross-encoder gives no vector that you could store.
</details>

<details>
<summary><b>5.</b> How is an embedder trained?</summary>

"With pairs that belong together, such as a question and its answer passage. The training pulls the two vectors together and pushes the others apart. That is contrastive learning. The other passages of the same batch serve as wrong
examples for free. The most useful wrong examples are hard negatives: passages on the same topic that do not answer the question."

**Follow-up: "Where do hard negatives come from?"** Search with BM25 or an older embedder, and take high results that are not the answer. Check them: some are right answers that nobody marked, and those would teach the model something
wrong.

**Mistake to avoid:** mixing it up with the training of an LLM, which learns to predict the next token.
</details>

<details>
<summary><b>6.</b> Dense, sparse, multi-vector: when do you use which?</summary>

"Dense vectors catch meaning, so 'revenue' finds 'sales'. Sparse ones hold a weight for each word, so they catch names, codes and rare terms. Multi-vector keeps a vector for each token, which is more exact but needs far more storage. I start with
dense plus a word search and join the two lists. I would take multi-vector only if a test shows that the finer match is worth the storage."

**Follow-up: "Is learned sparse the same as BM25?"** No. Both work on words. BM25 counts how often they appear; learned sparse lets a neural model decide how much each word matters.

**Mistake to avoid:** "Vectors replaced keyword search." Exact terms are where dense search is weak.
</details>

<details>
<summary><b>7.</b> Cosine similarity or dot product?</summary>

"Cosine compares only the direction. The dot product also counts the length. If all vectors are normalised to length 1, both give the same result, and the dot product is a little faster. So I look at the model's page, normalise, and make sure that the database uses the measure
that belongs to it."

**Follow-up: "What does a cosine of 0.8 tell you?"** Nothing by itself. Each model spreads its scores differently. I compare scores only within one model, and test any fixed limit on real questions.

**Mistake to avoid:** cutting a Matryoshka vector short and forgetting to normalise it again.
</details>

<details>
<summary><b>8.</b> How many dimensions do you need?</summary>

"As few as my test allows. Storage grows with the number: one million vectors with 1,024 full numbers take about 4 gigabytes, and with 3,072 about 12. With a Matryoshka model I can keep only the first part of each vector. I can also store each number in 8 bits or even 1 bit, search with the small
vectors, and sort the best results again with exact ones."

**Follow-up: "Are more dimensions always better?"** No. A well-trained model with 768 can beat a poor one with 4,096. The training matters more, and the database may have a limit too.

**Mistake to avoid:** cutting vectors of a model that was not trained for it.
</details>

<details>
<summary><b>9.</b> A new embedder comes out and you want to switch. What happens?</summary>

"Every chunk must be embedded again, because vectors of two models cannot be compared. I treat it like a data migration. I build the new vectors beside the old ones, run the same test questions on both, and switch chunks and questions at the same moment. The old set stays until I am sure.
Each vector is stored with the name of its model."

**Follow-up: "Both have 1,024 dimensions. Can't I mix them?"** No. The search would run without an error and return nonsense. The number of dimensions is only the shape, not the meaning.

**Mistake to avoid:** forgetting the other things that also need new vectors: other chunks, another prefix, another pooling.
</details>

<details>
<summary><b>10.</b> A chunk is longer than the model's input. What happens?</summary>

"In many programs the end is cut off without a warning. The chunk is in the database, but its end was never read, so no search finds it by that part. I count tokens with the model's own tokenizer, compare the longest chunk with the limit, and turn anything longer into an error. Then I choose a smaller chunk size or a model with a longer
input."

**Follow-up: "So a model with 32,000 tokens solves it?"** It solves the cutting. But one vector for a very long text is an average of many topics, so it finds single facts less well. Long input is no reason for huge chunks.

**Mistake to avoid:** counting words or characters instead of tokens.
</details>

<details>
<summary><b>11.</b> How do you use the MTEB leaderboard?</summary>

"To make a shortlist. I look at the retrieval part and not at the average, and I keep only models that fit my language, input length, licence and memory. Then I test two or three on my own questions. The average mixes different tasks, the test texts are public and may have been used in training, and my documents are different."

**Follow-up: "How many questions do you need?"** About 100 show a large difference. For two similar models I need more, and I count on how many questions each one wins, to see whether it could be luck.

**Mistake to avoid:** "I chose it because it was number one."
</details>

<details>
<summary><b>12.</b> When would you fine-tune an embedder?</summary>

"Late. First I make sure that the misses come from meaning, and not from chunks, filters or missing word search. Then I need some thousand good pairs from my field, hard negatives, and separate test questions. If the gain on those is real, I accept the price: every vector is computed again, and I now own a model that I must look after."

**Follow-up: "You have no real questions. What then?"** An LLM can write questions for each passage. That is common, but such questions often repeat the passage's words, so they are too easy. The test set should contain real or carefully checked ones.

**Mistake to avoid:** testing on the questions used for training.
</details>

### The reranker

<details>
<summary><b>13.</b> What does a reranker add, and why not run it on every chunk?</summary>

"The first search compares vectors that were made separately, so it is fast and a bit rough. The reranker reads the question and a passage together, and sees details such as the wrong year. But it needs one model run for each pair, and nothing can be prepared. If a pair takes 5 milliseconds, 50 candidates take a quarter of a second, and one million chunks take over an
hour. So it only sorts the best 50 or so."

**Follow-up: "How do you choose the 50?"** I look at recall at 10, 20, 50 and 100. I stop where the recall hardly grows, or where the time is used up.

**Mistake to avoid:** saying that the reranker finds more. It only changes the order of what was found.
</details>

<details>
<summary><b>14.</b> A reranker gives a passage 0.9. Is it 90% likely to be right?</summary>

"No. The score is made for sorting. The raw number was squeezed between 0 and 1 by a formula, and that does not make it a probability. It says that this passage fits the question better than one with 0.5. It does not say that the passage is true or that it answers the question completely."

**Follow-up: "Can you still use a limit to refuse bad results?"** Yes, after testing it: I look at the scores of right and wrong passages on my own questions and choose the limit there. A new model needs a new limit.

**Mistake to avoid:** taking a limit from another model or from a blog post.
</details>

<details>
<summary><b>15.</b> You added a reranker and nothing improved. Why?</summary>

"I check four things. Was the right chunk among the candidates at all? If not, the search is the problem. Was it already in the first places? Then there was nothing to win. Is the passage longer than the reranker's input, so that it was cut? And does the reranker fit the language and the kind of text? If all four are fine, the answers may fail later, in the LLM."

**Follow-up: "Which numbers show it?"** Recall@50 before the reranker is the ceiling. Then MRR or nDCG, which look at the order, before and after.

**Mistake to avoid:** looking only at the final answers, where the effect of the reranker is mixed with the effect of the LLM.
</details>

<details>
<summary><b>16.</b> Which rerankers do you know, and how do they differ?</summary>

"There are three groups. Small cross-encoders built on encoders: MS MARCO MiniLM, which is tiny and English, and BGE reranker v2 m3, medium-sized and multilingual. Then rerankers built on small LLMs: Qwen3-Reranker, Mixedbread and Jina. They read longer input, and Qwen's takes an instruction. And paid services: Cohere and Voyage. I look at the longest input, the licence and the time per question."

**Follow-up: "What is listwise?"** The model sees many passages at once and orders them, instead of scoring each one by itself. The newer Jina rerankers work like that.

**Mistake to avoid:** forgetting the licence. Jina's open weights are not free for business use.
</details>

### The LLM

<details>
<summary><b>17.</b> What do you look for in the LLM of a RAG system?</summary>

"It only has to read passages and write from them, so world knowledge matters less. I look at whether it stays with the source and says so when the answer is missing, whether it follows the citation rules, and whether its JSON and tool calls are valid. Then the practical side: usable context, speed, memory, licence. I test these on my own questions, because general rankings
measure other things."

**Follow-up: "Do you need the largest model?"** Often not. If the right passages are there, a small one may be enough. I start small and go up when the test shows mistakes that a larger model repairs.

**Mistake to avoid:** choosing by a general ranking of knowledge or mathematics.
</details>

<details>
<summary><b>18.</b> Which families of open LLMs do you know?</summary>

"Gemma from Google, Qwen from Alibaba, Llama from Meta, Mistral, gpt-oss from OpenAI, Phi from Microsoft and DeepSeek. DeepSeek's models are far too large for one GPU. For a RAG system on one card I look at sizes up to about 30 billion parameters, which Gemma, Qwen and
Mistral all offer. The licence matters too: most of these are Apache 2.0 or MIT, but Llama has its own. The versions change every few months, so I know the families and look up the current version."

**Follow-up: "Is open weights the same as open source?"** No. Open weights means that I can download and run the model. The training data and the training code are usually not published.

**Mistake to avoid:** presenting last year's version as the newest one.
</details>

<details>
<summary><b>19.</b> How much GPU memory does an 8B model need?</summary>

"Two parts. The weights: 8 billion times 2 bytes at 16 bits is 16 gigabytes, at 4 bits it is 4. And the KV cache, which holds what the model has read. For a typical 8B model that is roughly 1 gigabyte for each 8,000 tokens, for each request that runs at the same time. Ten such requests need another 10 gigabytes. So on a card with 24 gigabytes I would use 8 or 4 bits."

**Follow-up: "Does quantising the weights shrink the cache?"** No, the cache is separate. It shrinks with shorter prompts, fewer requests at once, or an extra setting that stores the cache itself with fewer bits.

**Mistake to avoid:** counting only the weights. Then it works with one user and fails with ten.
</details>

<details>
<summary><b>20.</b> What is a mixture of experts, and does it save memory?</summary>

"It is a model with many specialist blocks, of which only a few work for each token. So it computes less and writes faster than a dense model of the same size. It does not save memory: any expert may be needed for the next token, so all must be loaded. A name like '26B A4B' means 26 billion loaded and about 4 billion active."

**Follow-up: "When would you prefer it?"** When I have enough memory and speed is the problem. With little memory, a dense model of a size that fits is the better choice.

**Mistake to avoid:** comparing an MoE with a dense model by the total number of parameters alone.
</details>

<details>
<summary><b>21.</b> Open weights or an API?</summary>

"I ask three questions. May the texts leave the company? How many questions come each day? Who runs the server? An API gives the strongest models with almost no work, and I pay for each token. Open weights keep the data in the house and the version fixed, but the GPU costs money even when it is idle, and somebody must look after it."

**Follow-up: "Can you keep the choice open?"** Yes. Many servers offer the same interface as OpenAI's API, so the model becomes a setting. The prompts still need a new test for each model.

**Mistake to avoid:** "Open models are free." The weights are; the hardware and the work are not. And "open" does not always include business use.
</details>

<details>
<summary><b>22.</b> Models can read a million tokens. Why do we still need RAG?</summary>

"Cost, time, size and proof. Sending everything costs many times more for each question and takes longer. Most collections do not fit anyway. With RAG I know which passages were used, so I can show the source, and I can keep out documents that a user must not see. Models can also overlook facts in the middle of a long text. But if I have only a few short documents, I send them all and skip the search."

**Follow-up: "So is long context useless?"** No, it helps RAG: I can pass larger or more passages, so a small mistake in the search does less harm.

**Mistake to avoid:** "The model cannot read that much." It can. The point is price, proof and reliability.
</details>

<details>
<summary><b>23.</b> RAG or fine-tuning?</summary>

"They solve different problems. RAG gives the model facts that it can look up and cite, and a new document is available as soon as it is indexed. Fine-tuning changes behaviour: the tone, a format, a special task. For facts that change, I use RAG. I fine-tune when a good prompt with examples does not bring the behaviour I need."

**Follow-up: "Can you combine them?"** Yes. For example, train a small model to cite in a fixed format, and still give it the passages through RAG.

**Mistake to avoid:** fine-tuning on documents so that the model "knows" them. It cannot cite them, and it may still invent facts.
</details>

### How would you choose?

<details>
<summary><b>24.</b> You start a new RAG system. How do you choose the three models?</summary>

"First the hard limits: language, length of the texts, licence, memory, privacy. They remove most candidates. Then I write test questions with known evidence. I begin with a simple system: BM25 and one well-known open embedder, no reranker, a medium LLM. I measure the search alone, then the answers. The embedder gets the most care, because changing it later
means computing all vectors again. I add a reranker if the right chunk is found but stands too low. Each time I change one thing."

**Follow-up: "Why those defaults?"** Not because they are the best, but because they are well known, free to use and easy to replace. The first system is there to give me something to measure.

**Mistake to avoid:** a list of fashionable names with no reason and no test.
</details>

<details>
<summary><b>25.</b> The answers are bad. Which model do you replace first?</summary>

"None, until I know where it breaks. I look at the passages behind the wrong answers. If the right text was not found, I check chunks, filters and word search, and only then the embedder. If it was found but stands too low, I try a reranker. If it was in the passages and the answer is still wrong, I look at the prompt and then at the LLM."

**Follow-up: "What is the most common cause?"** I would not guess, I would count: 30 wrong answers sorted into these groups show it in an hour.

**Mistake to avoid:** buying a larger LLM first. It cannot use a passage that it never got.
</details>

---

## Sources

All pages were read on 28 December 2026. Some model pages show only part of their content without an account; for Llama, the cards in Meta's public code
repository were used instead.

**Embedders and rerankers.** Model pages on Hugging Face:
[MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2),
[MPNet](https://huggingface.co/sentence-transformers/all-mpnet-base-v2),
[E5](https://huggingface.co/intfloat/e5-large-v2),
[bge-m3](https://huggingface.co/BAAI/bge-m3),
[GTE](https://huggingface.co/Alibaba-NLP/gte-modernbert-base),
[Nomic](https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe),
[Jina v5](https://huggingface.co/jinaai/jina-embeddings-v5-text-small),
[Arctic](https://huggingface.co/Snowflake/snowflake-arctic-embed-l-v2.0),
[Qwen3-Embedding](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B),
[EmbeddingGemma 2](https://huggingface.co/google/embeddinggemma-2),
[FinLang](https://huggingface.co/FinLang/finance-embeddings-investopedia),
[FinBERT](https://huggingface.co/ProsusAI/finbert),
[MS MARCO MiniLM](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2),
[bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3),
[Jina reranker](https://huggingface.co/jinaai/jina-reranker-v3.5),
[Mixedbread](https://huggingface.co/mixedbread-ai/mxbai-rerank-base-v2),
[Qwen3-Reranker](https://huggingface.co/Qwen/Qwen3-Reranker-0.6B).
Providers' documentation:
[OpenAI](https://developers.openai.com/api/docs/guides/embeddings),
[Cohere](https://docs.cohere.com/docs/models),
[Voyage embedders](https://docs.voyageai.com/docs/embeddings) and [rerankers](https://docs.voyageai.com/docs/reranker),
[Google](https://aistudio.google.com/docs/embeddings).

**LLMs.**
[Gemma 4](https://huggingface.co/google/gemma-4-26B-A4B-it),
[Qwen4](https://huggingface.co/Qwen/Qwen4-35B-A3B), [Qwen3.8](https://huggingface.co/Qwen/Qwen3.8-27B) and [Qwen3.5](https://huggingface.co/Qwen/Qwen3.5-9B),
[Llama 4](https://github.com/meta-llama/llama-models/blob/main/models/llama4/MODEL_CARD.md),
[Muse Glimmer](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B),
[Ministral 3](https://huggingface.co/mistralai/Ministral-3-14B-Instruct-2512) and [Mistral Small 4](https://huggingface.co/mistralai/Mistral-Small-4-119B-2603),
[gpt-oss](https://huggingface.co/openai/gpt-oss-20b),
[Phi-4](https://huggingface.co/microsoft/phi-4) and [Phi-4-mini](https://huggingface.co/microsoft/Phi-4-mini-instruct),
[DeepSeek V4.1 Flash](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash);
the model lists of [OpenAI](https://developers.openai.com/api/docs/models), [Anthropic](https://platform.claude.com/docs/en/models/overview) and
[Google](https://aistudio.google.com/docs/models).

**Papers.**
[Sentence-BERT](https://arxiv.org/abs/1908.10084),
[DPR](https://arxiv.org/abs/2004.04906) (training with in-batch and hard negatives),
[ColBERT](https://arxiv.org/abs/2004.12832),
[SPLADE](https://arxiv.org/abs/2107.05720),
[E5](https://arxiv.org/abs/2212.03533),
[M3-Embedding](https://arxiv.org/abs/2402.03216),
[Matryoshka](https://arxiv.org/abs/2205.13147),
[MTEB](https://arxiv.org/abs/2210.07316) and [MMTEB](https://arxiv.org/abs/2502.13595),
[BEIR](https://arxiv.org/abs/2104.08663),
[FinMTEB](https://arxiv.org/abs/2502.10990),
[Drowning in Documents](https://arxiv.org/abs/2411.11767),
[Lost in the Middle](https://arxiv.org/abs/2307.03172),
[LoRA](https://arxiv.org/abs/2106.09685).

**Tools.** [pgvector](https://github.com/pgvector/pgvector) (limits of the index),
[Sentence Transformers](https://www.sbert.net/) (quantisation and rescoring),
[vLLM](https://docs.vllm.ai/en/latest/features/structured_outputs/) (forced output formats).

**Where to go next.** Draw the first picture and the four ways to compare on an empty sheet. Then read which models this project uses and why, in the
high-level design: [the embedder](../hld.md#112-embedder-bge-m3), [the reranker](../hld.md#113-reranker-bge-reranker-v2-m3) and
[the LLM](../hld.md#114-working-llm-gemma-preferred-none-hosted).
