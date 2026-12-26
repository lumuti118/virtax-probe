#!/usr/bin/env bash
# vxlab demo: prove the ephemeral cluster is real Virtax, not a mock.
# network -> disk from OCI image -> machine -> write state -> capture point
# -> fork from the point (egress none, restated explicitly) -> the two
# machines diverge from the same instant -> timings as JSON.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck disable=SC1091
source .virtax-env
t0=$(date +%s.%N)
stamp() { python3 -c "import time;print(f'{time.time()-$t0:.2f}')"; }
id() { jq -r '.id // .machine.id // .disk.id // .point.id'; }

NET=$(vx network create --name vxlab --json | id)
BOOT=$(vx disk from-image docker.io/library/busybox:1.37 --name vxlab-boot --json | id)
vx disk wait "$BOOT" >/dev/null
M=$(vx machine create "$BOOT" --name vxlab-a --net "eth0=$NET" --egress eth0=none \
      --wait --json -- sleep 3600 | id)
vx machine exec "$M" -- sh -c 'echo origin > /state.txt; hostname' 
POINT=$(vx machine capture "$M" --json | id)
vx point wait "$POINT" >/dev/null
COPY=$(vx disk copy "$(vx point get "$POINT" --json | jq -r '.disks[] | select(.name=="boot") | .disk')" --json | id)
vx disk wait "$COPY" >/dev/null
M2=$(vx machine create "$COPY" --point "$POINT" --name vxlab-b --net "eth0=$NET" \
       --egress eth0=none --wait --json | id)

# Same instant, then diverge: each machine must keep its own write.
vx machine exec "$M"  -- sh -c 'echo A >> /state.txt'
vx machine exec "$M2" -- sh -c 'echo B >> /state.txt'
A=$(vx machine exec "$M"  -- cat /state.txt)
B=$(vx machine exec "$M2" -- cat /state.txt)
echo "machine A state:"; echo "$A"
echo "machine B state:"; echo "$B"
[ "$A" = "$(printf 'origin\nA')" ] && [ "$B" = "$(printf 'origin\nB')" ] \
  || { echo "FAIL: fork did not diverge cleanly"; exit 1; }

python3 - <<EOF
import json
print(json.dumps({"ok": True, "seconds": float("$(stamp)"),
  "network": "$NET", "machine_a": "$M", "point": "$POINT", "machine_b": "$M2",
  "state_a": """$A""", "state_b": """$B"""}, indent=2))
EOF
echo "DEMO PASS"
