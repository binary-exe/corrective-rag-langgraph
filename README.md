# Corrective RAG (CRAG) with LangGraph

A **self-correcting RAG agent** over 30 Wikipedia articles on data-science tools. Before answering, it
**grades what it retrieved** and decides what to do next:

- **Good evidence:** answer from the local documents.
- **No useful evidence:** throw it away, rewrite the question as a search query, and search the web.
- **Partial evidence:** keep the good part and search the web for what's missing.

It's based on *Corrective Retrieval Augmented Generation* (Yan et al., 2024,
[arXiv:2401.15884](https://arxiv.org/abs/2401.15884)) and built as a state machine with
[LangGraph](https://langchain-ai.github.io/langgraph/).

A standard RAG pipeline always passes its top chunks to the LLM, even when none of them is relevant.
The LLM then either makes something up or gives up. Corrective RAG adds a quality check between
retrieval and generation, plus a way to recover.

---

## Architecture

```mermaid
flowchart TD
    Q([Question]) --> R[retrieve<br/>top 5 chunks from ChromaDB]
    R --> E{evaluate<br/>LLM grades every chunk 0 to 1}
    E -- "CORRECT<br/>any score ≥ 0.6" --> F1[refine_local<br/>keep the best sentences]
    E -- "AMBIGUOUS<br/>in between" --> F2[refine_local<br/>keep the best sentences]
    E -- "INCORRECT<br/>every score < 0.3" --> W1[rewrite_query<br/>question → search query]
    F2 --> W2[rewrite_query<br/>search for what is missing]
    W1 --> S[web_search<br/>Wikipedia, then keep the best sentences]
    W2 --> S
    F1 --> G[generate<br/>answer with citations]
    S --> G
    G --> A([Answer + sources marked local or web])
```

In the code, `refine_local` and `rewrite_query` are one node each. They're drawn twice here so each route is
easy to follow. The diagram LangGraph generates from the code is in [`docs/graph.mmd`](docs/graph.mmd).

### The three routes

| Verdict | Rule | What the agent does | Evidence used |
|---|---|---|---|
| **Correct** | At least one chunk scores ≥ 0.6 | Refines the relevant chunks | Local |
| **Ambiguous** | Anything in between | Refines the relevant chunks **and** searches the web for what's missing | Local + web |
| **Incorrect** | Every chunk scores < 0.3 | Discards all the chunks, rewrites the query and searches the web | Web |

You can change the thresholds with `UPPER_THRESHOLD` and `LOWER_THRESHOLD` in `.env`.

## How it works

| Stage | Module | What happens |
|---|---|---|
| **1. Process** | `crag/corpus.py` | Loads the articles, removes References/See also/External links sections, splits each one by heading, then into chunks of up to 800 characters with 120 overlap. |
| **2. Index** | `crag/vectorstore.py` | Embeds every chunk with `all-MiniLM-L6-v2` and stores the vectors in **ChromaDB** (cosine distance). |
| **3. Retrieve** | `crag/vectorstore.py` | Finds the 5 chunks closest to the question. |
| **4. Evaluate** | `crag/evaluator.py` | **One** LLM call grades all 5 chunks from 0 to 1. A chunk that covers only part of the question, such as one side of a comparison, scores at most 0.5, which leads to the *ambiguous* route. If the LLM's reply can't be used, the local cross-encoder `ms-marco-MiniLM-L-6-v2` grades them instead. |
| **5. Refine** | `crag/refine.py` | *Decompose-then-recompose*: splits the relevant text into sentence-sized "strips" and keeps the 8 closest to the question. The LLM gets the useful sentences without the padding around them. |
| **6. Correct** | `crag/web_search.py`, `crag/graph.py` | The LLM turns the question into a short search query. On the *ambiguous* route it's also told which subjects the local documents already cover, so it searches for the gap. Wikipedia's search API (free, no key) returns up to 2 articles that aren't already in the collection, and they're refined the same way. |
| **7. Generate** | `crag/graph.py` | The LLM answers using only the numbered sources, citing each one. Each source is marked **local** or **web**. If no evidence is left, the agent says so without asking the LLM for an answer. |

A question takes 2 LLM calls on the *correct* route (grade, generate) and 3 on the other two (grade,
rewrite, generate), so it works within free API limits.

**How this differs from the paper:** the paper trains a small T5 model as its evaluator, while this project uses an LLM with
a cross-encoder as backup. The paper scores each strip with that same evaluator, and here strips are compared
by embedding similarity. The paper searches the whole web, and here the search is limited to Wikipedia.

---

## Setup

**You need:** Python 3.10 or newer (tested on 3.13), an internet connection for the web search, and about 2 GB
of free disk space, mostly for PyTorch. No GPU is needed.

### 1. Clone and install

**Windows (PowerShell)**

```powershell
git clone https://github.com/binary-exe/corrective-rag-langgraph.git
cd corrective-rag-langgraph
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux**

```bash
git clone https://github.com/binary-exe/corrective-rag-langgraph.git
cd corrective-rag-langgraph
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Choose an LLM

Copy `.env.example` to `.env` (`copy .env.example .env` on Windows, `cp .env.example .env` elsewhere),
then fill in **one** provider:

| `LLM_PROVIDER` | Key needed | Notes |
|---|---|---|
| `openrouter` (default) | `OPENROUTER_API_KEY` from [openrouter.ai/keys](https://openrouter.ai/keys) | Models ending in `:free` cost nothing but have a daily request limit |
| `groq` | `GROQ_API_KEY` from [console.groq.com/keys](https://console.groq.com/keys) | Fast, with a free tier |
| `ollama` | none | The LLM runs locally. Install [Ollama](https://ollama.com), then run `ollama pull llama3.2:3b` and `ollama create rag-llama3.2 -f Modelfile` (a copy with a small context window, so it fits in memory) |

`.env` is in `.gitignore`, so your key is never committed.

### 3. Documents

The 30 articles are already in `data/corpus/`. To download them again:

```bash
python scripts/fetch_corpus.py --force
```

---

## Running it

Run these from the repository root with the virtual environment active.

```bash
# 1. Build the index (run once; the first run also downloads the embedding model)
python -m crag.ingest

# 2. Ask a question
python -m crag.ask "Why is Apache Spark faster than Hadoop MapReduce?"

#    ...and show the path taken, the grades, the verdict and the search query
python -m crag.ask "What is XGBoost?" --trace

# 3. Run one question through each of the three routes; saves outputs/demo_run.md and docs/graph.mmd
python demo.py

# 4. Run the tests (they need no API key or internet connection)
python -m pytest
```

---

## Example: all three routes

These are from a real run, with some lines left out. The full transcript is in
[`outputs/demo_run.md`](outputs/demo_run.md).

**Correct:** *Why is Apache Spark usually faster than Hadoop MapReduce?*

```text
Path: retrieve -> evaluate -> refine_local -> generate
Verdict: CORRECT
Knowledge strips kept: 7 local, 0 web
```

**Ambiguous:** *How does Apache Flink compare with Apache Spark for stream processing?*
The collection has an article on Spark but none on Flink. The agent keeps the Spark evidence, searches only
for Flink, and cites both:

```text
Path: retrieve -> evaluate -> refine_local -> rewrite_query -> web_search -> generate
  relevance 0.50 | similarity 0.73 | Apache Spark > Spark Structured Streaming
  ...
Verdict: AMBIGUOUS
Web search query: Apache Flink stream processing
Web articles: Apache Flink, Apache Samza
Knowledge strips kept: 6 local, 8 web

Sources:
[1] (local) Apache Spark
[2] (web)   Apache Flink
```

**Incorrect:** *What is XGBoost and why is it popular in machine learning competitions?*
XGBoost isn't in the collection. The nearest chunks, about scikit-learn, are all graded 0.00 and discarded:

```text
Path: retrieve -> evaluate -> rewrite_query -> web_search -> generate
  relevance 0.00 | similarity 0.41 | Scikit-learn > Overview
  ...
Verdict: INCORRECT
Web search query: XGBoost machine learning competitions
Web articles: XGBoost, Machine learning
Knowledge strips kept: 0 local, 8 web
```

A standard RAG system would have passed those five scikit-learn chunks to the LLM as its context.

---

## When something goes wrong

Each of these cases has a test in `tests/`:

| Situation | What the agent does |
|---|---|
| The grading reply isn't valid JSON, has the wrong number of scores, or the call fails | Uses the cross-encoder to grade the chunks, and says so in the trace |
| The query rewrite fails | Searches with the original question |
| Wikipedia can't be reached or finds nothing new | Answers from the local evidence and adds a note |
| There's no evidence at all | Replies *"I couldn't find this in the provided sources."* without asking the LLM for an answer |
| The API key is missing or rejected, or the rate limit is reached | Prints one clear message saying what to fix |

## Project structure

```
corrective-rag-langgraph/
├── crag/
│   ├── config.py        # settings from .env (including the thresholds)
│   ├── corpus.py        # load, clean, chunk
│   ├── models.py        # embedder and the fallback cross-encoder
│   ├── vectorstore.py   # ChromaDB index
│   ├── evaluator.py     # grading and the correct/ambiguous/incorrect rule
│   ├── refine.py        # knowledge strips
│   ├── web_search.py    # Wikipedia search
│   ├── graph.py         # the LangGraph workflow
│   ├── llm.py           # OpenRouter / Groq / Ollama client with readable errors
│   ├── ingest.py        # command: build the index
│   └── ask.py           # command: ask a question
├── data/
│   ├── corpus/          # 30 Wikipedia articles
│   └── ATTRIBUTION.md   # source and license of each article
├── docs/graph.mmd       # workflow diagram generated by LangGraph
├── outputs/demo_run.md  # saved transcript of demo.py
├── scripts/fetch_corpus.py
├── tests/
├── demo.py
├── Modelfile            # optional small-context model for Ollama
├── requirements.txt
└── .env.example
```

## Dependencies

| Package | Used for |
|---|---|
| `langgraph` | The workflow: state, nodes and conditional routing |
| `chromadb` | Vector database |
| `sentence-transformers` | Embedding model and fallback cross-encoder |
| `langchain-text-splitters` | Recursive text splitting |
| `openai` | Client for any OpenAI-compatible LLM endpoint |
| `python-dotenv` | Loads `.env` |
| `pytest` | Tests |

## Troubleshooting

| Message | Fix |
|---|---|
| `Index not found ... run python -m crag.ingest first` | Run the ingest command |
| `OPENROUTER_API_KEY is missing` | Create `.env` from `.env.example` and add your key |
| `rate limit reached` | Wait, pick another model, or switch `LLM_PROVIDER` |
| `The Ollama model doesn't fit in memory` | Run `ollama create rag-llama3.2 -f Modelfile` and set `OLLAMA_MODEL=rag-llama3.2` |

## Limitations

- The route depends on the LLM's grades, so a different model, or even a second run, can grade the same chunks
  differently. Small local models grade less reliably than large ones.
- Web search covers only English Wikipedia, so it can't answer questions about recent news or niche topics.
- It's slower than a one-pass RAG pipeline because it makes 2 or 3 LLM calls per question.
- It checks what it *retrieved*, not the final answer. *Self-RAG* goes further and also checks whether the answer is
  supported by its sources.

## References

- Yan et al. (2024), *Corrective Retrieval Augmented Generation*, [arXiv:2401.15884](https://arxiv.org/abs/2401.15884)
- Lewis et al. (2020), *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, [arXiv:2005.11401](https://arxiv.org/abs/2005.11401)
- Asai et al. (2023), *Self-RAG*, [arXiv:2310.11511](https://arxiv.org/abs/2310.11511)
- [LangGraph documentation](https://langchain-ai.github.io/langgraph/)

## License

The code is under the [MIT License](LICENSE). The documents in `data/corpus/` are Wikipedia text under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); see [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md).
