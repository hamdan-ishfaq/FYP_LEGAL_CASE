"""A worker for a laptop that is not the hub: it connects out to the hub, takes
model-call jobs and runs them on its own local model server (D-001, D-005).

Run on the worker laptop, with its llama-server already running:

    python -m fstlegal.cluster.remote_worker --hub http://HUB_ADDRESS:8000 \\
        --token <the token printed by `hub add-device`> --llm http://127.0.0.1:8080

The token can also be given as the environment variable FSTLEGAL_TOKEN. If the
hub is unreachable the worker keeps trying, so starting it before the hub is fine.
"""

from __future__ import annotations

import argparse
import os
import threading
import time
from collections.abc import Callable

import httpx

from ..llm.client import ChatClient
from .queue import Job
from .worker import run_job

NODE_BEAT = 10.0  # seconds between "I am here" messages; the hub drops a device after ~45


class RemoteWorker:
    def __init__(self, hub_url: str, token: str, llm: ChatClient, info: dict | None = None,
                 job_beat: float = 30.0, claim_timeout: float = 40.0,
                 client: httpx.Client | None = None,
                 find_hub: Callable[[], str | None] | None = None):
        self.llm, self.info, self.job_beat = llm, info or {}, job_beat
        self.token, self.claim_timeout, self.find_hub = token, claim_timeout, find_hub
        self.hub_url = hub_url.rstrip("/")
        self.client = client or self._connect(self.hub_url)
        self.done = 0
        self.rejected = False  # the hub no longer trusts this device
        self.refused = ""  # why the hub will not give this device jobs, e.g. another model
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def _connect(self, url: str) -> httpx.Client:
        return httpx.Client(base_url=url, headers={"Authorization": f"Bearer {self.token}"},
                            timeout=self.claim_timeout)

    def _follow_master(self) -> None:
        """The hub did not answer: ask etcd who the master is now (FR-42) and move there."""
        url = (self.find_hub() or "").rstrip("/") if self.find_hub else ""
        if url and url != self.hub_url:
            print(f"master is now {url}", flush=True)
            self.hub_url, self.client = url, self._connect(url)

    def _post(self, path: str, body: dict | None = None) -> dict | None:
        try:
            r = self.client.post(path, json=body or {})
        except httpx.HTTPError:
            self._follow_master()
            return None  # hub unreachable: the caller tries again
        if r.status_code == 401:
            self.rejected = True
            self._stop.set()
            return None
        if r.status_code == 409:
            self.refused = r.json().get("detail", "refused by the hub")
            self._stop.set()
            return None
        r.raise_for_status()
        return r.json()

    def run_once(self) -> bool:
        """Ask the hub for a job and run it. Returns whether a job was taken."""
        reply = self._post("/jobs/claim", {"info": self.info})
        if not reply or not reply["job"]:
            return False
        j = reply["job"]
        job = Job(j["id"], "", j["kind"], j["payload"], j["attempts"])
        beat = threading.Event()

        def heartbeat() -> None:
            while not beat.wait(self.job_beat):
                self._post(f"/jobs/{job.id}/heartbeat")

        threading.Thread(target=heartbeat, daemon=True).start()
        try:
            result = run_job(self.llm, job)
        except Exception as e:  # any failure: let the hub give the job to another device
            self._post(f"/jobs/{job.id}/fail", {"error": f"{type(e).__name__}: {e}"})
        else:
            if self._post(f"/jobs/{job.id}/complete", {"result": result}):
                self.done += 1
        finally:
            beat.set()
        return True

    def _presence(self) -> None:
        while not self._stop.is_set():
            self._post("/nodes/heartbeat", {"info": self.info})
            self._stop.wait(NODE_BEAT)

    def _loop(self) -> None:
        while not self._stop.is_set():
            if not self.run_once():
                self._stop.wait(1.0)

    def start(self) -> RemoteWorker:
        for target in (self._presence, self._loop):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)
        return self

    def stop(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hub", help="hub address, e.g. http://192.168.1.10:8000")
    parser.add_argument("--etcd", help="etcd addresses, comma separated: follow the master "
                                       "when it changes (instead of, or together with, --hub)")
    parser.add_argument("--token", default=os.environ.get("FSTLEGAL_TOKEN"))
    parser.add_argument("--llm", default="http://127.0.0.1:8080", help="local llama-server")
    parser.add_argument("--name", help="shown in the node list (optional)")
    args = parser.parse_args()
    if not args.token:
        parser.error("give --token or set FSTLEGAL_TOKEN")
    if not (args.hub or args.etcd):
        parser.error("give --hub or --etcd")
    find_hub = None
    if args.etcd:
        from urllib.parse import urlparse

        from .coord import Election, Etcd, pinned
        nodes = {urlparse(e).hostname for e in args.etcd.split(",")}  # the cluster's own nodes
        election = Election(Etcd(args.etcd.split(",")), "worker", "")
        find_hub = lambda: pinned((election.leader() or {}).get("url"), nodes)  # noqa: E731
        args.hub = args.hub or find_hub()
        while not args.hub:
            print("waiting for a master in etcd", flush=True)
            time.sleep(3)
            args.hub = find_hub()
    llm = ChatClient(args.llm)
    while not (model := llm.model_name()):  # the hub refuses a device with no model (FR-22)
        print(f"waiting for the model server at {args.llm}", flush=True)
        time.sleep(3)
    worker = RemoteWorker(args.hub, args.token, llm,
                          info={"model": model, "label": args.name or ""},
                          find_hub=find_hub).start()
    print(f"worker connected to {args.hub}; Ctrl+C to stop", flush=True)
    try:
        while not (worker.rejected or worker.refused):
            time.sleep(1)
        print(worker.refused or
              "the hub does not trust this device (token revoked, wrong, or wrong network)")
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop()
    print(f"{worker.done} jobs done")


if __name__ == "__main__":
    main()
