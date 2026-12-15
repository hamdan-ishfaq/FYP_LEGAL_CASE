"""Start one etcd member of the three that decide who the master is (docs/HA.md).

    python scripts/etcd_member.py --name hub  --ip 192.168.137.10 \\
        --cluster hub=192.168.137.10:2380,win1=192.168.137.1:2380,win2=192.168.137.1:2480

--client-port / --peer-port default to 2379 / 2380; give others when a node runs two members.
Needs runtime/etcd/etcd (Linux) or runtime/etcd/etcd.exe (Windows), release v3.5.17.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", required=True)
    p.add_argument("--ip", required=True, help="this node's address on the office network")
    p.add_argument("--cluster", required=True, help="name=ip:peer_port for all three members")
    p.add_argument("--client-port", type=int, default=2379)
    p.add_argument("--peer-port", type=int, default=2380)
    p.add_argument("--new", action="store_true", help="first start: create the cluster")
    args = p.parse_args()
    exe = ROOT / "runtime" / "etcd" / ("etcd.exe" if os.name == "nt" else "etcd")
    if not exe.exists():
        sys.exit(f"{exe} is missing: unpack the etcd v3.5.17 release there")
    peers = ",".join(f"{n}=http://{addr}" for n, addr in
                     (item.split("=", 1) for item in args.cluster.split(",")))
    cmd = [str(exe), "--name", args.name, "--data-dir", str(ROOT / "data" / "etcd" / args.name),
           "--listen-client-urls",
           f"http://{args.ip}:{args.client_port},http://127.0.0.1:{args.client_port}",
           "--advertise-client-urls", f"http://{args.ip}:{args.client_port}",
           "--listen-peer-urls", f"http://{args.ip}:{args.peer_port}",
           "--initial-advertise-peer-urls", f"http://{args.ip}:{args.peer_port}",
           "--initial-cluster", peers, "--initial-cluster-token", "fstlegal",
           "--initial-cluster-state", "new" if args.new else "existing"]
    print(" ".join(cmd), flush=True)
    sys.exit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
