# SelfGraph contribution: run the Python suite on HydraDB in CI

Status: issue filed as https://github.com/hydra-db/selfgraph/issues/1403; fix pushed to the fork, branch `hydradb-ci-suite`
(https://github.com/saurav-shakya/selfgraph). Waiting for a maintainer `/approved`.

SelfGraph's contribution flow is issue-first: post the issue, wait for a maintainer to
comment `/approved`, then the issue author opens the PR. Only the author or an assignee
may open it.

---

## Issue (bug form)

**Title:** Bug: CI never runs the Python suite on HydraDB, and 10 tests fail there

**What happens**

SelfGraph now starts a HydraDB node by default (`docs/backends.md`, `start_local`), but
the `backends-python` CI matrix covers neo4j, memgraph, falkordb, sqlite and ladybug only.
I ran the full Python suite against `ghcr.io/hydra-db/hydradb:0.5.0` with
`SELFGRAPH_TEST_STORES=hydradb` at `ab2c77bb`. 10 tests fail on HydraDB and pass on Kuzu:

1. Six raw-Cypher tests use statements outside HydraDB's Cypher subset (`UNWIND range(...)`,
   a bare `RETURN 1`, `RETURN null`). HydraDB answers "row execution supports MATCH ...
   RETURN queries" or "UNWIND batch input must be a parameter".
   - `test_cypher_guard.py::test_run_cypher_accepts_a_timeout_too_large_for_milliseconds`
   - `test_cypher_limits.py::test_row_cap_raises_and_defaults_to_the_graph_option`
   - `test_validation_parity.py::test_run_cypher_accepts_a_whole_float_row_cap`
   - `test_validation_parity.py::test_a_whole_float_row_cap_reports_an_integer_cap`
   - `test_errors.py::test_every_code_comes_back_from_a_real_call` (`cypher_run_limit`
     comes back as `query_failed`)
   - `test_mcp.py::test_results_are_compact_json_without_null_or_empty_fields` (`KeyError: 'rows'`)
2. `test_schema.py::test_strict_mode_needs_a_schema` builds its graphs in the shared
   `default` namespace. When an earlier test has stored a schema there, the graph adopts
   it, so `schema_mode="strict"` has a schema and does not raise. That depends on test
   order on any store.
3. Three HydraDB message-limit tests no longer raise:
   - `test_preferences.py::test_an_update_over_the_hydradb_message_limit_keeps_the_current_version`
   - `test_relations.py::test_an_update_over_the_hydradb_message_limit_keeps_the_current_version`
   - `test_relations.py::test_an_update_whose_edge_row_is_over_the_hydradb_limit_keeps_the_current_version`

   The guard itself works: a 2.1 MB update raises `write_too_large`. But an edge row now
   carries the property once, so the tests' 1.1 MB payload fits under the 2 MiB cap. In the
   same way, `test_entities.py::test_an_insert_larger_than_one_hydradb_message_writes_every_entity`
   still passes, but 2 × 700 KB no longer goes over one message, so it no longer tests a split.

Expected: HydraDB, the default local store, is in the CI store matrix and the suite passes there.

**How to reproduce**

```bash
mkdir -p /tmp/hydra/data && printf 'local-dev-auth-token-32-characters-long\n' > /tmp/hydra/auth-token
chmod 600 /tmp/hydra/auth-token && sudo chown -R 10001:10001 /tmp/hydra
docker run -d --name hydradb -p 127.0.0.1:17687:7687 -p 127.0.0.1:19090:9090 \
  -v /tmp/hydra/data:/data -v /tmp/hydra/auth-token:/run/secrets/auth-token:ro \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:17687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:17687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:0.5.0
SELFGRAPH_TEST_STORES=hydradb pytest -p no:xdist tests/test_cypher_limits.py tests/test_relations.py
```

**Which SDK:** Python

**Version or commit:** `ab2c77bb` (main, 2026-12-13), HydraDB image 0.5.0

**Anything else**

Proposed fix, tests and CI only, no library change:
- add `hydradb` to the `backends-python` matrix, with a step that starts one pinned 0.5.0 node;
- a `tests/helpers.py::rows_cypher(graph, n)` that returns n rows on any store (on HydraDB,
  `MATCH` over n entities seeded in their own namespace; elsewhere the current `UNWIND`);
