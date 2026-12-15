"""Who is the master right now?   python scripts/ha_status.py --etcd URL[,URL...]"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fstlegal.cluster.coord import Election, Etcd  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--etcd", required=True)
who = Election(Etcd(p.parse_args().etcd.split(",")), "status", "").leader()
print(f"master: {who['node']} at {who['url']}" if who else "no master (or etcd unreachable)")
