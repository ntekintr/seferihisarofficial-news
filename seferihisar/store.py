from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .domain import digest, normalized


class Store:
    """State is public-safe even when the dedicated Git branch is public.

    Withheld records retain only a hash, reason and timestamp, never their payload.
    SQLite transactions and a serialized workflow protect updates and outbox history.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path).resolve()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=DELETE;
            CREATE TABLE IF NOT EXISTS items (
              id TEXT PRIMARY KEY, kind TEXT NOT NULL, fingerprint TEXT NOT NULL,
              payload TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
              first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS withheld (
              id TEXT PRIMARY KEY, reason TEXT NOT NULL, seen_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS posts (
              id TEXT PRIMARY KEY, item_id TEXT, revision INTEGER NOT NULL,
              kind TEXT NOT NULL, due_at TEXT NOT NULL, status TEXT NOT NULL,
              payload TEXT NOT NULL, container_id TEXT, media_id TEXT);
            CREATE TABLE IF NOT EXISTS runs (
              id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
              collected INTEGER NOT NULL DEFAULT 0, errors TEXT NOT NULL DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS candidates (
              id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS annotations (
              item_id TEXT PRIMARY KEY, priority INTEGER NOT NULL, reviewed_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS learning_profile (
              id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS learning_samples (
              id TEXT PRIMARY KEY, post_id TEXT NOT NULL, category TEXT NOT NULL,
              cohort TEXT NOT NULL, age_hours INTEGER NOT NULL, score_band INTEGER NOT NULL,
              reach_gate INTEGER NOT NULL, checked_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS delivery_audits (
              id TEXT PRIMARY KEY, channel TEXT NOT NULL, format TEXT NOT NULL,
              checked_at TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS source_checks (
              candidate_id TEXT PRIMARY KEY, checked_at TEXT NOT NULL,
              result TEXT NOT NULL, successes INTEGER NOT NULL, source TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS illustrations (
              id TEXT PRIMARY KEY, item_id TEXT NOT NULL, status TEXT NOT NULL,
              image BLOB, attempts INTEGER NOT NULL, retry_at TEXT NOT NULL,
              updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS illustration_days (
              day TEXT PRIMARY KEY, attempts INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS source_photo_retries (
              item_id TEXT NOT NULL, revision INTEGER NOT NULL, checked_at TEXT NOT NULL,
              retry_at TEXT NOT NULL, stage TEXT NOT NULL, PRIMARY KEY(item_id,revision));
            CREATE TABLE IF NOT EXISTS source_photos (
              id TEXT PRIMARY KEY, item_id TEXT NOT NULL, revision INTEGER NOT NULL,
              payload TEXT NOT NULL, image BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS source_photo_uses (
              id TEXT PRIMARY KEY, item_id TEXT NOT NULL, revision INTEGER NOT NULL,
              payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS source_health (
              source_id TEXT PRIMARY KEY, checked_at TEXT NOT NULL,
              status TEXT NOT NULL, parsed INTEGER NOT NULL,
              accepted INTEGER NOT NULL, error_count INTEGER NOT NULL,
              latest_published_at TEXT);
            CREATE TABLE IF NOT EXISTS facebook_deliveries (
              id TEXT PRIMARY KEY, post_id TEXT NOT NULL, page_id TEXT NOT NULL,
              format TEXT NOT NULL, status TEXT NOT NULL, claimed_at TEXT NOT NULL,
              updated_at TEXT NOT NULL, photo_ids TEXT NOT NULL, media_id TEXT);
            CREATE TABLE IF NOT EXISTS publication_checks (
              id INTEGER PRIMARY KEY, checked_at TEXT NOT NULL,
              mode TEXT NOT NULL, result TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS weather_stories (
              day TEXT PRIMARY KEY, forecast TEXT, status TEXT NOT NULL,
              checked_at TEXT NOT NULL, last_result TEXT NOT NULL,
              container_id TEXT, media_id TEXT, published_at TEXT);
            CREATE TABLE IF NOT EXISTS pharmacy_stories (
              day TEXT PRIMARY KEY, bulletin TEXT, status TEXT NOT NULL,
              checked_at TEXT NOT NULL, last_result TEXT NOT NULL,
              container_ids TEXT NOT NULL DEFAULT '[]', media_ids TEXT NOT NULL DEFAULT '[]', published_at TEXT);
            CREATE TABLE IF NOT EXISTS city_features (
              id TEXT PRIMARY KEY, format TEXT NOT NULL, day TEXT NOT NULL,
              status TEXT NOT NULL, claimed_at TEXT NOT NULL, container_id TEXT, media_id TEXT);
        """)
        self.db.commit()

    def rows(self, query: str, params=()) -> list[dict]:
        return [dict(row) for row in self.db.execute(query, params)]

    def items(self, kind: str | None = None) -> list[dict]:
        rows = self.rows("SELECT * FROM items" + (" WHERE kind=?" if kind else ""), (kind,) if kind else ())
        return [dict(json.loads(row["payload"]), id=row["id"], revision=row["revision"], first_seen=row["first_seen"], last_seen=row["last_seen"]) for row in rows]

    def withhold(self, key: str, reason: str, at: str):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO withheld VALUES (?, ?, ?)", (digest(key), reason, at))

    def upsert(self, item: dict, at: str) -> tuple[str, bool]:
        # Stable organizer/source URL or schema.org @id survives date/title changes.
        key = digest(item["kind"] + ":" + item.get("identity", item["url"]))
        old = self.rows("SELECT * FROM items WHERE id=?", (key,))
        if not old:
            # Conservative cross-source duplicate detection; dates separate recurring editions.
            fingerprint = digest(normalized(item["title"]) + ":" + (item.get("start") or "") + ":" + item["kind"])
            duplicate = self.rows("SELECT * FROM items WHERE fingerprint=?", (fingerprint,))
            if duplicate:
                row = duplicate[0]
                existing = json.loads(row["payload"])
                sources = existing.setdefault("sources", [existing["url"]])
                if item["url"] not in sources:
                    sources.append(item["url"])
                with self.db:
                    self.db.execute("UPDATE items SET payload=?,last_seen=? WHERE id=?", (json.dumps(existing, ensure_ascii=False), at, row["id"]))
                return row["id"], False
        else:
            fingerprint = old[0]["fingerprint"]
        payload = json.dumps(item, ensure_ascii=False, sort_keys=True)
        previous = json.loads(old[0]["payload"]) if old else None
        # Provenance additions do not regenerate cards; factual edits do.
        factual = lambda x: {k: v for k, v in x.items() if k != "sources"}
        changed = not previous or factual(previous) != factual(item)
        revision = (old[0]["revision"] + int(changed)) if old else 1
        with self.db:
            self.db.execute("INSERT INTO items VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,revision=excluded.revision,last_seen=excluded.last_seen", (key, item["kind"], fingerprint, payload, revision, at, at))
            if changed and old:
                self.db.execute("UPDATE posts SET status='superseded' WHERE item_id=? AND status IN ('prepared','blocked_source')", (key,))
        return key, changed

    def queue(self, post: dict) -> bool:
        with self.db:
            result = self.db.execute("INSERT OR IGNORE INTO posts(id,item_id,revision,kind,due_at,status,payload) VALUES(?,?,?,?,?,'prepared',?)", (post["id"], post.get("item_id"), post.get("revision", 1), post["kind"], post["due_at"], json.dumps(post, ensure_ascii=False)))
        return result.rowcount > 0

    def posts(self) -> list[dict]:
        return [dict(json.loads(row["payload"]), status=row["status"], container_id=row["container_id"], media_id=row["media_id"]) for row in self.rows("SELECT * FROM posts ORDER BY due_at DESC")]

    def close(self):
        self.db.close()
