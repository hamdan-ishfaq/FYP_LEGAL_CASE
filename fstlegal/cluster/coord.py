"""Who is the master: a lease in etcd (SDS 3.7, SRS FR-42, NFR-19).

Every node that could serve the app runs an ``Election``. The one that creates the
leader key holds a lease on it and renews it; if it stops renewing (crashed, cut off
from the network) the lease runs out, the key disappears and another node creates it.
A node that cannot renew within 70% of the lease stops acting as master by itself, so
two nodes never serve at the same time unless their clocks run very differently.

etcd is spoken to through its JSON gateway with httpx: no extra Python package.
Run etcd with an odd number of members (three); two members cannot tell a dead
partner from a cut cable, so they could not fail over safely.
"""

from __future__ import annotations

import base64
import json
import threading
import time
from collections.abc import Callable
from urllib.parse import urlparse

import httpx

LEADER_KEY = "/fstlegal/leader"
SAFE_FRACTION = 0.7  # give up the master role after this part of the lease without a renewal


def pinned(url: str | None, hosts: set[str]) -> str | None:
    """The master's URL, only if it is one of our own nodes. etcd has no login yet, so anyone
    on the network could write a different address there; we must not send a secret to it."""
    return url if url and urlparse(url).hostname in hosts else None


def die_with_supervisor() -> None:
    """Exit when the supervisor that started this app is gone (its pipe to us closes), so a
    killed ha_node can never leave an old master serving next to the new one."""
    import os
    import sys

    def watch() -> None:
        try:
            sys.stdin.buffer.read()  # blocks until the supervisor's end closes
        finally:
            os._exit(0)

    threading.Thread(target=watch, daemon=True, name="supervisor-watch").start()


class EtcdError(RuntimeError):
    """No etcd member could be reached (or it refused the request)."""


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


class Etcd:
    def __init__(self, endpoints: list[str], timeout: float = 2.0,
                 client: httpx.Client | None = None):
        if not endpoints:
            raise ValueError("give at least one etcd address")
        self.endpoints = [e.rstrip("/") for e in endpoints]
        self.client = client or httpx.Client(timeout=timeout)

    def _call(self, path: str, body: dict) -> dict:
        last: Exception | None = None
        for i, endpoint in enumerate(self.endpoints):
            try:
                r = self.client.post(endpoint + path, json=body)
                r.raise_for_status()
            except httpx.HTTPError as e:
                last = e
                continue
            self.endpoints.insert(0, self.endpoints.pop(i))  # ask the member that answered first
            return r.json()
        raise EtcdError(f"no etcd member answered: {last}")

    def grant(self, ttl: int) -> str:
        return self._call("/v3/lease/grant", {"TTL": ttl})["ID"]

    def keepalive(self, lease: str) -> int:
        """Seconds the lease now has left; 0 when it no longer exists."""
        reply = self._call("/v3/lease/keepalive", {"ID": lease})
        return int(reply.get("result", {}).get("TTL", 0))

    def revoke(self, lease: str) -> None:
        try:
            self._call("/v3/lease/revoke", {"ID": lease})
        except EtcdError:
            pass  # the lease then simply runs out

    def put_if_absent(self, key: str, value: str, lease: str) -> bool:
        reply = self._call("/v3/kv/txn", {
            "compare": [{"key": _b64(key), "target": "CREATE", "create_revision": "0",
                         "result": "EQUAL"}],
            "success": [{"request_put": {"key": _b64(key), "value": _b64(value),
                                         "lease": lease}}]})
        return bool(reply.get("succeeded"))

    def get(self, key: str) -> str | None:
        reply = self._call("/v3/kv/range", {"key": _b64(key)})
        kvs = reply.get("kvs") or []
        return base64.b64decode(kvs[0]["value"]).decode() if kvs else None


class Election:
    def __init__(self, etcd: Etcd, node: str, url: str, ttl: int = 15,
                 on_elected: Callable[[], None] | None = None,
                 on_lost: Callable[[], None] | None = None,
                 key: str = LEADER_KEY, clock: Callable[[], float] = time.monotonic,
                 eligible: Callable[[], bool] = lambda: True):
        self.etcd, self.node, self.url, self.ttl, self.key = etcd, node, url, ttl, key
        self.on_elected, self.on_lost, self.clock = on_elected, on_lost, clock
        self.eligible = eligible  # a node with no copy of the master's state must not take over
        self.leading = False
        self._lease = ""
        self._renewed = 0.0
        self._holdoff = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def leader(self) -> dict | None:
        """Who holds the role now: {"node": ..., "url": ...}, or None."""
        try:
            value = self.etcd.get(self.key)
        except EtcdError:
            return None
        return json.loads(value) if value else None

    def step(self) -> float:
        """One round of the loop. Returns the seconds to wait before the next."""
        if not self.leading:
            if self.clock() < self._holdoff or not self.eligible():
                return 1.0
            try:
                lease = self.etcd.grant(self.ttl)
                if self.etcd.put_if_absent(
                        self.key, json.dumps({"node": self.node, "url": self.url}), lease):
                    self.leading, self._lease, self._renewed = True, lease, self.clock()
                    if self.on_elected:
                        self.on_elected()
                    return self.ttl / 5
                self.etcd.revoke(lease)
            except EtcdError:
                pass
            return 2.0
        try:
            left = self.etcd.keepalive(self._lease)
        except EtcdError:
            left = None
        if left:
            self._renewed = self.clock()
        elif left == 0 or self.clock() - self._renewed > self.ttl * SAFE_FRACTION:
            self._lose()
        return self.ttl / 5

    def resign(self, pause: float = 30.0) -> None:
        """Give the role up now (the app on this node died) and let another node take it."""
        if self.leading:
            self.etcd.revoke(self._lease)
            self._lose()
        self._holdoff = self.clock() + pause

    def _lose(self) -> None:
        self.leading = False
        if self.on_lost:
            self.on_lost()

    def start(self) -> Election:
        def loop() -> None:
            while not self._stop.is_set():
                self._stop.wait(self.step())

        self._thread = threading.Thread(target=loop, daemon=True, name="election")
        self._thread.start()
        return self

    def stop(self) -> None:
        """Leave cleanly: hand the role over now instead of after the lease runs out."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if self.leading:
            self.etcd.revoke(self._lease)
            self._lose()
