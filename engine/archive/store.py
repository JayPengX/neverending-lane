"""SQLite storage: the append-only event log (source of truth), snapshots, LLM call
log, scene archive, episodes and memory embeddings.

The live ``World`` is kept in memory and changed only by ``emit()``, which writes
the event row and applies it. ``commit()`` is called after every sim tick and every
applied scene, so a crash loses at most the step in progress, and on restart the
world is rebuilt from the last snapshot plus the events after it.
"""

from __future__ import annotations

import copy
import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from ..sim.world import World

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  sim_time TEXT NOT NULL,
  real_time REAL NOT NULL,
  type TEXT NOT NULL,
  actors TEXT NOT NULL,
  payload TEXT NOT NULL,
  source TEXT NOT NULL,
  origin TEXT
);
CREATE INDEX IF NOT EXISTS events_type ON events(type);
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL,
  sim_time TEXT NOT NULL,
  real_time REAL NOT NULL,
  label TEXT,
  state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS llm_calls (
  id INTEGER PRIMARY KEY,
  real_time REAL NOT NULL,
  purpose TEXT,
  template TEXT,
  template_version INTEGER,
  priority TEXT,
  model TEXT,
  sampling TEXT,
  prompt TEXT,
  raw_output TEXT,
  parsed TEXT,
  duration_ms INTEGER,
  attempt INTEGER,
  accepted INTEGER,
  error TEXT
);
CREATE TABLE IF NOT EXISTS episodes (
  id INTEGER PRIMARY KEY,
  number INTEGER NOT NULL,
  season INTEGER NOT NULL,
  title TEXT,
  started_at REAL,
  ended_at REAL,
  sim_start TEXT,
  sim_end TEXT,
  recap TEXT,
  cliffhanger TEXT,
  summary TEXT,
  language TEXT
);
CREATE TABLE IF NOT EXISTS scenes (
  id TEXT PRIMARY KEY,
  episode INTEGER,
  seq INTEGER,
  storyline_id TEXT,
  sim_time TEXT,
  created_at REAL,
  aired_at REAL,
  status TEXT NOT NULL,
  language TEXT,
  duration_s REAL,
  script TEXT NOT NULL,
  audio TEXT
);
CREATE INDEX IF NOT EXISTS scenes_episode ON scenes(episode, seq);
CREATE TABLE IF NOT EXISTS embeddings (
  memory_id TEXT PRIMARY KEY,
  model TEXT NOT NULL,
  vector BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        try:  # added in 0.3: episode summaries in both languages
            self.db.execute("ALTER TABLE episodes ADD COLUMN summary_zh TEXT")
        except sqlite3.OperationalError:
            pass
        self.lock = threading.RLock()
        self._in_tx = False
        self.world = World()

    # ----------------------------------------------------------- transactions
    def begin(self) -> None:
        with self.lock:
            if not self._in_tx:
                self.db.execute("BEGIN")
                self._in_tx = True

    def commit(self) -> None:
        with self.lock:
            if self._in_tx:
                self.db.execute("COMMIT")
                self._in_tx = False

    def rollback(self) -> None:
        with self.lock:
            if self._in_tx:
                self.db.execute("ROLLBACK")
                self._in_tx = False
            self.world = self.rebuild()

    # ------------------------------------------------------------------ events
    def emit(self, type_: str, payload: dict, *, actors: list[str] | None = None,
             source: str = "rule", origin: str | None = None,
             sim_time: str | None = None) -> dict:
        """Append an event and apply it to the live world."""
        with self.lock:
            self.begin()
            ev = {
                "sim_time": sim_time or self.world.now,
                "real_time": time.time(),
                "type": type_,
                "actors": actors or [],
                "payload": payload,
                "source": source,
                "origin": origin,
            }
            cur = self.db.execute(
                "INSERT INTO events (sim_time, real_time, type, actors, payload, source, origin)"
                " VALUES (?,?,?,?,?,?,?)",
                (ev["sim_time"], ev["real_time"], type_, json.dumps(ev["actors"]),
                 json.dumps(payload, ensure_ascii=False), source, origin))
            ev["id"] = cur.lastrowid
            # the world must never alias the payload (callers may reuse or mutate it)
            self.world.apply({**ev, "payload": copy.deepcopy(payload)})
            return ev

    def events(self, after_id: int = 0, types: list[str] | None = None,
               limit: int | None = None) -> Iterator[dict]:
        q = "SELECT * FROM events WHERE id > ?"
        args: list = [after_id]
        if types:
            q += f" AND type IN ({','.join('?' * len(types))})"
            args += types
        q += " ORDER BY id"
        if limit:
            q += f" LIMIT {int(limit)}"
        for row in self.db.execute(q, args):
            yield {
                "id": row["id"], "sim_time": row["sim_time"], "real_time": row["real_time"],
                "type": row["type"], "actors": json.loads(row["actors"]),
                "payload": json.loads(row["payload"]), "source": row["source"],
                "origin": row["origin"],
            }

    def event_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]

    # --------------------------------------------------------------- rebuild
    def rebuild(self, upto_event: int | None = None, use_snapshot: bool = True) -> World:
        """Rebuild world state from the log (optionally from the latest snapshot)."""
        world = World()
        after = 0
        if use_snapshot:
            q = "SELECT event_id, state FROM snapshots"
            args: list = []
            if upto_event is not None:
                q += " WHERE event_id <= ?"
                args.append(upto_event)
            row = self.db.execute(q + " ORDER BY event_id DESC LIMIT 1", args).fetchone()
            if row:
                world = World.from_dict(json.loads(row["state"]))
                after = row["event_id"]
        for ev in self.events(after_id=after):
            if upto_event is not None and ev["id"] > upto_event:
                break
            world.apply(ev)
        return world

    def load(self) -> World:
        self.world = self.rebuild()
        return self.world

    def snapshot(self, label: str = "", keep_last: int = 8, keep_every: int = 10) -> int:
        """Save full state (fast rebuilds, branching). Old snapshots are thinned out:
        the last ``keep_last`` are kept, plus every ``keep_every``-th one."""
        with self.lock:
            self.commit()
            w = self.world
            cur = self.db.execute(
                "INSERT INTO snapshots (event_id, sim_time, real_time, label, state) VALUES (?,?,?,?,?)",
                (w.last_event_id, w.now, time.time(), label,
                 json.dumps(w.to_dict(), ensure_ascii=False)))
            sid = cur.lastrowid
            ids = [r[0] for r in self.db.execute("SELECT id FROM snapshots ORDER BY id")]
            old = ids[:-keep_last] if keep_last else []
            drop = [i for n, i in enumerate(old) if n % keep_every != 0]
            if drop:
                self.db.execute(f"DELETE FROM snapshots WHERE id IN ({','.join('?' * len(drop))})", drop)
            return sid

    def branch(self, dest: str | Path, upto_event: int | None = None) -> Path:
        """Copy the world as of an event into a separate save ("what if…?")."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        self.commit()
        with self.lock:
            target = sqlite3.connect(str(dest))
            self.db.backup(target)
            if upto_event is not None:
                target.execute("DELETE FROM events WHERE id > ?", (upto_event,))
                target.execute("DELETE FROM snapshots WHERE event_id > ?", (upto_event,))
                target.execute("UPDATE scenes SET status = 'other-branch' WHERE created_at > "
                               "(SELECT real_time FROM events WHERE id = ?)", (upto_event,))
            target.commit()
            target.execute("VACUUM")
            target.close()
        return dest

    # ------------------------------------------------------------------- misc
    def log_llm_call(self, **row) -> int:
        with self.lock:
            cols = ", ".join(row)
            cur = self.db.execute(
                f"INSERT INTO llm_calls (real_time, {cols}) VALUES (?, {','.join('?' * len(row))})",
                [time.time(), *[json.dumps(v, ensure_ascii=False) if isinstance(v, dict | list) else v
                                for v in row.values()]])
            return cur.lastrowid

    def kv_get(self, key: str, default=None):
        row = self.db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def kv_set(self, key: str, value) -> None:
        with self.lock:
            self.db.execute("INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE "
                            "SET value = excluded.value", (key, json.dumps(value, ensure_ascii=False)))

    def close(self) -> None:
        with self.lock:
            self.commit()
            self.db.close()
