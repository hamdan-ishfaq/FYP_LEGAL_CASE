"""One node of the master/standby setup (SDS 3.7, SRS FR-42, NFR-19).

Run the same command on every node that may serve the app, each with its own
--node name and --advertise address (where the other nodes and the workers reach
its hub port). The node that wins the etcd lease starts the app; the others copy
its case store and wait. When the master stops, the lease runs out and a standby
starts its own app within about --ttl seconds.

    FSTLEGAL_ADMIN_TOKEN=<shared secret> python scripts/ha_node.py \\
        --node vic --advertise http://192.168.137.10:8000 \\
        --etcd http://192.168.137.10:2379,http://192.168.137.1:2379

The chat and embedding model servers must already run on this node (scripts/serve.py).
Docs: docs/HA.md.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fstlegal.cluster.coord import Election, Etcd, pinned  # noqa: E402
from fstlegal.cluster.replica import Replicator  # noqa: E402
from fstlegal.service import STATE_FILES  # noqa: E402


def say(text: str) -> None:
    print(time.strftime("%H:%M:%S"), text, flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--node", required=True, help="this node's name")
    p.add_argument("--advertise", required=True, help="this node's hub URL, e.g. http://IP:8000")
    p.add_argument("--etcd", required=True, help="etcd client URLs, comma separated")
    p.add_argument("--ttl", type=int, default=15, help="seconds before a silent master is replaced")
    p.add_argument("--bootstrap", action="store_true",
                   help="this node's data is the current one: it may become master without "
                        "having copied from a master first (the first start of a new setup)")
    args = p.parse_args()
    token = os.environ.get("FSTLEGAL_ADMIN_TOKEN", "")
    if not token:
        p.error("set FSTLEGAL_ADMIN_TOKEN (the same secret on every node)")
    port = urlparse(args.advertise).port or 8000
    app: list[subprocess.Popen] = []

    nodes = {urlparse(u).hostname for u in [*args.etcd.split(","), args.advertise]}

    def master_url() -> str | None:
        who = election.leader()
        return pinned(who["url"], nodes) if who and who["node"] != args.node else None

    replicator = Replicator(master_url, token, STATE_FILES)

    def become_master() -> None:
        replicator.stop()
        say(f"{args.node}: elected master, starting the app (hub port {port})")
        env = {**os.environ, "FSTLEGAL_HUB_PORT": str(port), "FSTLEGAL_DIE_WITH_SUPERVISOR": "1"}
        app.append(subprocess.Popen([sys.executable, "-m", "fstlegal.webapp"], cwd=ROOT, env=env,
                                    stdin=subprocess.PIPE))  # the app exits if this pipe closes

    def become_standby() -> None:
        while app:
            proc = app.pop()
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        say(f"{args.node}: standby, copying the master's case store")
        replicator.start()

    election = Election(Etcd(args.etcd.split(",")), args.node, args.advertise, args.ttl,
                        on_elected=become_master, on_lost=become_standby,
                        eligible=lambda: args.bootstrap or replicator.last_ok > 0)
    say(f"{args.node}: joining; master is {election.leader()}")
    replicator.start()
    election.start()
    shown = ""
    try:
        while True:
            time.sleep(2)
            if not election.leading and replicator.last_error != shown:
                shown = replicator.last_error
                say(f"{args.node}: copy from the master failed: {shown}" if shown
                    else f"{args.node}: copying from the master works again")
            if election.leading and app and app[0].poll() is not None:
                say(f"{args.node}: the app stopped; handing the master role to another node")
                app.clear()
                election.resign()
    except KeyboardInterrupt:
        say(f"{args.node}: stopping")
    finally:
        election.stop()
        replicator.stop()
        for proc in app:
            proc.terminate()


if __name__ == "__main__":
    main()
