#!/usr/bin/env bash
# Mid-eval evaluation runs, one after another on the chat (8080) and embedding (8081)
# servers, all stopped at DEADLINE (default 08:45 tomorrow).
# Usage: scripts/mideval_runs.sh <pid of a run already going, or 0>
# Long inputs: 100 random FST judgments whose own case file is 15k+ characters, with
# hybrid retrieval throughout so the graph is the only difference between vanilla and graph.
# Every run saves its rows as it goes (<out>.partial.json), so a stopped run keeps them.
set -u
cd "$(dirname "$0")/.."
source ~/envs/main/bin/activate
LOG=${LOG:-/tmp/mideval}; mkdir -p "$LOG"
DEADLINE=${DEADLINE:-$(date -d "tomorrow 08:45" +%s)}
E8081="--embed-url http://127.0.0.1:8081"
step() {  # name, then the command; skipped or cut short at the deadline
  local name=$1; shift
  local left=$(( DEADLINE - $(date +%s) ))
  if [ "$left" -le 60 ]; then echo "$name skipped: deadline $(date)" >> "$LOG/progress.txt"; return; fi
  timeout "$left" "$@" > "$LOG/$name.log" 2>&1
  echo "$name done (exit $?) $(date)" >> "$LOG/progress.txt"
}
if [ "${1:-0}" != 0 ]; then while kill -0 "$1" 2>/dev/null; do sleep 15; done; fi
echo "vanilla done $(date)" >> "$LOG/progress.txt"
BC="python -m fstlegal.eval.baseline_check --long --sample 100 --seed 1"
step long_srlm    $BC --pipeline srlm --retrieval hybrid+graph $E8081 --out docs/reports/long_srlm.json
step long_closed  $BC --pipeline closed --out docs/reports/long_closed.json
step long_vanilla $BC --retrieval hybrid $E8081 --out docs/reports/long_vanilla.json
step long_graph   $BC --retrieval hybrid+graph $E8081 --out docs/reports/long_graph.json
step rehearsal    scripts/cluster_rehearsal.sh
step multipart    python -m fstlegal.eval.multipart_check --sample 100 --seed 1 \
  --out docs/reports/multipart.json
echo "ALL DONE $(date)" >> "$LOG/progress.txt"
