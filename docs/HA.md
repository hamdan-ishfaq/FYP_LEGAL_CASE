# Master and standby (SRS FR-42, NFR-19)

Two laptops that can both serve the app, and etcd to decide which one does. The master
holds a lease in etcd and renews it; if it stops (crash, power, cable), the lease runs out
and the standby starts its own app. Workers ask etcd where the master is and follow it.

## What runs where (our two laptops)

| | hub laptop (Linux, 192.168.137.10) | worker laptop (Windows, 192.168.137.1) |
|---|---|---|
| etcd members | `hub` (2379/2380) | `win1` (2379/2380) and `win2` (2479/2480) |
| model servers | chat 8080, embedding 8081 | chat 8080, embedding 8081 |
| `ha_node.py` | node `hub` | node `win` |
| after failover | stops serving | serves the app and the hub on :8000 |

**Why three etcd members, and why two sit on the Windows laptop.** etcd needs a majority.
Two members cannot tell a dead partner from a cut cable, so they could never fail over
safely. With three, the master laptop can die and the other two members still agree. The
price with two laptops: if the Windows laptop dies, the hub laptop has one of three
members, loses the majority, and gives up the master role after about 10 seconds. A client
site uses three machines (SDS 3.7) and has no such weakness.

## Start

Same secret on both nodes (`FSTLEGAL_ADMIN_TOKEN`, any long random string).

Hub laptop:

    python scripts/etcd_member.py --new --name hub --ip 192.168.137.10 \
        --cluster hub=192.168.137.10:2380,win1=192.168.137.1:2380,win2=192.168.137.1:2480
    FSTLEGAL_ADMIN_TOKEN=... scripts/ha.sh hub http://192.168.137.10:8000 \
        http://192.168.137.10:2379,http://192.168.137.1:2379,http://192.168.137.1:2479

Windows laptop (two etcd members in two windows, then the node):

    python scripts\etcd_member.py --new --name win1 --ip 192.168.137.1 --cluster <same list>
    python scripts\etcd_member.py --new --name win2 --ip 192.168.137.1 --client-port 2479 --peer-port 2480 --cluster <same list>
    python scripts\ha_node.py --node win --advertise http://192.168.137.1:8000 --etcd <same three URLs>

Start the three etcd members within a minute of each other the first time; later starts
use no `--new`. Workers: `remote_worker --etcd <the three URLs> --name ...` instead of `--hub`.

A node may become master only after it has copied a master's state once, so an empty standby
can never take over and overwrite the real case store and device list. The first master of a
new cluster starts with `--bootstrap` (`FSTLEGAL_BOOTSTRAP=1 scripts/ha.sh ...`). A failed copy
is printed with its reason ("copy from the master failed").

## Check it

    python scripts/ha_status.py --etcd <the three URLs>      # who is master

Stop the master (Ctrl+C on `ha.sh`, or pull its power): the standby prints
"elected master, starting the app" within about the lease time (15 s by default; measured
6.3 s with a 6 s lease on a local three-member cluster) and the workers print "master is now ...".

## What is copied, and what is not

- Copied every 5 s from the master to the standby: the case store (`cases.db`) and the device
  list with token hashes (`registry.db`), through `/replica/<name>` with the admin token.
- Not copied: the public corpus and models (every node has them), queued model calls (an
  unfinished call is asked again after its lease runs out), the browser session.

## Limits (say these out loud)

- The replication link is plain HTTP on the office network with a shared admin token, and the
  copied case store is not encrypted. TLS and the encrypted store are FYDP-II.
- The app listens on 127.0.0.1 (no logins yet), so after a failover the lawyer opens the app on
  the standby laptop. A shared address for lawyers needs logins first (FYDP-II).
- etcd has no login or TLS yet, and its ports are open to the office network (bound to the
  node's address, not to every interface). Someone on that network could write a false master
  address or stop the election (a denial of service). The standby and the workers only follow
  an address whose host is one of the cluster's own nodes, so a secret is never sent elsewhere.
  etcd login and TLS between nodes are FYDP-II.
- A master that is killed without warning keeps its app running until its own check notices the
  lost lease (about 10 s); the standby only starts after the lease expired (15 s), so they do
  not overlap with the default settings.
## Rehearsed on two real laptops (2026-12-15)

| Test | Result |
|---|---|
| Two-part question, one part per laptop | Both parts done, 352 s (the 4 GB laptop is slower) |
| Master stopped cleanly | Standby serving in about 1 s |
| Master killed (crash) | Standby serving in 16 to 18 s; the old master's app exited by itself |
| Worker laptop follows the master | Yes, both directions, no restart |

Two faults found and fixed: an old master's app left running after its supervisor was killed
(two masters), and an empty standby taking over and overwriting the device list and cases.
Not rehearsed: the Windows laptop dying (the hub laptop then loses the etcd majority), a
third node, TLS.
