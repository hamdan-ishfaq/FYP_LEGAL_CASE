"""A lawyer's active cases, their hearings and the analysis documents made from them.

One SQLite file (D-011): next to the corpus, nothing leaves the machine. Dates are ISO
strings (``YYYY-MM-DD``) so they sort and compare as text.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from datetime import date, timedelta
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "workflow" / "cases.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    number TEXT NOT NULL DEFAULT '',
    court TEXT NOT NULL DEFAULT 'Federal Service Tribunal',
    client TEXT NOT NULL DEFAULT '',
    papers TEXT NOT NULL DEFAULT '',
    closed INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    remind_days INTEGER NOT NULL DEFAULT 3
);
CREATE TABLE IF NOT EXISTS hearings (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    remarks TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS hearings_case ON hearings(case_id, date);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    case_id INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    hearing_id INTEGER REFERENCES hearings(id) ON DELETE SET NULL,
    created REAL NOT NULL,
    route TEXT NOT NULL,
    markdown TEXT NOT NULL
);
"""


def _iso(d: str | date) -> str:
    return (d if isinstance(d, date) else date.fromisoformat(d)).isoformat()


class CaseStore:
    def __init__(self, path: str | Path = DEFAULT_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.con = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(_SCHEMA)
        if "remind_days" not in {r["name"] for r in self.con.execute("PRAGMA table_info(cases)")}:
            self.con.execute("ALTER TABLE cases ADD COLUMN remind_days INTEGER NOT NULL DEFAULT 3")

    def _do(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            return self.con.execute(sql, params)

    # cases
    def add_case(self, title: str, number: str = "", court: str = "Federal Service Tribunal",
                 client: str = "", papers: str = "") -> int:
        if not title.strip():
            raise ValueError("a case needs a title")
        return self._do("INSERT INTO cases (title, number, court, client, papers, created) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (title.strip(), number.strip(), court.strip(), client.strip(), papers,
                         time.time())).lastrowid

    def update_case(self, case_id: int, **fields) -> None:
        allowed = {"title", "number", "court", "client", "papers", "closed", "remind_days"}
        if not fields or set(fields) - allowed:
            raise ValueError(f"can update only {sorted(allowed)}")
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._do(f"UPDATE cases SET {cols} WHERE id = ?", (*fields.values(), case_id))

    def case(self, case_id: int) -> dict | None:
        row = self._do("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        return dict(row) if row else None

    def cases(self, today: str | date | None = None, include_closed: bool = False) -> list[dict]:
        """Every case with its previous and next hearing dates, soonest next hearing first;
        cases with no hearing ahead come last."""
        t = _iso(today or date.today())
        rows = self._do(
            "SELECT c.*, "
            "(SELECT MAX(date) FROM hearings h WHERE h.case_id = c.id AND h.date < ?) AS previous,"
            "(SELECT MIN(date) FROM hearings h WHERE h.case_id = c.id AND h.date >= ?) AS next "
            "FROM cases c WHERE c.closed = 0 OR ? "
            "ORDER BY next IS NULL, next, c.title", (t, t, int(include_closed))).fetchall()
        return [dict(r) for r in rows]

    def upcoming(self, days: int = 7, today: str | date | None = None) -> list[dict]:
        """Hearings from today to ``days`` ahead, with their case's title, in date order."""
        t = date.fromisoformat(_iso(today or date.today()))
        rows = self._do(
            "SELECT h.*, c.title, c.number FROM hearings h JOIN cases c ON c.id = h.case_id "
            "WHERE c.closed = 0 AND h.date BETWEEN ? AND ? ORDER BY h.date, c.title",
            (t.isoformat(), (t + timedelta(days=days)).isoformat())).fetchall()
        return [dict(r) for r in rows]

    def due(self, today: str | date | None = None) -> list[dict]:
        """Hearings whose case's reminder has come up: no further away than that case's
        ``remind_days``. The soonest first."""
        t = date.fromisoformat(_iso(today or date.today()))
        rows = self._do(
            "SELECT h.id, h.case_id, h.date, c.title, c.remind_days FROM hearings h "
            "JOIN cases c ON c.id = h.case_id WHERE c.closed = 0 AND h.date >= ? "
            "ORDER BY h.date, c.title", (t.isoformat(),)).fetchall()
        return [dict(r, days=days) for r in rows
                if (days := (date.fromisoformat(r["date"]) - t).days) <= r["remind_days"]]

    # hearings
    def add_hearing(self, case_id: int, when: str | date, remarks: str = "") -> int:
        if self.case(case_id) is None:
            raise ValueError(f"no case {case_id}")
        return self._do("INSERT INTO hearings (case_id, date, remarks, created) "
                        "VALUES (?, ?, ?, ?)",
                        (case_id, _iso(when), remarks, time.time())).lastrowid

    def set_remarks(self, hearing_id: int, remarks: str) -> None:
        self._do("UPDATE hearings SET remarks = ? WHERE id = ?", (remarks, hearing_id))

    def hearing(self, hearing_id: int) -> dict | None:
        row = self._do("SELECT * FROM hearings WHERE id = ?", (hearing_id,)).fetchone()
        return dict(row) if row else None

    def hearings(self, case_id: int) -> list[dict]:
        return [dict(r) for r in self._do(
            "SELECT * FROM hearings WHERE case_id = ? ORDER BY date", (case_id,))]

    def next_hearing(self, case_id: int, after: str | date) -> dict | None:
        row = self._do("SELECT * FROM hearings WHERE case_id = ? AND date > ? "
                       "ORDER BY date LIMIT 1", (case_id, _iso(after))).fetchone()
        return dict(row) if row else None

    # documents
    def save_document(self, case_id: int, hearing_id: int | None, route: str,
                      markdown: str) -> int:
        return self._do("INSERT INTO documents (case_id, hearing_id, created, route, markdown) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (case_id, hearing_id, time.time(), route, markdown)).lastrowid

    def documents(self, case_id: int) -> list[dict]:
        return [dict(r) for r in self._do(
            "SELECT * FROM documents WHERE case_id = ? ORDER BY created DESC", (case_id,))]
