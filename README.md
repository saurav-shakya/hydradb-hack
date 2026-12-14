# Wirepath

**Follow the wire. See the path.**

Wirepath turns the news you follow into a knowledge graph. Create a desk, feed it article
links, RSS feeds or pasted text, and ask across all of it. Every answer cites the articles it
read and shows the chain of facts that connects them, as it stood on any date you pick.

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

| | |
|---|---|
| **Desks** | A desk is your own graph (one HydraDB namespace). No sign-up: its link is its key. The 609-article MultiHop-RAG corpus is the read-only demo desk. |
| **Add sources** | Paste a link, an RSS feed (its 10 newest items) or text. Each article is read, its entities and facts extracted by SelfGraph, and its status shown live: queued, processing, done or failed. |
| **Ask** | Plain-English questions, answered with `[n]` citations to passages and graph facts, and the graph of what the answer used. Set **as of** a date to answer from what was known then. |
| **Share** | Every answer has its own link (`/a/<id>`) with its sources and graph. |
| **Entity pages** | Any person or company: every connection with the article and quote behind it, the coverage timeline, and **what changed since** a date you pick. |
| **Connect** | Pick two entities and see the shortest chain of reported facts between them, each step with its source. |

Vector search can rank passages. It cannot say how two people are connected, what changed
about a company since Tuesday, or what was known on a given date. Those are graph questions,
and they are the product.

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
- `app/` is the product API: `registry.py` (desks, articles, saved answers in SQLite),
  `sources.py` (links, feeds and text to articles, with an SSRF guard), `hub.py` (one
  SelfGraph per desk over one HydraDB connection pool, and the background ingest queue),
  `entities.py` (entity pages and connect), `main.py` (routes and rate limits).
- `web/` is the Next.js site: landing, desk, entity, connect, shared answer, benchmark.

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

`make help` lists every target. `make test` runs the unit tests with no key and no network
(the end-to-end product test also runs when a HydraDB node is up).

### Run the product locally

```bash
make hydradb-up
.venv/bin/uvicorn app.main:app --port 8000        # needs ANTHROPIC_API_KEY in .env
cd web && npm install && npm run dev              # http://localhost:3000
```

No key? `WIREPATH_EXTRACTION=regex WIREPATH_FAKE_LLM=1` runs the whole product with a
heuristic extractor and no model calls, for UI work.

### Deploy

One VM with Docker: `WIREPATH_HOST=<ip>.sslip.io make deploy` starts HydraDB, the API,
the site and HTTPS. Steps in [docs/DEPLOY.md](docs/DEPLOY.md).

## Repo layout

| Path | What |
|---|---|
| `bench/` | benchmark harness: data, split, ingest, both systems, runner, scorer, report |
| `results/` | per-question logs and reports |
| `app/` | product API: desks, sources, ingest queue, answers, entity pages |
| `web/` | Next.js site |
| `infra/` | Docker Compose for local dev and for production, HydraDB bug repro |
| `docs/` | plan, running guide, dev log, upstream notes |

## Upstream

We report what we find in SelfGraph and HydraDB in [docs/UPSTREAM.md](docs/UPSTREAM.md).
Running SelfGraph's own test suite on HydraDB found 10 tests that fail only there, because
CI never runs the suite on HydraDB. The fix is in
[docs/contrib/selfgraph-hydradb-ci.md](docs/contrib/selfgraph-hydradb-ci.md)
(issue [#1403](https://github.com/hydra-db/selfgraph/issues/1403), approved).

Building the ingest queue also found a HydraDB bug: after an unclean stop, a node on local
storage still answers `/readyz` but can no longer write. `infra/repro_hydradb_kill.sh`
shows it in three steps; the deploy gives HydraDB a long stop grace period and the API's
health check makes a real write because of it.

## License

MIT, see [LICENSE](LICENSE). MultiHop-RAG is ODC-BY; this repo downloads it and does not
redistribute it.
