#!/usr/bin/env bash
# Mid-eval evaluation runs, one after another on the same chat (8080) and embedding
# (8081) servers. Usage: scripts/mideval_runs.sh <pid of a run already going, or 0>
#   1. vanilla RAG (hybrid, no graph), 100 random judgments  (may already be running)
#   2. multi-part questions: one call vs the split route, 30 judgments
#   3. graph RAG with the same hybrid retrieval, 100 random judgments
set -u
cd "$(dirname "$0")/.."
source ~/envs/main/bin/activate
LOG=${LOG:-/tmp/mideval}; mkdir -p "$LOG"
if [ "${1:-0}" != 0 ]; then while kill -0 "$1" 2>/dev/null; do sleep 15; done; fi
echo "vanilla done $(date)" >> "$LOG/progress.txt"
python -m fstlegal.eval.multipart_check --sample 30 --seed 1 \
  --out docs/reports/multipart.json > "$LOG/multipart.log" 2>&1
echo "multipart done $(date)" >> "$LOG/progress.txt"
python -m fstlegal.eval.baseline_check --sample 100 --seed 1 --retrieval hybrid+graph \
  --embed-url http://127.0.0.1:8081 --out docs/reports/graph_rag_hybrid_headnotes.json \
  > "$LOG/graph_hybrid.log" 2>&1
echo "graph hybrid done $(date)" >> "$LOG/progress.txt"
