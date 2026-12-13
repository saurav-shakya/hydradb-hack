# Wirepath

**Follow the wire. See the path.**

Wirepath answers questions over a news archive and shows how it got there: the articles
it read, the people and companies that connect them, and the order things happened in.
Ask a question like "Did TechCrunch's November 18, 2023 report on Sam Altman and Fortune's
report the same day agree about the OpenAI board?" and you get a short answer, numbered
citations, and the graph path behind it.

Built for the HydraDB "Prove It" hackathon on [HydraDB](https://github.com/hydra-db/hydradb)
(the graph database) and [SelfGraph](https://github.com/hydra-db/selfgraph) (text to graph).

## Results

Wirepath against a vector RAG baseline on [MultiHop-RAG](https://github.com/yixuantt/MultiHop-RAG)
(609 news articles, 2,556 questions), with the same text, the same chunks, the same answer
prompt and the same model (`claude-haiku-4-5`). `make eval` writes this table.

<!-- results:start -->
Not run yet. The table appears here after the frozen test run (`make eval`).
<!-- results:end -->

How we kept it fair is in [Benchmark](#benchmark). Every number traces to one JSON line per
question in `results/runs/`.

## What you can do with it

- **Ask** a question in plain English and get a short answer with `[n]` citations.
- **See the path**: the entities and relations the answer used, drawn as a graph.
- **Read the sources**: every citation opens the passage and the article it came from.
- **Go back in time**: set an "as of" date and Wirepath answers from what was known then.
- **Follow an entity**: a timeline of every article that mentions a person or company.

## How it works

```
609 articles ──► SelfGraph insert.text (Haiku extracts entities + relations, per chunk)
                 + Article and NewsSource nodes, MENTIONS / PUBLISHED_BY edges, event_time = publish date
                                   │
                                   ▼
                              HydraDB (Bolt)
                                   │
question ──► SelfGraph retrieve (passages + graph facts, token budget, as_of) ──► Haiku ──► answer + citations
```

- `bench/ingest.py` builds the graph. It is resumable and caches every LLM response.
- `bench/graph_system.py` turns SelfGraph's numbered context into the same passage format
  RAG gets, plus `GRAPH:` fact lines.
- `bench/rag.py` is the baseline: `BAAI/bge-base-en-v1.5` embeddings and exact FAISS search
  over the same chunks.
- `app/main.py` is the API the site uses; `web/` is the Next.js site.

## Benchmark

- **Data**: MultiHop-RAG at a pinned Hugging Face revision, checked by SHA-256 on download.
- **Split**: MultiHop-RAG has no official test split, so we fixed a seeded, stratified one
  (`bench/split.json`, seed 20261213): 256 dev questions for choosing settings, 2,300 test
  questions run once with frozen settings (`bench/frozen.json`).
- **Same inputs**: both systems see the same chunk text (SelfGraph's 512-token chunker),
  with the same source/date/title header, the same answer prompt and the same model.
- **Metrics**: strict exact match after normalization (headline), and the official
  MultiHop-RAG scorer (lenient: one shared word counts). 95% bootstrap intervals, and a
  paired bootstrap test against RAG.
- **Cost and latency**: every LLM call is logged with tokens and dollars. We report cost per
  question, p50/p95 latency, and the one-time cost of building the graph.

## Reproduce

```bash
make setup            # Python 3.12 venv
make hydradb-up       # one local HydraDB 0.5.0 node in Docker
cp .env.example .env  # add ANTHROPIC_API_KEY
make eval             # build the graph, run every frozen system on test, write the report
```

`make eval` rebuilds every number. A full run from scratch calls the API (about $60 in all).
To rerun for free, download `wirepath-cache.tar.gz` from the repo's releases, run
`make cache-unpack` and set `WIREPATH_OFFLINE=1`: every LLM response then comes from the
cache. Details in [docs/RUNNING.md](docs/RUNNING.md).

`make help` lists every target. `make test` runs the unit tests with no key and no network.

## Repo layout

| Path | What |
|---|---|
| `bench/` | benchmark harness: data, split, ingest, both systems, runner, scorer, report |
| `results/` | per-question logs and reports |
| `app/` | FastAPI service behind the site |
| `web/` | Next.js site |
| `infra/` | Docker Compose for HydraDB and the API |
| `docs/` | plan, running guide, dev log, upstream notes |

## Upstream

We report what we find in SelfGraph and HydraDB in [docs/UPSTREAM.md](docs/UPSTREAM.md).
Running SelfGraph's own test suite on HydraDB found 10 tests that fail only there, because
CI never runs the suite on HydraDB. The fix is in
[docs/contrib/selfgraph-hydradb-ci.md](docs/contrib/selfgraph-hydradb-ci.md).

## License

MIT, see [LICENSE](LICENSE). MultiHop-RAG is ODC-BY; this repo downloads it and does not
redistribute it.
