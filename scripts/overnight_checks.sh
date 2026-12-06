#!/usr/bin/env bash
# Runs the live-model checks one after another on the same 100 random judgments:
#   1. baseline (Qwen3-8B)   2. RLM (RLM-Qwen3-8B)   3. dense and hybrid retrieval
# Usage: scripts/overnight_checks.sh <pid of a baseline run already going, or 0>
set -u
cd "$(dirname "$0")/.."
source ~/envs/main/bin/activate
B=runtime/llama.cpp/b12588
M=runtime/models
LOG=${LOG:-/tmp/overnight}; mkdir -p "$LOG"

stop_server() { pkill -x llama-server; sleep 5; }
start_server() {  # model file, extra args...
  local model=$1; shift
  nohup $B/llama-server -m "$model" --port "$PORT" "$@" > "$LOG/server_$PORT.log" 2>&1 &
  for _ in $(seq 180); do curl -sf "localhost:$PORT/health" >/dev/null && return 0; sleep 2; done
  echo "server did not start" >&2; return 1
}

if [ "${1:-0}" != 0 ]; then while kill -0 "$1" 2>/dev/null; do sleep 15; done; fi
echo "baseline done $(date)" >> "$LOG/progress.txt"

stop_server; PORT=8080
start_server $M/mitkox__rlm-qwen3-8b-v0.1-Q4_K_M-GGUF/rlm-qwen3-8b-v0.1-q4_k_m.gguf \
  -c 12288 -ngl 99 -np 1 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --jinja
python -m fstlegal.eval.baseline_check --pipeline rlm --sample 100 --seed 1 \
  --out docs/reports/rlm_headnotes.json > "$LOG/rlm.log" 2>&1
echo "rlm done $(date)" >> "$LOG/progress.txt"

stop_server; PORT=8081
start_server $M/Qwen__Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf \
  -c 32768 -b 8192 -ub 8192 -ngl 99 -np 4 --embedding --pooling last
for extra in "" "--ignore-common 0.3"; do
  python -m fstlegal.eval.retrieval_eval --modes bm25 dense hybrid bm25+graph hybrid+graph \
    --embed-url http://127.0.0.1:8081 --embed-collections fst referred $extra \
    --out "docs/reports/retrieval_dense_headnotes${extra:+_specific}.json" >> "$LOG/dense.log" 2>&1
done
stop_server
echo "dense done $(date)" >> "$LOG/progress.txt"
