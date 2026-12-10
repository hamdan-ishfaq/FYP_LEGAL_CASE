#!/usr/bin/env bash
# Rehearse the two-laptop setup on one laptop: a "remote" worker connects to the hub over
# HTTP with a device token, like the 3050 laptop will. All parts must go to it, since the
# hub runs no local worker. The device is revoked at the end.
# Usage: scripts/cluster_rehearsal.sh [file whose "graph hybrid done" line to wait for]
set -u
cd "$(dirname "$0")/.."
source ~/envs/main/bin/activate
LOG=${LOG:-/tmp/mideval}; mkdir -p "$LOG"
if [ -n "${1:-}" ]; then until grep -q "graph hybrid done" "$1" 2>/dev/null; do sleep 20; done; fi
python -m fstlegal.cluster.hub revoke rehearsal-laptop >/dev/null 2>&1
NAME=rehearsal-$(date +%s)
TOKEN=$(python -m fstlegal.cluster.hub add-device "$NAME" --cidr 127.0.0.0/8 | tail -1)
python scripts/cluster_check.py --port 8000 --wait-devices 1 --local-workers 0 \
  --out docs/reports/cluster_rehearsal.json > "$LOG/rehearsal.log" 2>&1 &
HUB=$!
sleep 30
FSTLEGAL_TOKEN=$TOKEN python -m fstlegal.cluster.remote_worker --hub http://127.0.0.1:8000 \
  --name "$NAME" > "$LOG/rehearsal_worker.log" 2>&1 &
WORKER=$!
wait $HUB
kill $WORKER 2>/dev/null
python -m fstlegal.cluster.hub revoke "$NAME"
echo "rehearsal done $(date)" >> "$LOG/progress.txt"