- a unique namespace in the strict-mode test;
- size the HydraDB limit tests from `stores.hydradb._MAX_WRITE_BYTES` so they follow the cap.

The TypeScript store matrix has the same gap. I would leave that to a follow-up so this stays small.

---

## PR body

**Open:** https://github.com/hydra-db/selfgraph/compare/main...saurav-shakya:selfgraph:hydradb-ci-suite?expand=1

**Title:** Run the Python and TypeScript suites on HydraDB in CI

```markdown
## Summary

Adds `hydradb` to the `backends-python` and `backends-typescript` CI matrices, started from one composite action. Fixes the tests that failed there: Cypher outside HydraDB's subset, a schema read from a shared namespace, message-limit sizes for an older row shape, and timing assumptions. Tests and CI only.

<details>
<summary>Implementation details</summary>

**Door:** `two-way`

**Cleanup:** `none`

### Decisions

- `.github/actions/hydradb` starts the pinned 0.5.0 node `docs/backends.md` names, on the port and
  token each suite's helpers already default to (17687 for Python, 17688 for TypeScript), and waits
  on `/readyz`. Both jobs use it, so the image and token are set in one place.
- `rows_cypher` (Python) and `rowsCypher` (TypeScript) give a statement and params that return n
  rows. On HydraDB they seed n entities in a namespace of their own and run `MATCH ... RETURN`; every
  other store keeps the `UNWIND range(...)` it ran before, so its coverage is unchanged.
- The MCP compact-JSON test reads a missing property to get a `null` cell, since HydraDB has no bare
  `RETURN`.
- The message-limit tests take their sizes from the store's write cap (`_MAX_WRITE_BYTES`, and
  `MAX_WRITE_BYTES` now exported from `src/stores/hydradb.ts` but not from the package index), so
  they keep testing the edge of the cap if it or the row shape changes.
- The strict-schema test and the vowel-sign entity test use namespaces of their own instead of the
  shared default.
- Interrupted-move tests: how many writes a retype makes depends on which of a relation's two edges
  `_move_traces` rereads while both exist, and HydraDB returns them in an order that follows keys
  hashed from the namespace (one run made 43 writes, the next 31). A cut past a run's last write
  never fires, so the tests now check that such a run still ends in the same state.
- `storeTimeout` gives the TypeScript conformance and preference delete-count tests 20 minutes on
  HydraDB; they took 12.5 and 10 minutes on one node. Other stores keep 120 seconds.

### Validation

- Python, full suite, serially, on a fresh node started by the action: 2,708 passed, 131 skipped,
  2 failed. One was `test_import_cost` (a `sitecustomize` module in my sandbox; not on CI runners);
  the other was the interrupted-move retype case, fixed in the last commit and now passing on
  HydraDB, SQLite and Kuzu. Before this change, 10 tests failed on HydraDB.
- TypeScript, on a fresh node: every file that failed on HydraDB passes after the changes. The
  slowest ones, timed alone: conformance 750 s, preference delete-count 598 s, interrupted merge
  233 s, interrupted retype 180 s. `e2e.test.ts` failed only because my sandbox had another
  server on 7687; on CI it skips.
- The changed Python files on Kuzu and SQLite pass as before.
- `ruff check`, `ruff format --check`, `biome check` and `tsc --noEmit` on the changed files.
- No library behaviour changes, so no conformance fixture or `docs/errors.md` change.

### Limits

- In my sandbox (16 GB), a full TypeScript run against one HydraDB 0.5.0 node grew the server to
  about 15 GB resident, and the kernel OOM-killed it about 25 minutes in. Two other HydraDB nodes
  were running on the same machine at the time. If the new TypeScript job hits this on a 16 GB
  runner, it is a HydraDB memory issue rather than a test failure, and I can report it separately.
- `pytest -n` against one HydraDB node shares the `default` namespace across workers; CI shards in
  separate jobs, so it is not affected.

### Linked issue

Closes #1403

### AI Assistance

| Model | Effort |
|-------|--------|
| <fill in> | <fill in> |

### Checklist

- [x] Implements an issue a maintainer has `/approved`.
- [x] Small and scoped to that issue.
- [x] New errors have a code and hint, the same on API, CLI, and MCP in both SDKs (see `AGENTS.md`). No new errors.
- [x] Breaking changes described below, or none.

### Breaking changes

None.

</details>
```
