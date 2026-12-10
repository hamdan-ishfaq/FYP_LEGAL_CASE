"""Check the cluster end to end: open the hub, wait for trusted laptops, run multi-part
questions through the split route, and report which device ran each part and how long it
took. Unplug a worker mid-run to see its jobs go back to the queue and finish elsewhere.

On the hub (the chat server running):
    python scripts/cluster_check.py --port 8000 --wait-devices 1 --local-workers 1
On each worker laptop:
    python -m fstlegal.cluster.remote_worker --hub http://HUB_ADDRESS:8000 --token <token>

Writes a JSON report (``--out``) with every part's worker and seconds.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

QUESTIONS = [
    "1. Can a civil servant be removed from service without a regular inquiry when he denies "
    "the charge?\n2. Is an appeal to the Service Tribunal filed 40 days after the departmental "
    "appeal was decided within time?",
    "1. Can promotion be deferred because performance evaluation reports are incomplete through "
    "the department's own fault?\n2. Is promotion a vested right of a civil servant?",
    "1. Does service as a work-charged employee before regularisation count towards pension?"
    "\n2. Can a pension be reduced after retirement without notice to the pensioner?",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--wait-devices", type=int, default=0,
                        help="wait until this many trusted devices are online")
    parser.add_argument("--local-workers", type=int, default=1,
                        help="workers on this laptop's own model server (0: remote only)")
    parser.add_argument("--rounds", type=int, default=1, help="times to run the questions")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    os.environ["FSTLEGAL_HUB_PORT"] = str(args.port)
    os.environ["FSTLEGAL_LOCAL_WORKERS"] = str(args.local_workers)
    from fstlegal.service import Service
    svc = Service.start()
    print(f"hub listening on port {args.port}", flush=True)
    while sum(d["online"] for d in svc.registry.devices()) < args.wait_devices:
        print("waiting for devices:", [d["name"] for d in svc.registry.devices()
                                       if d["online"]] or "none online", flush=True)
        time.sleep(5)

    runs = []
    for r in range(args.rounds):
        for q in QUESTIONS:
            out = svc.router.run(q, route="split")
            row = {"round": r + 1, "question": q, "seconds": round(out.seconds, 1),
                   "workers": out.workers, "tokens": out.tokens,
                   "claims": sum(len(v) for v in out.brief.sections.values())
                   if out.brief else 0}
            runs.append(row)
            print(f"{row['seconds']:6.1f}s  parts run by {out.workers}", flush=True)
    report = {"devices": svc.registry.devices(), "queue": svc.queue.stats(), "runs": runs}
    print(json.dumps(report["queue"], indent=2))
    if args.out:
        args.out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    for w in svc.workers:
        w.stop()


if __name__ == "__main__":
    main()
