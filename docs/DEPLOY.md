# Deploy Wirepath

One VM runs everything: HydraDB, the API, the site, and Caddy for HTTPS. Only ports 80 and
443 are open to the internet; HydraDB and the API are reachable on the Docker network only.

```
internet ──► Caddy :443 ──► web (Next.js) ──/api/*──► api (FastAPI) ──Bolt──► hydradb
                                                         │
                                          .wirepath/ (desks, answers)   .hydradb/store (graph)
```

## What you need

- A Linux VM with Docker: 2 vCPU and 4 GB RAM is enough for the demo desk plus a few dozen
  user desks (Hetzner CX22, DigitalOcean 4 GB, or similar). Ports 80 and 443 open.
- An Anthropic API key. Set a monthly spend limit on it in the Anthropic console: anyone with
  the link can ask questions and add sources (rate limits below).
- A hostname. No domain? Use `<your-ip-with-dashes>.sslip.io`, which resolves to your IP, and
  Caddy gets a real certificate for it.

## Steps

```bash
# on the VM
curl -fsSL https://get.docker.com | sh
git clone https://github.com/saurav-shakya/hydradb-hack.git && cd hydradb-hack

cp .env.example .env
#   ANTHROPIC_API_KEY=sk-ant-...
#   HYDRADB_TOKEN=$(openssl rand -hex 24)      any 32+ characters

# optional but recommended: the LLM cache from the release, so the demo graph builds for free
curl -LO https://github.com/saurav-shakya/hydradb-hack/releases/download/cache-v1/wirepath-cache.tar.gz
make cache-unpack

WIREPATH_HOST=$(curl -s https://ifconfig.me | tr . -).sslip.io make deploy
make deploy-ingest     # builds the 609-article demo desk; resumable; about 25 minutes
```

Then open `https://<WIREPATH_HOST>`. `https://<WIREPATH_HOST>/api/health` should say
`"writable": true` and, after `deploy-ingest`, `"demo_graph_populated": true`.

Without the cache, `deploy-ingest` calls the API for every chunk of the 609 articles; the
one-time cost is in `results/` once the benchmark has run.

## Limits (set in `.env`)

| Variable | Default | What |
|---|---|---|
| `WIREPATH_ASKS_PER_HOUR` | 40 | questions per IP per hour |
| `WIREPATH_SOURCES_PER_HOUR` | 20 | add-source requests per IP per hour |
| `WIREPATH_MAX_ARTICLES` | 60 | articles per desk |
| `WIREPATH_MAX_ARTICLES_PER_DAY` | 400 | articles ingested per day across the deploy |
| `WIREPATH_INGEST_WORKERS` | 2 | articles ingested at once |

## Operating it

- `make deploy-logs` follows every service's log.
- `make deploy-stop` stops the stack. **Never `docker kill` HydraDB**: a node on local storage
  that is killed instead of stopped answers `/readyz` but can no longer write
  (`infra/repro_hydradb_kill.sh`, docs/UPSTREAM.md). Compose gives it two minutes to stop,
  and `/api/health` returns 503 with `"writable": false` if it ever happens.
- Back up `.hydradb/store` (the graph) and `.wirepath/` (desks and saved answers) with the
  stack stopped.
- Update: `git pull && WIREPATH_HOST=... make deploy`.

## Tested

The stack was brought up with `WIREPATH_HOST=localhost`: the site and API over HTTPS
through Caddy, a desk created, three articles ingested, a question answered, then
`make deploy-stop` and start again. The desk, its graph, and the saved answer were all still
there, and HydraDB still accepted writes.
