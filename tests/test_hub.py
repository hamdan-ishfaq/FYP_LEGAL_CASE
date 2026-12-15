import time

import pytest
from fastapi.testclient import TestClient

from fstlegal.cluster.hub import create_app, reap
from fstlegal.cluster.queue import JobQueue
from fstlegal.cluster.registry import Registry
from fstlegal.cluster.remote_worker import RemoteWorker
from fstlegal.llm.client import Completion


class Echo:
    def complete(self, messages, json_schema=None):
        return Completion(messages[-1]["content"].upper(), 10, 2, 0.0)


class Broken:
    def complete(self, messages, json_schema=None):
        raise ConnectionError("model server down")


def chat(text):
    return {"messages": [{"role": "user", "content": text}]}


@pytest.fixture
def hub():
    queue, registry = JobQueue(max_attempts=3), Registry(online_after=60)
    app = create_app(queue, registry, admin_token="admin-secret", claim_wait=0.1)
    return queue, registry, app


def client_for(app, token):
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


def test_only_trusted_devices_get_in(hub):
    queue, registry, app = hub
    token = registry.add_device("laptop-3050")
    assert TestClient(app).post("/jobs/claim").status_code == 401
    assert client_for(app, "not-a-token").post("/jobs/claim").status_code == 401
    assert client_for(app, token).post("/jobs/claim").json() == {"job": None}


def test_token_is_not_stored_and_names_are_unique():
    registry = Registry()
    token = registry.add_device("a")
    stored = registry.con.execute("SELECT token_hash FROM devices").fetchone()[0]
    assert token not in stored
    with pytest.raises(ValueError, match="already exists"):
        registry.add_device("a")
    with pytest.raises(ValueError):
        registry.add_device("b", allowed_cidr="not-a-network")


def test_device_can_be_limited_to_an_address_range():
    registry = Registry()
    token = registry.add_device("lab", allowed_cidr="192.168.1.0/24")
    assert registry.authenticate(token, "192.168.1.40")
    assert registry.authenticate(token, "10.0.0.5") is None
    assert registry.authenticate(token, None) is None


def test_revoked_device_is_refused_and_loses_its_jobs(hub):
    queue, registry, app = hub
    token = registry.add_device("w1")
    [job_id] = queue.submit("run", [chat("x")])
    c = client_for(app, token)
    assert c.post("/jobs/claim").json()["job"]["id"] == job_id
    registry.revoke("w1")
    assert c.post(f"/jobs/{job_id}/complete", json={"result": {}}).status_code == 401
    assert reap(queue, registry) == {"w1": 1}
    other = registry.add_device("w2")
    assert client_for(app, other).post("/jobs/claim").json()["job"]["id"] == job_id


def test_silent_device_loses_its_jobs_before_the_lease_runs_out(hub):
    queue, registry, app = hub
    registry.online_after = 0.05
    token = registry.add_device("w1")
    [job_id] = queue.submit("run", [chat("x")])
    assert client_for(app, token).post("/jobs/claim").json()["job"]["id"] == job_id
    time.sleep(0.1)  # w1 stops calling: laptop closed or left the network
    assert reap(queue, registry) == {"w1": 1}
    assert queue.claim("w2").id == job_id  # lease was still 120 s away


def test_device_listing_needs_the_admin_token(hub):
    queue, registry, app = hub
    token = registry.add_device("w1")
    c = client_for(app, token)
    c.post("/nodes/heartbeat", json={"info": {"gpu": "RTX 3050 4GB"}})
    assert c.get("/nodes").status_code == 403
    listing = TestClient(app).get("/nodes", headers={"X-Admin-Token": "admin-secret"}).json()
    assert listing[0]["name"] == "w1" and listing[0]["online"]
    assert listing[0]["info"] == {"gpu": "RTX 3050 4GB"}


def test_remote_worker_round_trip(hub):
    queue, registry, app = hub
    token = registry.add_device("w1")
    ids = queue.submit("run", [chat("one"), chat("two")])
    worker = RemoteWorker("http://hub", token, Echo(), client=client_for(app, token))
    assert worker.run_once() and worker.run_once() and not worker.run_once()
    assert [r["text"] for r in queue.wait(ids, timeout=2)] == ["ONE", "TWO"]


def test_failed_job_goes_to_another_device(hub):
    queue, registry, app = hub
    t1, t2 = registry.add_device("w1"), registry.add_device("w2")
    [job_id] = queue.submit("run", [chat("again")])
    assert RemoteWorker("http://hub", t1, Broken(), client=client_for(app, t1)).run_once()
    assert RemoteWorker("http://hub", t2, Echo(), client=client_for(app, t2)).run_once()
    assert queue.wait([job_id], timeout=2)[0]["text"] == "AGAIN"


def test_worker_stops_when_the_hub_stops_trusting_it(hub):
    queue, registry, app = hub
    token = registry.add_device("w1")
    registry.revoke("w1")
    worker = RemoteWorker("http://hub", token, Echo(), client=client_for(app, token))
    assert not worker.run_once() and worker.rejected


def test_worker_and_hub_over_a_real_socket():
    import socket

    from fstlegal.cluster.hub import serve_in_thread
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    queue, registry = JobQueue(), Registry()
    token = registry.add_device("laptop-3050", allowed_cidr="127.0.0.0/8")
    server = serve_in_thread(queue, registry, "127.0.0.1", port)
    try:
        for _ in range(100):  # wait for the server to come up
            if server.started:
                break
            time.sleep(0.05)
        worker = RemoteWorker(f"http://127.0.0.1:{port}", token, Echo(),
                              info={"gpu": "RTX 3050 4GB"}).start()
        ids = queue.submit("run", [chat(f"call {i}") for i in range(3)])
        assert [r["text"] for r in queue.wait(ids, timeout=30)] == [
            "CALL 0", "CALL 1", "CALL 2"]
        assert queue.worker_of(ids[0]) == "remote:laptop-3050"  # the job records who ran it
        assert registry.devices()[0]["online"]
        worker.stop()
    finally:
        server.should_exit = True


@pytest.mark.parametrize("name", ["local-1", "Local-hub", "a:b", "remote:x"])
def test_device_names_cannot_collide_with_local_workers(name):
    with pytest.raises(ValueError, match="cannot contain"):
        Registry().add_device(name)


def test_device_cannot_touch_a_local_workers_jobs(hub):
    queue, registry, app = hub
    token = registry.add_device("w1")
    [job_id] = queue.submit("run", [chat("x")])
    assert queue.claim("local-1").id == job_id  # the hub's own worker holds it
    c = client_for(app, token)
    assert c.post(f"/jobs/{job_id}/complete", json={"result": {"text": "forged"}}).json() == {
        "ok": False}
    assert reap(queue, registry) == {}  # a silent device does not release local jobs
    assert queue.worker_of(job_id) == "local-1"


def test_a_device_with_another_model_gets_no_jobs():
    registry = Registry()
    token = registry.add_device("a")
    app = create_app(JobQueue(), registry, model="Qwen3-8B.gguf", claim_wait=0.1)
    client = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    assert client.post("/jobs/claim").status_code == 409
    assert client.post("/jobs/claim", json={"info": {"model": "other"}}).status_code == 409
    ok = client.post("/jobs/claim", json={"info": {"model": "Qwen3-8B.gguf"}})
    assert ok.status_code == 200
