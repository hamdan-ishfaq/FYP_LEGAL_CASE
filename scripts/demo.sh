#!/usr/bin/env bash
# Start the whole demo: chat model, embedding model, browser app. Ctrl+C stops all of it.
#   scripts/demo.sh            app on http://127.0.0.1:8501
#   scripts/demo.sh --hub      also open port 8000 so trusted laptops can take jobs
#   scripts/demo.sh worker     in a second terminal (with --hub running): a trusted worker
# Instructions: docs/DEMO.md
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-$HOME/envs/main/bin/python}
[ -x "$PY" ] || PY=python3
LOG=data/demo; mkdir -p "$LOG"
say() { printf '\n== %s\n' "$*"; }
up() { curl -sf "http://127.0.0.1:$1/health" >/dev/null 2>&1; }

if [ "${1:-}" = worker ]; then
  TOKEN_FILE="$LOG/worker.token"
  if [ ! -s "$TOKEN_FILE" ]; then
    "$PY" -m fstlegal.cluster.hub add-device "demo-worker-$(date +%m%d%H%M%S)" \
      --cidr 127.0.0.0/8 | tail -1 > "$TOKEN_FILE"
    chmod 600 "$TOKEN_FILE"
  fi
  FSTLEGAL_TOKEN=$(cat "$TOKEN_FILE") exec "$PY" -m fstlegal.cluster.remote_worker \
    --hub http://127.0.0.1:8000 --name demo-worker
fi

say "Checking files"
"$PY" -c "import fstlegal, fastapi, uvicorn" 2>/dev/null || "$PY" -m pip install -q -e .
[ -x runtime/llama.cpp/b12588/llama-server ] || "$PY" scripts/fetch_runtime.py llama_cpp
[ -f runtime/models/Qwen__Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf ] || "$PY" scripts/fetch_runtime.py qwen3_8b
[ -f runtime/models/Qwen__Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf ] \
  || "$PY" scripts/fetch_runtime.py embedding
[ -f data/build/corpus.db ] || "$PY" -m fstlegal.corpus.build
[ -f data/build/structure.db ] || "$PY" -m fstlegal.corpus.structure
[ -f data/build/entities.db ] || echo "note: no entities.db (docs/DEMO.md, 'Rebuild from nothing')"
"$PY" scripts/demo_cases.py --reset     # SAMPLE hearings are dated relative to today

PIDS=()
trap 'kill "${PIDS[@]}" 2>/dev/null || true' EXIT
start() {  # role port [env assignments]
  local role=$1 port=$2; shift 2
  if up "$port"; then echo "$role: already running on :$port"; return; fi
  env "$@" "$PY" scripts/serve.py "$role" > "$LOG/$role.log" 2>&1 &
  PIDS+=($!)
  for _ in $(seq 180); do
    up "$port" && { echo "$role: ready on :$port"; return; }
    kill -0 "${PIDS[-1]}" 2>/dev/null || break
    sleep 1
  done
  echo "$role failed to start; last lines of $LOG/$role.log:"; tail -15 "$LOG/$role.log"; exit 1
}
say "Starting the models (first start takes about a minute)"
start chat 8080 CUDA_VISIBLE_DEVICES=0
start embedding 8081 CUDA_VISIBLE_DEVICES=        # CPU: the GPU is full with the chat model

say "Starting the app: http://127.0.0.1:8501  (Ctrl+C stops everything)"
export FSTLEGAL_RETRIEVAL=hybrid+graph FSTLEGAL_EMBED=http://127.0.0.1:8081
[ "${1:-}" = --hub ] && export FSTLEGAL_HUB_PORT=8000
"$PY" -m fstlegal.webapp
