"""
Database access — the ONLY place that knows we use SQLite.

This isolation is deliberate: switching to PostgreSQL later means changing just
this file (connect with psycopg, point SCHEMA at the same schema.sql). The rest
of the engine and the API only ever call get_connection() / init_schema() and
work with plain rows, so they do not change.

NOTE: this is plumbing, not an algorithm. The graded data structures and
algorithms live elsewhere in engine/ and are hand-written.
"""
import os
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Override with the CONNECTPATH_DB environment variable, e.g. to run the app on
# a large generated network (Phase 6) or on a throwaway database in tests.
DB_PATH = Path(os.environ.get("CONNECTPATH_DB") or PROJECT_ROOT / "connectpath.db")
SCHEMA_PATH = PROJECT_ROOT / "data" / "schema.sql"

TABLES_IN_DROP_ORDER = ("connections", "people", "companies")  # children first (FKs)


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys on and dict-like rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create tables/indexes if they do not exist (safe to call repeatedly)."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


def reset_schema(conn: sqlite3.Connection) -> None:
    """Drop all tables then recreate them — used when (re)loading seed data."""
    for table in TABLES_IN_DROP_ORDER:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()
    init_schema(conn)
