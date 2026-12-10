#!/usr/bin/env bash
# RLM check with the base Qwen3-8B as the root (thinking on), the setup that completed
# before; run after overnight_checks.sh has written "dense done". Same 100 judgments.
set -u
cd "$(dirname "$0")/.."
source ~/envs/main/bin/activate
LOG=${LOG:-/tmp/overnight}
until grep -q "dense done" "$LOG/progress.txt"; do sleep 20; done
pkill -x llama-server; sleep 5
nohup runtime/llama.cpp/b12588/llama-server -m runtime/models/Qwen__Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf \
  --port 8080 -c 12288 -ngl 99 -np 1 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --jinja \
  > "$LOG/server_base.log" 2>&1 &
for _ in $(seq 180); do curl -sf localhost:8080/health >/dev/null && break; sleep 2; done
python -m fstlegal.eval.baseline_check --pipeline rlm --sample 100 --seed 1 \
  --out docs/reports/rlm_base_headnotes.json > "$LOG/rlm_base.log" 2>&1
pkill -x llama-server
echo "rlm base done $(date)" >> "$LOG/progress.txt"
