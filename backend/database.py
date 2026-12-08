"""SQLite persistence for reconciliation templates and job history."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[1] / "workspace" / "reconciliation.sqlite3"


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
        config TEXT NOT NULL, updated_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, status TEXT NOT NULL, created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, config TEXT NOT NULL, stats TEXT,
        error TEXT, output_path TEXT)""")
    db.commit()
    return db


def save_template(name: str, config: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("INSERT INTO templates(name,config,updated_at) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET config=excluded.config,updated_at=excluded.updated_at", (name, json.dumps(config, ensure_ascii=False), now))
    return {"name": name, "config": config, "updated_at": now}


def list_templates() -> list[dict[str, Any]]:
    with connect() as db:
        return [{"name": r["name"], "config": json.loads(r["config"]), "updated_at": r["updated_at"]} for r in db.execute("SELECT * FROM templates ORDER BY name")]


def delete_template(name: str) -> bool:
    with connect() as db:
        cur = db.execute("DELETE FROM templates WHERE name=?", (name,))
        return cur.rowcount > 0


def create_job(job_id: str, config: dict[str, Any]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute("INSERT INTO jobs(id,status,created_at,updated_at,config) VALUES(?,?,?,?,?)", (job_id, "queued", now, now, json.dumps(config, ensure_ascii=False)))


def update_job(job_id: str, status: str, stats: dict[str, Any] | None = None, error: str | None = None, output_path: str | None = None) -> None:
    with connect() as db:
        db.execute("UPDATE jobs SET status=?,updated_at=?,stats=COALESCE(?,stats),error=?,output_path=COALESCE(?,output_path) WHERE id=?", (status, datetime.now(timezone.utc).isoformat(), json.dumps(stats) if stats is not None else None, error, output_path, job_id))


def get_job(job_id: str) -> dict[str, Any] | None:
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["config"] = json.loads(result["config"])
    result["stats"] = json.loads(result["stats"]) if result["stats"] else None
    return result


def list_jobs() -> list[dict[str, Any]]:
    with connect() as db:
        ids = [r[0] for r in db.execute("SELECT id FROM jobs ORDER BY created_at DESC LIMIT 100")]
    return [get_job(job_id) for job_id in ids if get_job(job_id)]
