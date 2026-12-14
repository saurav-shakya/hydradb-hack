"""What the product keeps outside the graph, in one SQLite file.

- workspaces: each one is a SelfGraph namespace in HydraDB. The benchmark corpus is the
  read-only demo workspace; anyone can create their own and feed it news.
- articles: the text a workspace ingested and how ingesting it went.
- chunks: SelfGraph chunk id -> article, so a passage the graph returns cites its article.
- answers: every answer, so it can be opened again from a link.

The graph itself (entities, relations, passages, times) lives only in HydraDB.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from bench.config import settings
from bench.data import Article
from bench.graph_system import chunk_ids

DEMO_ID = "news-2023"
DEMO_NAME = "Tech and business news, Sep to Dec 2023"

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, namespace TEXT NOT NULL, readonly INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS articles (
  workspace TEXT NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, author TEXT, source TEXT NOT NULL,
  published_at TEXT NOT NULL, category TEXT, body TEXT NOT NULL,
  status TEXT NOT NULL, error TEXT, entities INTEGER, relations INTEGER, added_at TEXT NOT NULL,
  PRIMARY KEY (workspace, id)
);
CREATE TABLE IF NOT EXISTS chunks (
  workspace TEXT NOT NULL, chunk_id TEXT NOT NULL, article_id TEXT NOT NULL, text TEXT NOT NULL,
  PRIMARY KEY (workspace, chunk_id)
);
CREATE TABLE IF NOT EXISTS answers (
  id TEXT PRIMARY KEY, workspace TEXT NOT NULL, question TEXT NOT NULL, as_of TEXT,
  payload TEXT NOT NULL, created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    namespace: str
    readonly: bool
    created_at: str


@dataclass(frozen=True)
class ArticleRow:
    id: str
    title: str
    source: str
    published_at: str
    status: str  # queued | processing | done | failed
    error: str | None
    entities: int | None
    relations: int | None
    added_at: str


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:32] or "workspace"


class Registry:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(os.getenv("WIREPATH_DB") or Path(settings.cache_dir) / "wirepath.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        self._db.execute(
            "INSERT OR IGNORE INTO workspaces VALUES (?,?,?,1,?)", (DEMO_ID, DEMO_NAME, settings.namespace, now())
        )
        self._db.commit()

    def _write(self, sql: str, args: tuple = ()) -> None:
        with self._lock:
            self._db.execute(sql, args)
            self._db.commit()

    def _rows(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # workspaces
    def create_workspace(self, name: str) -> Workspace:
        wid = f"{slug(name)}-{secrets.token_hex(3)}"
        ws = Workspace(wid, name.strip(), "ws-" + wid, False, now())
        self._write("INSERT INTO workspaces VALUES (?,?,?,0,?)", (ws.id, ws.name, ws.namespace, ws.created_at))
        return ws

    def workspace(self, wid: str) -> Workspace | None:
        rows = self._rows("SELECT * FROM workspaces WHERE id=?", (wid,))
        if not rows:
            return None
        r = rows[0]
        return Workspace(r["id"], r["name"], r["namespace"], bool(r["readonly"]), r["created_at"])

    # articles
    def add_article(self, wid: str, a: Article) -> bool:
        """Queue an article; False when the workspace already has it."""
        with self._lock:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO articles VALUES (?,?,?,?,?,?,?,?,'queued',NULL,NULL,NULL,?)",
                (wid, a.id, a.title, a.author, a.source, a.published_at, a.category, a.body, now()),
            )
            self._db.commit()
            return cur.rowcount == 1

    def retry_article(self, wid: str, aid: str) -> None:
        self._write("UPDATE articles SET status='queued', error=NULL WHERE workspace=? AND id=?", (wid, aid))

    def set_status(self, wid: str, aid: str, status: str, *, error: str | None = None,
                   entities: int | None = None, relations: int | None = None) -> None:
        self._write(
            "UPDATE articles SET status=?, error=?, entities=COALESCE(?, entities), relations=COALESCE(?, relations) "
            "WHERE workspace=? AND id=?",
            (status, error, entities, relations, wid, aid),
        )

    def article_rows(self, wid: str) -> list[ArticleRow]:
        rows = self._rows(
            "SELECT id,title,source,published_at,status,error,entities,relations,added_at FROM articles "
            "WHERE workspace=? ORDER BY published_at DESC",
            (wid,),
        )
        return [ArticleRow(**dict(r)) for r in rows]

    def articles(self, wid: str, status: str | None = None) -> dict[str, Article]:
        sql = "SELECT id,title,author,source,published_at,category,body FROM articles WHERE workspace=?"
        args: tuple = (wid,)
        if status:
            sql += " AND status=?"
            args += (status,)
        return {r["id"]: Article(**dict(r)) for r in self._rows(sql, args)}

    def unfinished(self) -> list[tuple[str, Article]]:
        rows = self._rows(
            "SELECT workspace,id,title,author,source,published_at,category,body FROM articles "
            "WHERE status IN ('queued','processing')"
        )
        return [(r["workspace"], Article(**{k: r[k] for k in r.keys() if k != "workspace"})) for r in rows]

    def count_articles(self, wid: str) -> int:
        return self._rows("SELECT COUNT(*) AS n FROM articles WHERE workspace=?", (wid,))[0]["n"]

    def count_ingested_since(self, since: str) -> int:
        return self._rows("SELECT COUNT(*) AS n FROM articles WHERE added_at>=?", (since,))[0]["n"]

    # chunks
    def save_chunks(self, wid: str, a: Article) -> None:
        with self._lock:
            self._db.executemany(
                "INSERT OR REPLACE INTO chunks VALUES (?,?,?,?)", [(wid, cid, a.id, t) for cid, t in chunk_ids(a)]
            )
            self._db.commit()

    def chunks(self, wid: str) -> dict[str, tuple[str, str]]:
        rows = self._rows("SELECT chunk_id, article_id, text FROM chunks WHERE workspace=?", (wid,))
        return {r["chunk_id"]: (r["article_id"], r["text"]) for r in rows}

    # answers
    def save_answer(self, wid: str, question: str, as_of: str | None, payload: dict) -> str:
        aid = secrets.token_urlsafe(8)
        self._write("INSERT INTO answers VALUES (?,?,?,?,?,?)", (aid, wid, question, as_of, json.dumps(payload), now()))
        return aid

    def answer(self, aid: str) -> dict | None:
        rows = self._rows("SELECT * FROM answers WHERE id=?", (aid,))
        if not rows:
            return None
        r = rows[0]
        return {**json.loads(r["payload"]), "id": r["id"], "workspace": r["workspace"], "question": r["question"],
                "as_of": r["as_of"], "created_at": r["created_at"]}

    def recent_answers(self, wid: str, limit: int = 8) -> list[dict]:
        rows = self._rows(
            "SELECT id, question, as_of, created_at FROM answers WHERE workspace=? ORDER BY created_at DESC LIMIT ?",
            (wid, limit),
        )
        return [dict(r) for r in rows]


def workspace_dict(ws: Workspace) -> dict:
    return asdict(ws)
