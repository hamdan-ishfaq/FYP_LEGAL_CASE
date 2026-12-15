"""Master election on etcd and the standby's copy of the state files (SRS FR-42)."""

import base64
import json
import sqlite3

import httpx
from fastapi.testclient import TestClient

from fstlegal.cluster.coord import Election, Etcd, EtcdError, pinned
from fstlegal.cluster.hub import create_app
from fstlegal.cluster.queue import JobQueue
from fstlegal.cluster.registry import Registry
from fstlegal.cluster.replica import Replicator


class FakeEtcd:
    """The few JSON-gateway calls the election uses, kept in memory."""

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.leases: dict[str, set[str]] = {}
        self.down = False
        self.next_id = 1

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("etcd is down")
        body = json.loads(request.content)
        path = request.url.path
        if path == "/v3/lease/grant":
            lid = str(self.next_id)
            self.next_id += 1
            self.leases[lid] = set()
            return httpx.Response(200, json={"ID": lid, "TTL": str(body["TTL"])})
        if path == "/v3/lease/keepalive":
            return httpx.Response(200, json={"result": {"TTL": "15"} if body["ID"] in self.leases
                                             else {}})
        if path == "/v3/lease/revoke":
            self.expire(body["ID"])
            return httpx.Response(200, json={})
        if path == "/v3/kv/txn":
            key = body["compare"][0]["key"]
            if key in self.kv:
                return httpx.Response(200, json={})
            put = body["success"][0]["request_put"]
            self.kv[key] = put["value"]
            self.leases[put["lease"]].add(key)
            return httpx.Response(200, json={"succeeded": True})
        if path == "/v3/kv/range":
            value = self.kv.get(body["key"])
            return httpx.Response(200, json={"kvs": [{"value": value}]} if value else {})
        return httpx.Response(404)

    def expire(self, lease: str) -> None:
        for key in self.leases.pop(lease, set()):
            self.kv.pop(key, None)

    def client(self) -> Etcd:
        transport = httpx.MockTransport(self.handler)
        return Etcd(["http://etcd"], client=httpx.Client(transport=transport))


def node(fake: FakeEtcd, name: str, events: list, clock=lambda: 0.0) -> Election:
    return Election(fake.client(), name, f"http://{name}:8000", ttl=15, clock=clock,
                    on_elected=lambda: events.append(f"{name} elected"),
                    on_lost=lambda: events.append(f"{name} lost"))


def test_only_one_node_becomes_master_and_others_can_see_who():
    fake, events = FakeEtcd(), []
    a, b = node(fake, "a", events), node(fake, "b", events)
    a.step()
    b.step()
    assert (a.leading, b.leading) == (True, False)
    assert events == ["a elected"]
    assert b.leader() == {"node": "a", "url": "http://a:8000"}


def test_standby_takes_over_when_the_masters_lease_runs_out():
    fake, events = FakeEtcd(), []
    a, b = node(fake, "a", events), node(fake, "b", events)
    a.step()
    b.step()
    fake.expire(a._lease)  # a crashed: nobody renewed
    b.step()
    assert b.leading and b.leader()["node"] == "b"
    a.step()  # a comes back: it learns the lease is gone and stops acting as master
    assert not a.leading
    assert events == ["a elected", "b elected", "a lost"]


def test_master_stops_by_itself_when_it_cannot_reach_etcd_for_too_long():
    fake, events, now = FakeEtcd(), [], [0.0]
    a = node(fake, "a", events, clock=lambda: now[0])
    a.step()
    fake.down = True
    now[0] = 5.0
    a.step()
    assert a.leading  # a short outage is tolerated: the lease still holds
    now[0] = 11.0  # more than 70% of the 15 s lease without a renewal
    a.step()
    assert not a.leading and events == ["a elected", "a lost"]


