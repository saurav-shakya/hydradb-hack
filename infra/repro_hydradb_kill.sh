#!/usr/bin/env bash
# Repro: after an unclean stop (SIGKILL), a HydraDB 0.5.0 node on local storage reads but
# cannot write. Every write fails with "internal query execution error", and the node logs
#   object store error: Operation `put_opts` with mode `PutMode::Update` not yet implemented
#   by LocalFileSystem(file:///data)
# /readyz still answers 200. A clean `docker restart` does not trigger it.
#
#   bash infra/repro_hydradb_kill.sh        (needs docker and .venv with selfgraph)
set -euo pipefail
IMAGE=ghcr.io/hydra-db/hydradb:0.5.0
PORT=${PORT:-17699}
ADMIN=$((PORT + 2000))
TOKEN=local-dev-auth-token-32-characters-long
NAME=hydradb-kill-repro
DIR=$(mktemp -d)
mkdir -p "$DIR/data" && printf '%s' "$TOKEN" > "$DIR/auth-token"
docker run --rm --user root --entrypoint chown -v "$DIR:/x" "$IMAGE" -R 10001:10001 /x
docker rm -f "$NAME" >/dev/null 2>&1 || true

docker run -d --name "$NAME" -p "127.0.0.1:$PORT:7687" -p "127.0.0.1:$ADMIN:9090" \
  -v "$DIR/data:/data" -v "$DIR/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR="127.0.0.1:$PORT" -e GRAPH_BOLT_NODE_ADDRESSES="node-0=127.0.0.1:$PORT" \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true "$IMAGE" >/dev/null

ready() { for _ in $(seq 90); do curl -fsS "127.0.0.1:$ADMIN/readyz" >/dev/null 2>&1 && return; sleep 1; done; echo "not ready"; exit 1; }
write() {
  .venv/bin/python - "$PORT" "$TOKEN" "$1" <<'EOF'
import asyncio, sys
from selfgraph import HydraDBStore, SelfGraph
port, token, name = sys.argv[1:]
async def main():
    async with SelfGraph(store=HydraDBStore(f"bolt://127.0.0.1:{port}", auth=("neo4j", token)), namespace="repro") as g:
        for attempt in range(90):  # the cell can take a while to open after a start
            try:
                await g.entities.create(name, "Thing")
                print(f"  write {name!r}: ok"); return
            except Exception as exc:
                last = exc
                await asyncio.sleep(1)
        print(f"  write {name!r}: FAILED: {str(last)[:160]}")
asyncio.run(main())
EOF
}

ready; echo "1. fresh node"; write first
docker restart "$NAME" >/dev/null; ready; echo "2. after a clean restart"; write second
docker kill "$NAME" >/dev/null; docker start "$NAME" >/dev/null; ready; echo "3. after SIGKILL (readyz: $(curl -s -o /dev/null -w '%{http_code}' "127.0.0.1:$ADMIN/readyz"))"; write third
echo "node log:"; docker logs "$NAME" 2>&1 | grep -o 'Operation `put_opts`[^"]*' | sort | uniq -c
docker rm -f "$NAME" >/dev/null
