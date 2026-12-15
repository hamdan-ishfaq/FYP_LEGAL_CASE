"""Keep the standby's state files current (SDS 3.7, SRS FR-42).

The master serves a consistent copy of its case store and device list at
``/replica/<name>`` (admin token). The standby fetches them every few seconds and
swaps them in only when they changed, so a failover starts from the last copy.
Only the small state files travel; the public corpus is on every node already.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx


def snapshot(path: Path) -> bytes:
    """A consistent copy of a SQLite file, taken while the master keeps writing."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "copy.db"
        src, dst = sqlite3.connect(path), sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        return target.read_bytes()


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


class Replicator:
    def __init__(self, leader_url: Callable[[], str | None], admin_token: str,
                 files: dict[str, Path], every: float = 5.0, client: httpx.Client | None = None):
        self.leader_url, self.token, self.files, self.every = leader_url, admin_token, files, every
        self.client = client or httpx.Client(timeout=10)
        self.last_ok = 0.0  # when the last full pull worked
        self.last_error = ""  # why the last pull failed, "" if it worked
        self.changed = 0  # files replaced so far
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def pull(self) -> bool:
        """Fetch every file once. False if there is no master or it did not answer."""
        url = self.leader_url()
        if not url:
            self.last_error = "no master to copy from"
            return False
        try:
            for name, path in self.files.items():
                r = self.client.get(f"{url.rstrip('/')}/replica/{name}",
                                    headers={"X-Admin-Token": self.token})
                r.raise_for_status()
                if hashlib.sha256(r.content).hexdigest() == _digest(path):
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".incoming")
                tmp.write_bytes(r.content)
                os.replace(tmp, path)  # never a half-written file
                self.changed += 1
        except httpx.HTTPError as e:
            self.last_error = f"{type(e).__name__}: {e}"  # e.g. 403 when the admin secret differs
            return False
        self.last_error = ""
        self.last_ok = time.time()
        return True

    def start(self) -> Replicator:
        def loop() -> None:
            while not self._stop.wait(self.every):
                self.pull()

        self._stop.clear()
        self._thread = threading.Thread(target=loop, daemon=True, name="replicator")
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=15)
