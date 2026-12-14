# Upstream notes: SelfGraph and HydraDB

What we hit while building Wirepath, what we did about it, and what we sent upstream.

## SelfGraph

We pin `selfgraph==0.3.0` from PyPI.

### Lesson: read the release you run, not an old fork

Our first notes listed two "gaps": no passage provenance in `retrieve`, and no way to skip
the preferences and decisions extraction passes. Both came from reading a fork last synced
on Nov 16. SelfGraph 0.3.0 already has both:

- `RetrievalResult.context_records` gives every record as `{kind, id, text, labels, n}`;
  passage ids are chunk ids. With `numbered=True` the result also carries `evidence`, and
  `graph.check_citations(answer, result)` checks an answer's citations with no LLM.
- `SelfGraph(..., llm_tasks={"preferences": {"enabled": False}, "decisions": {"enabled": False}})`
  turns off the two passes news does not need. That halves extraction calls on MultiHop-RAG
  (3,320 chunks: about 6,600 calls saved).

We use both. No issue needed.

### Running the SelfGraph test suite against HydraDB 0.5.0

To find real problems for a contribution, we ran SelfGraph's own suite with
`SELFGRAPH_TEST_STORE=hydradb` against a separate HydraDB 0.5.0 node, at upstream `ab2c77bb`.

- First run: 29 failed, 2,345 passed, 239 skipped (26 min, serial).
- 19 of the 29 also fail on Kuzu in our sandbox; with the extras CI installs
  (`tokenizer,code,...`) 18 of them pass, and the last one is our sandbox's `sitecustomize`.
- 10 fail on HydraDB only. Upstream CI never runs the suite on HydraDB, though it is now
  the default local store. Causes: six tests use Cypher outside HydraDB's subset, one
  depends on test order in the shared `default` namespace, and three message-limit tests
  were sized for an older row shape, so they no longer cross the 2 MiB cap.

Fix and issue text: [contrib/selfgraph-hydradb-ci.md](contrib/selfgraph-hydradb-ci.md).


### Observations

- Without a schema or `contradiction="llm"`, a newer `WORKS_AT` does not retire the older
  one; both stay current and `as_of` still separates them. Documented behaviour.
- Entity ids must start with the type's prefix (`newssource:` for `NewsSource`), and some
  prefixes are reserved (`source:`). Clear errors; cost us two quick retries.

## HydraDB

- 0.5.0 Docker image worked first try with the README recipe. On Linux the bind mounts
  must be owned by uid 10001; `make hydradb-up` does the `chown` inside a throwaway
  container, so no `sudo` is needed.
- Ingest throughput on one local node: about 0.45 articles/s with 4 workers, including
  about 100 `MENTIONS` edges per article.

### Bug: after an unclean stop, a node on local storage can no longer write

Found while building the product's ingest queue. Repro: `bash infra/repro_hydradb_kill.sh`.

| Step | Write |
|---|---|
| fresh node | ok |
| `docker restart` (clean stop) | ok |
| `docker kill` (SIGKILL), then start | **fails**, every time |

After the kill, `/readyz` answers 200 and reads work, but every write fails with
`internal query execution error`. The node logs, once per write:

```
object store error: Operation `put_opts` with mode `PutMode::Update` not yet implemented
by LocalFileSystem(file:///data).
```

So with `CLOUD_PROVIDER=local`, recovery after a crash takes a conditional update that the
local object store does not implement. A crash, an OOM kill or a power cut leaves the graph
read-only, and `/readyz` does not show it. It happened to us twice: once when the sandbox's
Docker daemon died, and once when the TypeScript test run got a node OOM-killed.

What Wirepath does about it: the API container stops HydraDB with SIGTERM and a long grace
period, and its health check runs a real write (see `/api/health`), so a read-only node is
reported instead of silently failing ingest.

### Memory: a long test run grew one node to about 15 GB

Running SelfGraph's whole TypeScript suite against one 0.5.0 node grew `graph-node` to about
15 GB resident, and the kernel OOM-killed it about 25 minutes in (16 GB machine, two more
nodes running). Not reduced to a small repro yet.

## Questions for maintainers (post in Discord)

1. Hackathon: MultiHop-RAG has no official test split. We fixed a seeded, stratified
   10% dev / 90% test split, committed before any test run. Is that acceptable?
2. Hackathon: the official MultiHop-RAG scorer counts an answer as correct if it shares
   one word with the gold answer. We report it plus a strict exact-match score. OK?
3. HydraDB: for a small public demo, is a single node on a VM with a local disk fine, or
   do you recommend S3/R2 as the store even at this size?
4. HydraDB: can SelfGraph `insert.text` calls run concurrently against one node, or
   should ingest be serial?
5. SelfGraph CI: HydraDB is the default local store, but the Python CI matrix does not run
   the suite on it. We have a fix ready (10 tests, all test-side, plus a CI job). Can we
   open the issue? (Issue: https://github.com/hydra-db/selfgraph/issues/1403)
6. HydraDB Cypher: `run_cypher` on 0.5.0 rejects `UNWIND` over a literal list and a bare
   `RETURN 1`. Are these on the roadmap, or should tools treat `MATCH ... RETURN` as the
   supported subset?
7. HydraDB (bug, repro attached): after a SIGKILL, a node with `CLOUD_PROVIDER=local` answers
   `/readyz` but every write fails with `put_opts ... PutMode::Update not yet implemented by
   LocalFileSystem`. A clean restart is fine. Is local storage meant for production, and
   should `/readyz` report a node that cannot write? Repro script:
   `infra/repro_hydradb_kill.sh` in our repo. Happy to open an issue wherever you prefer.
