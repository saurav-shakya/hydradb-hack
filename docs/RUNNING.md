# Running Wirepath locally

Needs: Docker, `make`, [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`),
about 3 GB of disk for Python packages and the embedding model.

```bash
git clone https://github.com/saurav-shakya/hydradb-hack && cd hydradb-hack
make setup            # .venv with selfgraph 0.3.0, anthropic, faiss, sentence-transformers
make hydradb-up       # HydraDB 0.5.0 in Docker on 127.0.0.1:7687
make data             # MultiHop-RAG, pinned revision, checksums verified
make test             # unit + HydraDB integration tests (no key needed)
```

## Path A: rebuild everything with your own key

```bash
cp .env.example .env  # put ANTHROPIC_API_KEY=... in .env (never commit it)
make llm-check        # one tiny call; prints the model and token counts
make ingest           # LLM extraction of 609 articles into HydraDB (about $20, 30-60 min)
make cache-pack       # wirepath-cache.tar.gz: every LLM reply, for reruns and sharing
```

`make ingest` is resumable: if it stops, run it again and it skips finished articles.

## Path B: reuse our cache (free, no key, offline)

Download `wirepath-cache.tar.gz` from the repo's GitHub Releases into the repo root, then:

```bash
make cache-unpack
WIREPATH_OFFLINE=1 make ingest   # rebuilds the identical graph from cached replies
WIREPATH_OFFLINE=1 make eval     # every number in results/, from cached replies
```

With `WIREPATH_OFFLINE=1` any request missing from the cache fails loudly instead of
calling the API, so you know the numbers come from the recorded runs.
