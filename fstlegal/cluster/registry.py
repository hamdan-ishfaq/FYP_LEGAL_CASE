"""The list of trusted devices (Decision D-005).

A laptop can take jobs only if the hub's owner added it here. Adding a device
makes a random token, shown once; only its SHA-256 hash is stored. The device
sends the token with every request. A device can also be limited to an address
range (``allowed_cidr``), so a stolen token does not work from another network,
and can be revoked at any time. A device counts as online while it keeps calling
the hub; once it has been quiet for ``online_after`` seconds the hub takes its
jobs back (see ``hub.reap``).
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    name TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    allowed_cidr TEXT,
    revoked INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    last_seen REAL,
    last_address TEXT,
    info TEXT NOT NULL DEFAULT '{}'
);
"""


@dataclass
class Device:
    name: str
    allowed_cidr: str | None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Registry:
    def __init__(self, path: str | Path = ":memory:", online_after: float = 45.0):
        self.online_after = online_after
        self._lock = threading.Lock()
        self.con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(_SCHEMA)

    def add_device(self, name: str, allowed_cidr: str | None = None) -> str:
        """Trust a new device and return its token. The token is not stored."""
        name = name.strip()
        if not name:
            raise ValueError("a device needs a name")
        if ":" in name or name.lower().startswith("local"):
            # the hub's own workers are "local-N" and remote leases are "remote:<name>";
            # a device must never be able to share a lease owner with either
            raise ValueError("a device name cannot contain ':' or start with 'local'")
        if allowed_cidr:
            ipaddress.ip_network(allowed_cidr, strict=False)  # fail now, not at connect time
        token = secrets.token_urlsafe(32)
        with self._lock:
            try:
                self.con.execute(
                    "INSERT INTO devices (name, token_hash, allowed_cidr, created) "
                    "VALUES (?, ?, ?, ?)", (name, _hash(token), allowed_cidr, time.time()))
            except sqlite3.IntegrityError as e:
                raise ValueError(f"a device named {name!r} already exists") from e
        return token

    def revoke(self, name: str) -> bool:
        with self._lock:
            cur = self.con.execute("UPDATE devices SET revoked = 1 WHERE name = ?", (name,))
        return cur.rowcount == 1

    def authenticate(self, token: str, address: str | None) -> Device | None:
        """The device this token belongs to, or None if the token is unknown, the device
        was revoked, or it called from outside its allowed address range."""
        with self._lock:
            row = self.con.execute(
                "SELECT name, allowed_cidr, revoked FROM devices WHERE token_hash = ?",
                (_hash(token),)).fetchone()
        if row is None or row["revoked"]:
            return None
        if row["allowed_cidr"]:
            try:
                if ipaddress.ip_address(address or "") not in ipaddress.ip_network(
                        row["allowed_cidr"], strict=False):
                    return None
            except ValueError:
                return None
        return Device(row["name"], row["allowed_cidr"])

    def touch(self, name: str, address: str | None = None, info: dict | None = None) -> None:
        with self._lock:
            self.con.execute(
                "UPDATE devices SET last_seen = ?, last_address = COALESCE(?, last_address), "
                "info = COALESCE(?, info) WHERE name = ?",
                (time.time(), address, json.dumps(info) if info is not None else None, name))

    def devices(self) -> list[dict]:
        now = time.time()
        with self._lock:
            rows = self.con.execute("SELECT * FROM devices ORDER BY name").fetchall()
        return [{"name": r["name"], "revoked": bool(r["revoked"]),
                 "allowed_cidr": r["allowed_cidr"], "address": r["last_address"],
                 "online": (not r["revoked"] and r["last_seen"] is not None
                            and now - r["last_seen"] < self.online_after),
                 "last_seen": r["last_seen"], "info": json.loads(r["info"])} for r in rows]

    def silent_devices(self) -> list[str]:
        """Devices that are revoked or have not been heard from lately."""
        return [d["name"] for d in self.devices() if not d["online"]]