def test_resign_hands_the_role_over_and_waits_before_trying_again():
    fake, events, now = FakeEtcd(), [], [0.0]
    a, b = node(fake, "a", events, clock=lambda: now[0]), node(fake, "b", events)
    a.step()
    a.resign(pause=30)
    b.step()
    assert b.leading
    fake.expire(b._lease)
    a.step()  # still paused
    assert not a.leading
    now[0] = 31.0
    a.step()
    assert a.leading


def test_unreachable_etcd_is_an_error_not_a_crash():
    fake = FakeEtcd()
    fake.down = True
    try:
        fake.client().grant(15)
    except EtcdError:
        return
    raise AssertionError("expected EtcdError")


def make_state(path, rows):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS cases (name TEXT)")
    con.execute("DELETE FROM cases")
    con.executemany("INSERT INTO cases VALUES (?)", [(r,) for r in rows])
    con.commit()
    con.close()


def names(path):
    con = sqlite3.connect(path)
    try:
        return [r[0] for r in con.execute("SELECT name FROM cases ORDER BY name")]
    finally:
        con.close()


def test_the_standby_copies_the_masters_state_and_only_replaces_changed_files(tmp_path):
    master_db = tmp_path / "master" / "cases.db"
    master_db.parent.mkdir()
    make_state(master_db, ["Case A"])
    app = create_app(JobQueue(), Registry(tmp_path / "r.db"), admin_token="secret",
                     replicate={"cases.db": master_db})
    web = TestClient(app)
    assert web.get("/replica/cases.db").status_code == 403
    assert web.get("/replica/cases.db", headers={"X-Admin-Token": "secret"}).status_code == 200
    assert web.get("/replica/other.db", headers={"X-Admin-Token": "secret"}).status_code == 404

    mine = tmp_path / "standby" / "cases.db"
    rep = Replicator(lambda: "http://testserver", "secret", {"cases.db": mine}, client=web)
    assert rep.pull() and names(mine) == ["Case A"] and rep.changed == 1
    assert rep.pull() and rep.changed == 1  # nothing new: the file is left alone
    make_state(master_db, ["Case A", "Case B"])
    assert rep.pull() and names(mine) == ["Case A", "Case B"] and rep.changed == 2


def test_replication_reports_failure_when_there_is_no_master(tmp_path):
    rep = Replicator(lambda: None, "secret", {"cases.db": tmp_path / "c.db"})
    assert rep.pull() is False


def test_keys_travel_as_base64_in_the_gateway_format():
    fake = FakeEtcd()
    e = fake.client()
    lease = e.grant(15)
    assert e.put_if_absent("/k", "v", lease)
    assert not e.put_if_absent("/k", "w", lease)
    assert base64.b64encode(b"/k").decode() in fake.kv and e.get("/k") == "v"


def test_a_master_address_outside_our_nodes_is_never_used():
    nodes = {"192.168.137.10", "192.168.137.1"}
    assert pinned("http://192.168.137.1:8000", nodes) == "http://192.168.137.1:8000"
    assert pinned("http://evil.example:8000", nodes) is None
    assert pinned(None, nodes) is None


def test_the_app_exits_when_its_supervisor_disappears():
    import subprocess
    import sys
    import time
    code = ("import time;from fstlegal.cluster.coord import die_with_supervisor;"
            "die_with_supervisor();time.sleep(60)")
    child = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE)
    time.sleep(1)
    assert child.poll() is None  # alive while the supervisor's pipe is open
    child.stdin.close()  # the supervisor died
    assert child.wait(timeout=10) == 0


def test_a_node_without_a_copy_of_the_state_never_takes_over():
    fake, events = FakeEtcd(), []
    has_copy = [False]
    b = Election(fake.client(), "b", "http://b:8000", ttl=15, eligible=lambda: has_copy[0],
                 on_elected=lambda: events.append("b elected"))
    b.step()
    assert not b.leading and fake.kv == {}  # nobody holds the role, and b did not grab it
    has_copy[0] = True
    b.step()
    assert b.leading
