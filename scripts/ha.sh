#!/usr/bin/env bash
# One master/standby node on Linux: the two model servers, then the election supervisor.
#   FSTLEGAL_ADMIN_TOKEN=<shared secret> scripts/ha.sh NODE http://MY_IP:8000 ETCD_URL[,ETCD_URL...]
# The supervisor starts the app only while this node holds the master lease. Docs: docs/HA.md
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-$HOME/envs/main/bin/python}
[ $# -eq 3 ] || { sed -n 2,4p "$0"; exit 2; }
: "${FSTLEGAL_ADMIN_TOKEN:?set the shared admin secret}"
LOG=data/demo; mkdir -p "$LOG"
up() { curl -sf "http://127.0.0.1:$1/health" >/dev/null 2>&1; }
PIDS=(); trap 'kill "${PIDS[@]}" 2>/dev/null || true' EXIT
start() {  # role port [env assignments]
  local role=$1 port=$2; shift 2
  up "$port" && { echo "$role: already running on :$port"; return; }
  env "$@" "$PY" scripts/serve.py "$role" > "$LOG/$role.log" 2>&1 &
  PIDS+=($!)
  for _ in $(seq 180); do up "$port" && { echo "$role: ready on :$port"; return; }; sleep 1; done
  echo "$role did not start; see $LOG/$role.log"; exit 1
}
start chat 8080 CUDA_VISIBLE_DEVICES=0
start embedding 8081 CUDA_VISIBLE_DEVICES=
export FSTLEGAL_RETRIEVAL=hybrid+graph FSTLEGAL_EMBED=http://127.0.0.1:8081
"$PY" scripts/ha_node.py --node "$1" --advertise "$2" --etcd "$3" ${FSTLEGAL_BOOTSTRAP:+--bootstrap}
