"""Replay sessions and persisted history for the telemetry bridge.

* Every replay is a session with its own ``session_id``. A new session makes
  every client drop its previous state; telemetry from any other session is
  rejected by the bridge, so an old replay can never overwrite current data.
* Alerts become *events* with a stable ``event_id``
  (``<session_id>:<kind>:<source start seconds>``). ``INSERT OR IGNORE`` on that
  key means a reconnect, a resync or a replayed message cannot duplicate
  history.
* History is stored in SQLite (stdlib ``sqlite3``), so it survives a bridge or
  app restart. Snapshots are periodic (every ``snapshot_every_s`` of source
  time) plus one at each event, not every frame.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["SessionInfo", "SessionStore", "new_session_id", "event_id_for"]


def new_session_id(now: float | None = None) -> str:
    t = time.gmtime(now if now is not None else time.time())
    return "S-" + time.strftime("%Y%m%dT%H%M%SZ", t) + "-" + uuid.uuid4().hex[:6]


def event_id_for(session_id: str, kind: str, started_at: float) -> str:
    return f"{session_id}:{kind}:{float(started_at):.2f}"


@dataclass
class SessionInfo:
    session_id: str
    source: str
    clip_id: str
    video: str
    fps: float | None = None
    test: bool = False
    fixture: str | None = None
    started_wall: float = field(default_factory=time.time)
    ended_wall: float | None = None
    end_reason: str | None = None
    error: str | None = None
    frames: int = 0
    status: str = "running"

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "source": self.source,
            "clip_id": self.clip_id,
            "video": self.video,
            "fps": self.fps,
            "test": self.test,
            "fixture": self.fixture,
            "started_wall": self.started_wall,
            "ended_wall": self.ended_wall,
            "end_reason": self.end_reason,
            "error": self.error,
            "frames": self.frames,
            "status": self.status,
        }


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY,
  source TEXT, clip_id TEXT, video TEXT, fps REAL,
  test INTEGER, fixture TEXT,
  started_wall REAL, ended_wall REAL, end_reason TEXT, error TEXT,
  frames INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS events (
  event_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL,
  kind TEXT, severity TEXT, message TEXT,
  started_at REAL, wall_ts REAL, test INTEGER, label TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
  session_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  source_ts_s REAL, wall_ts REAL, status TEXT,
  contract TEXT,
  PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS events_by_session ON events(session_id, started_at);
CREATE INDEX IF NOT EXISTS snaps_by_session ON snapshots(session_id, source_ts_s);
"""


class SessionStore:
    """Thread-safe SQLite persistence for sessions, events and snapshots."""

    def __init__(self, path: str | Path, snapshot_every_s: float = 5.0) -> None:
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot_every_s = float(snapshot_every_s)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.executescript(_SCHEMA)
        self._db.commit()
        self._last_snapshot: dict[str, float] = {}

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # -- sessions --------------------------------------------------------
    def upsert_session(self, info: SessionInfo) -> None:
        d = info.to_dict()
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO sessions VALUES (:session_id,:source,:clip_id,:video,:fps,:test,:fixture,"
                ":started_wall,:ended_wall,:end_reason,:error,:frames,:status)",
                {**d, "test": int(d["test"])},
            )
            self._db.commit()

    def sessions(self, n: int = 20) -> list[dict]:
        with self._lock:
            cur = self._db.execute("SELECT * FROM sessions ORDER BY started_wall DESC LIMIT ?", (int(n),))
            cols = [c[0] for c in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        for r in rows:
            r["test"] = bool(r["test"])
        return rows

    # -- events ----------------------------------------------------------
    def add_event(self, event: dict) -> bool:
        """Store an event. Returns False if this ``event_id`` already exists."""
        with self._lock:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    event["event_id"],
                    event["session_id"],
                    event.get("kind"),
                    event.get("severity"),
                    event.get("message"),
                    event.get("started_at"),
                    event.get("wall_ts"),
                    int(bool(event.get("test"))),
                    event.get("label"),
                ),
            )
            self._db.commit()
            return cur.rowcount == 1

    def events(self, session_id: str | None = None, n: int = 200) -> list[dict]:
        q = "SELECT * FROM events"
        args: tuple = ()
        if session_id:
            q += " WHERE session_id = ?"
            args = (session_id,)
        q += " ORDER BY wall_ts DESC LIMIT ?"
        with self._lock:
            cur = self._db.execute(q, args + (int(n),))
            cols = [c[0] for c in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        for r in rows:
            r["test"] = bool(r["test"])
        return rows

    # -- snapshots -------------------------------------------------------
    def maybe_snapshot(self, rec: dict, force: bool = False) -> bool:
        sid = rec["session_id"]
        ts = float(rec["source_ts_s"])
        last = self._last_snapshot.get(sid)
        if not force and last is not None and ts - last < self.snapshot_every_s:
            return False
        self._last_snapshot[sid] = ts
        with self._lock:
            self._db.execute(
                "INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?,?)",
                (sid, int(rec["seq"]), ts, rec.get("wall_ts"), rec.get("status"), json.dumps(rec["contract"], separators=(",", ":"))),
            )
            self._db.commit()
        return True

    def snapshots(self, session_id: str, n: int = 500) -> list[dict]:
        with self._lock:
            cur = self._db.execute(
                "SELECT contract FROM snapshots WHERE session_id = ? ORDER BY source_ts_s DESC LIMIT ?",
                (session_id, int(n)),
            )
            return [json.loads(r[0]) for r in cur.fetchall()]

    def counts(self) -> dict[str, Any]:
        with self._lock:
            return {
                t: self._db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("sessions", "events", "snapshots")
            }
