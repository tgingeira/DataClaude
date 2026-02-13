"""Database connection, schema management, and query execution."""

import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "claims.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    claim_date TEXT NOT NULL,
    diagnosis TEXT NOT NULL,
    amount_paid REAL NOT NULL,
    claim_status TEXT NOT NULL CHECK(claim_status IN ('approved', 'denied', 'pending'))
);

CREATE INDEX IF NOT EXISTS idx_patient_id ON claims(patient_id);
CREATE INDEX IF NOT EXISTS idx_claim_date ON claims(claim_date);
CREATE INDEX IF NOT EXISTS idx_diagnosis ON claims(diagnosis);
CREATE INDEX IF NOT EXISTS idx_claim_status ON claims(claim_status);
"""


def get_connection(readonly: bool = False) -> sqlite3.Connection:
    """Get a SQLite connection. Use readonly=True for chat mode."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if readonly:
        uri = f"file:{DB_PATH}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    else:
        conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    """Create the claims table and indexes."""
    conn.executescript(SCHEMA_SQL)


def get_schema_description(conn: sqlite3.Connection) -> str:
    """Return a human-readable description of the database schema and stats."""
    cursor = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='claims'"
    )
    row = cursor.fetchone()
    if row is None:
        return "No claims table found."

    create_sql = row[0]

    count = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    statuses = conn.execute(
        "SELECT claim_status, COUNT(*) as cnt FROM claims GROUP BY claim_status ORDER BY cnt DESC"
    ).fetchall()
    diagnoses = conn.execute(
        "SELECT DISTINCT diagnosis FROM claims ORDER BY diagnosis"
    ).fetchall()
    date_range = conn.execute(
        "SELECT MIN(claim_date), MAX(claim_date) FROM claims"
    ).fetchone()

    lines = [
        "## Database Schema",
        f"```sql\n{create_sql}\n```",
        f"\n**Total rows**: {count:,}",
        f"**Date range**: {date_range[0]} to {date_range[1]}",
        "\n**Claim statuses**:",
    ]
    for s in statuses:
        lines.append(f"  - {s[0]}: {s[1]:,}")

    lines.append(f"\n**Distinct diagnoses** ({len(diagnoses)}):")
    for d in diagnoses:
        lines.append(f"  - {d[0]}")

    return "\n".join(lines)


def get_db_stats(conn: sqlite3.Connection) -> dict:
    """Return summary stats about the database for the intro banner."""
    count = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    date_range = conn.execute(
        "SELECT MIN(claim_date), MAX(claim_date) FROM claims"
    ).fetchone()
    return {
        "row_count": count,
        "date_min": date_range[0],
        "date_max": date_range[1],
    }


def execute_query(conn: sqlite3.Connection, sql: str) -> dict:
    """Execute a read-only SQL query and return results as a dict.

    Returns:
        {"columns": [...], "rows": [[...], ...], "row_count": int}

    Raises:
        ValueError: If the query is not a SELECT statement.
        sqlite3.Error: On database errors.
    """
    stripped = sql.strip().upper()
    if not stripped.startswith("SELECT") and not stripped.startswith("WITH"):
        raise ValueError("Only SELECT queries are allowed.")

    cursor = conn.execute(sql)
    columns = [desc[0] for desc in cursor.description]
    rows = [list(row) for row in cursor.fetchall()]
    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
    }
