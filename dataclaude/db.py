"""Database connection, schema management, and query execution."""

import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "claims.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS countries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    region TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS providers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    specialty TEXT NOT NULL,
    facility_type TEXT NOT NULL CHECK(facility_type IN ('hospital', 'clinic', 'private_practice', 'pharmacy', 'lab')),
    country_id INTEGER NOT NULL REFERENCES countries(id)
);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    tier TEXT NOT NULL CHECK(tier IN ('bronze', 'silver', 'gold', 'platinum')),
    monthly_premium REAL NOT NULL,
    annual_deductible REAL NOT NULL,
    oop_max REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS benefit_categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS plan_benefits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL REFERENCES plans(id),
    benefit_category_id INTEGER NOT NULL REFERENCES benefit_categories(id),
    coverage_pct REAL NOT NULL,
    copay REAL NOT NULL,
    annual_limit REAL NOT NULL,
    UNIQUE(plan_id, benefit_category_id)
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL UNIQUE,
    date_of_birth TEXT NOT NULL,
    gender TEXT NOT NULL CHECK(gender IN ('M', 'F')),
    country_id INTEGER NOT NULL REFERENCES countries(id),
    plan_id INTEGER NOT NULL REFERENCES plans(id)
);

CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    provider_id INTEGER NOT NULL REFERENCES providers(id),
    benefit_category_id INTEGER NOT NULL REFERENCES benefit_categories(id),
    claim_date TEXT NOT NULL,
    payment_date TEXT,
    diagnosis TEXT NOT NULL,
    amount_billed REAL NOT NULL,
    amount_paid_to_provider REAL NOT NULL DEFAULT 0,
    amount_reimbursed_to_patient REAL NOT NULL DEFAULT 0,
    patient_responsibility REAL NOT NULL DEFAULT 0,
    claim_status TEXT NOT NULL CHECK(claim_status IN ('approved', 'denied', 'pending'))
);

CREATE INDEX IF NOT EXISTS idx_claims_patient_id ON claims(patient_id);
CREATE INDEX IF NOT EXISTS idx_claims_provider_id ON claims(provider_id);
CREATE INDEX IF NOT EXISTS idx_claims_benefit_category_id ON claims(benefit_category_id);
CREATE INDEX IF NOT EXISTS idx_claims_claim_date ON claims(claim_date);
CREATE INDEX IF NOT EXISTS idx_claims_claim_status ON claims(claim_status);
CREATE INDEX IF NOT EXISTS idx_claims_diagnosis ON claims(diagnosis);
CREATE INDEX IF NOT EXISTS idx_patients_country_id ON patients(country_id);
CREATE INDEX IF NOT EXISTS idx_patients_plan_id ON patients(plan_id);
CREATE INDEX IF NOT EXISTS idx_providers_country_id ON providers(country_id);
CREATE INDEX IF NOT EXISTS idx_providers_specialty ON providers(specialty);
CREATE INDEX IF NOT EXISTS idx_plan_benefits_plan_id ON plan_benefits(plan_id);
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
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    """Create all tables and indexes."""
    conn.executescript(SCHEMA_SQL)


def get_schema_description(conn: sqlite3.Connection) -> str:
    """Return a human-readable description of the database schema and stats."""
    # Dynamically fetch all table DDLs
    tables = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()

    if not tables:
        return "No tables found in the database."

    lines = ["## Database Schema\n"]

    for table in tables:
        tbl_name = table[0]
        create_sql = table[1]
        count = conn.execute(f"SELECT COUNT(*) FROM [{tbl_name}]").fetchone()[0]
        lines.append(f"### {tbl_name} ({count:,} rows)")
        lines.append(f"```sql\n{create_sql}\n```\n")

    # Analytical summaries
    try:
        date_range = conn.execute(
            "SELECT MIN(claim_date), MAX(claim_date) FROM claims"
        ).fetchone()
        lines.append(f"**Claims date range**: {date_range[0]} to {date_range[1]}")
    except Exception:
        pass

    try:
        statuses = conn.execute(
            "SELECT claim_status, COUNT(*) as cnt FROM claims GROUP BY claim_status ORDER BY cnt DESC"
        ).fetchall()
        lines.append("\n**Claim statuses**:")
        for s in statuses:
            lines.append(f"  - {s[0]}: {s[1]:,}")
    except Exception:
        pass

    try:
        countries = conn.execute(
            "SELECT c.name, COUNT(p.id) as patient_count "
            "FROM countries c LEFT JOIN patients p ON p.country_id = c.id "
            "GROUP BY c.id ORDER BY patient_count DESC LIMIT 5"
        ).fetchall()
        lines.append("\n**Top countries by patients**:")
        for c in countries:
            lines.append(f"  - {c[0]}: {c[1]:,}")
    except Exception:
        pass

    try:
        specialties = conn.execute(
            "SELECT specialty, COUNT(*) as cnt FROM providers GROUP BY specialty ORDER BY cnt DESC LIMIT 5"
        ).fetchall()
        lines.append("\n**Top provider specialties**:")
        for s in specialties:
            lines.append(f"  - {s[0]}: {s[1]:,}")
    except Exception:
        pass

    try:
        tiers = conn.execute(
            "SELECT pl.tier, COUNT(pa.id) as cnt "
            "FROM plans pl LEFT JOIN patients pa ON pa.plan_id = pl.id "
            "GROUP BY pl.tier ORDER BY cnt DESC"
        ).fetchall()
        lines.append("\n**Plan tier enrollment**:")
        for t in tiers:
            lines.append(f"  - {t[0]}: {t[1]:,}")
    except Exception:
        pass

    try:
        categories = conn.execute(
            "SELECT bc.name, COUNT(cl.id) as cnt "
            "FROM benefit_categories bc LEFT JOIN claims cl ON cl.benefit_category_id = bc.id "
            "GROUP BY bc.id ORDER BY cnt DESC"
        ).fetchall()
        lines.append("\n**Claims by benefit category**:")
        for c in categories:
            lines.append(f"  - {c[0]}: {c[1]:,}")
    except Exception:
        pass

    return "\n".join(lines)


def get_db_stats(conn: sqlite3.Connection) -> dict:
    """Return summary stats about the database for the intro banner."""
    claims_count = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    patients_count = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    providers_count = conn.execute("SELECT COUNT(*) FROM providers").fetchone()[0]
    countries_count = conn.execute("SELECT COUNT(*) FROM countries").fetchone()[0]
    date_range = conn.execute(
        "SELECT MIN(claim_date), MAX(claim_date) FROM claims"
    ).fetchone()
    return {
        "row_count": claims_count,
        "patients": patients_count,
        "providers": providers_count,
        "countries": countries_count,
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
