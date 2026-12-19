"""Local SQLite persistence for real REACTOR runs (never populated with fabricated data)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]


def _default_db_path() -> Path:
    # Keep repo-local DB in editable/source checkouts; use writable OS app-data when installed/frozen.
    if not getattr(sys, "frozen", False) and (REPO_ROOT / "pyproject.toml").exists():
        return REPO_ROOT / "data" / "reactor_history.sqlite3"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "REACTOR" / "reactor_history.sqlite3"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "REACTOR" / "reactor_history.sqlite3"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "reactor" / "reactor_history.sqlite3"


DEFAULT_DB_PATH = _default_db_path()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    provenance TEXT NOT NULL,
    status TEXT NOT NULL,
    input_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_created ON history (id DESC);

CREATE TABLE IF NOT EXISTS compounds (
    cid INTEGER PRIMARY KEY,
    title TEXT,
    molecular_formula TEXT,
    molecular_weight REAL,
    smiles TEXT,
    iupac_name TEXT,
    source TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_compounds_formula ON compounds (molecular_formula);
"""


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.executescript(SCHEMA_SQL)
    return conn


def record_run(
    kind: str,
    title: str,
    provenance: str,
    status: str,
    inputs: Any,
    result: Any,
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO history (kind, title, provenance, status, input_json, result_json, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                kind,
                title,
                provenance,
                status,
                json.dumps(inputs, default=str),
                json.dumps(result, default=str),
                now,
            ),
        )
        return int(cur.lastrowid)


def list_runs(
    kind: str | None = None,
    limit: int = 200,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        if kind:
            rows = conn.execute(
                "SELECT * FROM history WHERE kind = ? ORDER BY id DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(row) for row in rows]


def count_runs(db_path: Path = DEFAULT_DB_PATH) -> int:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) FROM history").fetchone()
        return int(row[0]) if row else 0


def clear_runs(db_path: Path = DEFAULT_DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM history")


def upsert_compounds(
    compounds: list[dict[str, Any]],
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    if not compounds:
        return 0
    now = datetime.now(timezone.utc).isoformat()
    with _connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO compounds (
                cid, title, molecular_formula, molecular_weight, smiles, iupac_name, source, updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cid) DO UPDATE SET
                title = excluded.title,
                molecular_formula = excluded.molecular_formula,
                molecular_weight = excluded.molecular_weight,
                smiles = excluded.smiles,
                iupac_name = excluded.iupac_name,
                source = excluded.source,
                updated_at_utc = excluded.updated_at_utc
            """,
            [
                (
                    int(c["cid"]),
                    c.get("title"),
                    c.get("molecular_formula"),
                    c.get("molecular_weight"),
                    c.get("smiles"),
                    c.get("iupac_name"),
                    c.get("source") or "PubChem PUG REST",
                    now,
                )
                for c in compounds
            ],
        )
    return len(compounds)


def list_cached_compounds(
    query: str = "",
    limit: int = 500,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    pattern = f"%{query.strip()}%"
    with _connect(db_path) as conn:
        if query.strip():
            rows = conn.execute(
                """
                SELECT cid, title, molecular_formula, molecular_weight, smiles, iupac_name, source
                FROM compounds
                WHERE title LIKE ? OR molecular_formula LIKE ? OR iupac_name LIKE ? OR CAST(cid AS TEXT) LIKE ?
                ORDER BY cid ASC
                LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT cid, title, molecular_formula, molecular_weight, smiles, iupac_name, source
                FROM compounds
                ORDER BY cid ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def count_cached_compounds(db_path: Path = DEFAULT_DB_PATH) -> int:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) FROM compounds").fetchone()
        return int(row[0]) if row else 0
