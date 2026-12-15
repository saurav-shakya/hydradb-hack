# Wirepath: every number in results/ comes from these targets.
SHELL := /bin/bash
PY ?= .venv/bin/python
HYDRA_IMAGE := ghcr.io/hydra-db/hydradb:0.5.0
HYDRA_TOKEN ?= local-development-token-32-bytes
COMPOSE := docker compose -f infra/docker-compose.yml

.PHONY: help setup hydradb-up hydradb-down hydradb-check

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-16s %s\n", $$1, $$2}'

setup: ## create .venv and install Python deps
	uv venv --python 3.12 .venv
	uv pip install --python .venv/bin/python -r requirements.txt

hydradb-up: ## start a local HydraDB node (Docker); data kept in .hydradb/store
	@mkdir -p .hydradb/store
	@test -f .hydradb/auth-token || printf '%s\n' '$(HYDRA_TOKEN)' > .hydradb/auth-token
	@chmod 600 .hydradb/auth-token
	@# the image runs as uid 10001; hand it the store and token (no sudo needed)
	@docker run --rm --user root --entrypoint chown -v "$$PWD/.hydradb:/x" $(HYDRA_IMAGE) -R 10001:10001 /x
	$(COMPOSE) up -d
	@for i in $$(seq 1 60); do curl -fsS http://127.0.0.1:9090/readyz >/dev/null 2>&1 && echo "HydraDB ready" && exit 0; sleep 1; done; echo "HydraDB did not become ready"; $(COMPOSE) logs --tail 50; exit 1

hydradb-down: ## stop HydraDB (data is kept)
	$(COMPOSE) down

hydradb-check: ## smoke test: SelfGraph writes and reads through HydraDB
	$(PY) -m bench.smoke_hydradb

.PHONY: data split
data: ## download MultiHop-RAG (pinned revision, checksums verified)
	$(PY) -m bench.data download

split: ## regenerate bench/split.json (seeded; committed, normally not needed)
	$(PY) -m bench.data split

.PHONY: llm-check test
llm-check: ## one tiny real Anthropic call (needs ANTHROPIC_API_KEY)
	$(PY) -m bench.llm

test: ## unit tests (no key, no network)
	$(PY) -m pytest -q tests

.PHONY: ingest ingest-regex
ingest: ## build the news graph in HydraDB with LLM extraction (needs ANTHROPIC_API_KEY)
	$(PY) -m bench.ingest --extraction llm

ingest-regex: ## build a no-LLM graph for local tests
	$(PY) -m bench.ingest --extraction regex --namespace multihop-regex

CACHE_TAR := wirepath-cache.tar.gz
.PHONY: cache-pack cache-unpack
cache-pack: ## pack the LLM response cache + ingest logs for a GitHub release
	tar czf $(CACHE_TAR) bench/cache/llm.sqlite bench/cache/ingest-*.jsonl bench/cache/ingest-cost-*.json
	@ls -lh $(CACHE_TAR)

cache-unpack: ## unpack a downloaded cache (makes ingest and eval free and offline)
	tar xzf $(CACHE_TAR)

.PHONY: api
api: ## run the Wirepath API on :8000
	.venv/bin/uvicorn app.main:app --port 8000 --reload

K ?= 6
BUDGET ?= 3000
.PHONY: dev-rag dev-graph dev-hybrid
dev-rag: ## RAG on the dev split (K=6 by default)
	$(PY) -m bench.run --system rag --split dev --k $(K)

dev-graph: ## graph on the dev split (BUDGET=3000 by default)
	$(PY) -m bench.run --system graph --split dev --budget $(BUDGET)

dev-hybrid: ## graph + RAG on the dev split
	$(PY) -m bench.run --system hybrid --split dev --k $(K) --budget $(BUDGET)

.PHONY: eval eval-dev
eval: data hydradb-up ## rerun every number: build graph (cached), run frozen systems on test, write report
	$(PY) -m bench.ingest --extraction llm
	$(PY) -m bench.evaluate --split test

eval-dev: ## the same frozen systems on the dev split
	$(PY) -m bench.evaluate --split dev

# Production: one VM with Docker. See docs/DEPLOY.md.
PROD := docker compose -f infra/docker-compose.prod.yml
.PHONY: deploy deploy-ingest deploy-logs deploy-stop
deploy: ## start HydraDB, API, web and HTTPS on this machine (needs .env and WIREPATH_HOST)
	@test -f .env || (echo "copy .env.example to .env and fill it in first"; exit 1)
	@test -n "$(WIREPATH_HOST)" || (echo "set WIREPATH_HOST, e.g. WIREPATH_HOST=203-0-113-7.sslip.io"; exit 1)
	@mkdir -p .hydradb/store .wirepath bench/cache
	@grep -E '^HYDRADB_TOKEN=.{32,}' .env >/dev/null || (echo "set HYDRADB_TOKEN in .env (32+ characters)"; exit 1)
	@grep -E '^HYDRADB_TOKEN=' .env | cut -d= -f2- | tr -d '\n' > .hydradb/auth-token && chmod 600 .hydradb/auth-token
	@docker run --rm --user root --entrypoint chown -v "$$PWD/.hydradb:/x" $(HYDRA_IMAGE) -R 10001:10001 /x
	WIREPATH_HOST=$(WIREPATH_HOST) $(PROD) up -d --build
	@echo "Wirepath is starting at https://$(WIREPATH_HOST)"

deploy-ingest: ## build the demo graph on the deployed node (free with the release cache unpacked)
	$(PROD) exec api python -m bench.ingest --extraction llm --workers 2

deploy-logs: ## follow the deployed stack's logs
	$(PROD) logs -f --tail 100

deploy-stop: ## stop the stack cleanly (HydraDB gets two minutes to shut down)
	$(PROD) stop
