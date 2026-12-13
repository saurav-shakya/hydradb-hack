# Upstream notes: SelfGraph and HydraDB

What we hit while building Wirepath, what we did about it, and what we sent upstream.

## SelfGraph

### 1. Retrieved passages have no provenance (issue to open, PR planned)

**Problem.** `graph.retrieve()` returns source passages only as plain text lines inside
`result.context`. `RetrievalResult` has no structured list of passages, so a caller cannot
tell which source (`source_id`), version, or chunk a passage came from, or when it took effect.
An app that must show "this answer came from these documents" cannot do it from the result.

**Workaround in Wirepath.** We re-chunk each article with SelfGraph's own `chunk_text`
(deterministic) and map passage text back to its article. Works, but it duplicates
SelfGraph internals and breaks if chunking settings change.

**Proposed change.** Add `passages: list[Passage]` to `RetrievalResult`, filled by
`_collect_passages`, each with `text`, `source_id`, `source_version`, `chunk_id`, `index`,
`event_time`, `metadata`, and the overlap `score`. `context` stays byte-for-byte the same,
so nothing breaks. Port to `typescript/` and extend the conformance pair.

Draft issue title: *retrieve: expose passages with their source, version, and chunk*

### 2. No way to choose which LLM extraction passes run (issue to open)

**Problem.** LLM extraction always runs four passes per chunk: entities, relations,
preferences, and decisions. For documents with no user preferences or decision traces
(news, filings, papers), half the LLM calls return nothing but are still paid for.
On MultiHop-RAG (3,320 chunks) that is about 6,600 wasted calls.

**Workaround in Wirepath.** Our `LLMClient.generate` answers the preferences and
decisions output models with empty lists without calling the model.

**Proposed change.** A `passes=` option on `SelfGraph(...)` and `insert.text(...)`
(default: all four, so no behaviour change), validated against the known pass names,
mirrored in the CLI (`--passes`), MCP, and TypeScript.

Draft issue title: *insert.text: let callers choose the extraction passes*

### 3. Observation, not a bug

Without a schema or `contradiction="llm"`, a newer `WORKS_AT` does not retire the older
one; both stay current and `as_of` still separates them. This is documented. We use
`event_time` on every article so `as_of` reads work.

## HydraDB

- 0.5.0 Docker image worked first try with the README recipe. On Linux the bind mounts
  must be owned by uid 10001; our `make hydradb-up` does the `chown` inside a throwaway
  container, so no `sudo` is needed.
- Ingest throughput on one local node: about 20 articles (2,000 entities and relations)
  in 4.6 s through SelfGraph.

## Questions for maintainers (post in Discord)

1. SelfGraph: are issues 1 and 2 welcome? We would like to open the PR for issue 1 first
   (it matters for any app that cites sources).
2. Hackathon: MultiHop-RAG has no official test split. We fixed a seeded, stratified
   10% dev / 90% test split, committed before any test run. Is that acceptable?
3. Hackathon: the official MultiHop-RAG scorer counts an answer as correct if it shares
   one word with the gold answer. We report it plus a strict exact-match score. OK?
4. HydraDB: for a small public demo, is a single node on a VM with a local disk fine, or
   do you recommend S3/R2 as the store even at this size?
5. HydraDB: can SelfGraph `insert.text` calls run concurrently against one node
   (auto-commit, independent writes), or should ingest be serial?
