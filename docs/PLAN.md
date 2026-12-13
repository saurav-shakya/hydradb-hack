# Build plan: graph-backed news and intel Q&A

Working name: **Threadline** (can change). Tagline: *Ask the news. See the thread.*

Hackathon window: Dec 13, 09:00 IST to Dec 15, 09:00 IST.

## 1. What we are building

Analysts paste or connect a news feed. Threadline turns it into a versioned knowledge
graph: people, companies, products, events, and who-did-what-when. Every answer comes
with the **path through the graph** and the **source articles** it relied on, and you
can ask the question **as of a date** ("what did we know on Oct 15?").

Stack:

| Layer | Choice |
|---|---|
| Graph DB | HydraDB 0.5.0 (`ghcr.io/hydra-db/hydradb`), Bolt on 7687 |
| Text to graph | SelfGraph 0.3.0 (`selfgraph[llm]`, `HydraDBStore`) |
| LLM (both systems) | Anthropic `claude-haiku-4-5`, same prompt template |
| Baseline embeddings | `BAAI/bge-base-en-v1.5`, local and free, FAISS flat index |
| API | FastAPI (Python 3.12) |
| Web | Next.js on Vercel |
| Hosting | API + HydraDB in Docker on a small VM (Fly.io / Railway / Render) |

## 2. Benchmark: MultiHop-RAG (COLM 2024)

- Source: `huggingface.co/datasets/yixuantt/MultiHopRAG` (license ODC-BY).
- Corpus: 609 news articles (Sep to Dec 2023, about 1.06M words), with title, source, date, url.
- Queries: 2,556 with gold answers and evidence lists.
  - inference 816, comparison 856, temporal 583, null 301.
- Why it fits: every question needs 2 to 4 articles joined by an entity or a date.
  That is the work a graph does and top-k chunk search does not.

### Split (no tuning on test)

The dataset ships one evaluation set and no official train or test split. We fix it once:

- `bench/split.py` with seed `20261213`, stratified by `question_type`.
- **dev**: 10% (about 256 questions). The only set we look at while building.
- **test**: 90% (about 2,300). Run once after the freeze commit. The hash of the frozen
  config is written into every result file.

### Systems compared (same text, same LLM, same answer prompt)

| System | Retrieval |
|---|---|
| `rag` | Chunk articles (same chunker for all), bge embeddings, top-k cosine, metadata header (title, source, date) on every chunk |
| `graph` | SelfGraph `retrieve` over HydraDB: seed entities, walk relations, return source passages + relation lines |
| `graph+rag` | Graph context fused with the RAG chunks (ablation, to show what the graph adds) |

`k` for RAG is chosen on dev from {4, 6, 8, 10}. The best value is kept, so the baseline
gets a fair shot.

### Metrics (in `results/report.md`)

- Accuracy per question type and overall, scored with the official MultiHop-RAG evaluation rules (checked against their repo)
  (gold answer matched against the model answer, normalized), plus a 95% bootstrap CI.
- Retrieval recall: share of gold evidence articles present in the context.
- Cost per question in USD (from `usage` tokens x list price) and one-time ingest cost.
- Latency per question: p50 and p95 for retrieval and end to end.
- Null queries: refusal accuracy (answers "Insufficient information" when it should).

`make eval` reruns everything. LLM calls are cached on disk by request hash, so a rerun
is free and gives the same numbers; `make eval FRESH=1` rebuilds them.

## 3. Where the graph should win, and how we make it real

1. **Inference / bridging**: "Who is the person reported by Fortune and TechCrunch to...".
   Entity nodes join facts across articles; the walk brings both passages.
2. **Comparison**: "Did The Verge and Wired both report X?". Source and Article nodes plus
   `REPORTED_BY` edges keep passages tied to who said them.
3. **Temporal**: "Was X reported before Y?". Every article is inserted with
   `event_time = published_at`. Relations carry it. The answer path shows dates.
4. **Null**: `check_answerable` and an empty or weak walk lead to "Insufficient information"
   instead of a confident guess.

## 4. Repo layout

```
app/            FastAPI: /ask, /graph/path, /ingest, /health
web/            Next.js: ask box, answer, path graph, sources, as-of date slider
bench/          download, split, ingest, rag_baseline, graph_system, run, score, report
bench/cache/    LLM response cache (git-ignored; tarball published as a release asset)
results/        JSON + report.md from the frozen test run
infra/          docker-compose.yml (hydradb + api), Fly/Railway config
docs/           PLAN.md, ARCHITECTURE.md, GTM.md, CHALLENGES.md
Makefile        setup, hydradb-up, ingest, eval, dev, deploy
```

## 5. Timeline (IST)

| When | Milestone |
|---|---|
| Sun 12:30 to 16:00 | Repo skeleton, HydraDB in Docker, SelfGraph connected, 20-article ingest end to end |
| Sun 16:00 to 21:00 | Bench harness: loader, split, chunker, RAG baseline, scorer, cost and latency log |
| Sun 21:00 to Mon 03:00 | Full ingest with Haiku 4.5 (cached), graph system, dev runs |
| Mon 03:00 to 11:00 | Improve retrieval on dev only: source/date nodes, temporal handling, null handling |
| Mon 11:00 | **Freeze commit.** Run test once. Write report, including losses |
| Mon 11:00 to 20:00 | Product: API + web UI (path graph, sources, as-of), deploy |
| Mon 20:00 to Tue 02:00 | GTM doc, X article draft, launch video, SelfGraph OSS PR |
| Tue 02:00 to 07:00 | Walkthrough video (you record), polish README, final checks |
| Tue 09:00 | Submit |

## 6. Commit plan (about 45 real commits, each a working step)

Setup: skeleton and license; Makefile and compose; HydraDB up and health check; SelfGraph
smoke test; config and env loading.
Bench: dataset download with checksums; stratified split; chunker; LLM client with cache
and cost tracking; RAG index; RAG answerer; scorer; latency and cost log; report writer;
`make eval`.
Graph: ingest pipeline; article/source/date nodes; resumable ingest; graph retriever;
answer prompt with path; null handling; temporal handling; hybrid ablation; dev results.
Freeze: frozen config + hash; test run; results and report.
Product: FastAPI endpoints; path extraction; Next.js app; graph view; sources panel; as-of
slider; feed ingest of user URLs; deploy configs; live URL.
Docs: README; ARCHITECTURE; CHALLENGES; GTM; demo script.

## 7. Go-to-market (short)

- **Who**: PR and comms teams (media monitoring), buy-side and VC analysts,
  corporate intel and due diligence, newsroom researchers.
- **Pain**: today they read 50 articles or trust a chatbot that cites the wrong one.
  Incumbents (Meltwater, Cision) sell mentions and sentiment, not "how is X connected to Y
  and since when".
- **Wedge**: a shareable answer with the path and sources, and "as of" a date for audits.
- **Pricing test**: Free (public news, 20 questions/day), Pro $49/seat/month (own feeds,
  alerts when a fact changes), Team $299/month (shared graph, API).

## 8. Fair play

- No prompt, k, or threshold change after the freeze commit.
- Dev set only for development; test run once, logs committed.
- RAG baseline gets the same metadata, the same LLM, the same prompt, and its best dev `k`.
- Report every question type, including the ones where RAG wins.
