"""Synthetic medical claims data generation for 7-table schema."""

import random
from datetime import date, timedelta

from .db import create_schema, get_connection

RANDOM_SEED = 42
NUM_PATIENTS = 500
NUM_PROVIDERS = 200
NUM_CLAIMS = 15_000

# ── Countries (14) ──────────────────────────────────────────────────────────

COUNTRIES = [
    ("US", "United States", "North America"),
    ("CA", "Canada", "North America"),
    ("BR", "Brazil", "South America"),
    ("MX", "Mexico", "North America"),
    ("GB", "United Kingdom", "Europe"),
    ("DE", "Germany", "Europe"),
    ("FR", "France", "Europe"),
    ("ES", "Spain", "Europe"),
    ("JP", "Japan", "Asia"),
    ("IN", "India", "Asia"),
    ("KR", "South Korea", "Asia"),
    ("ZA", "South Africa", "Africa"),
    ("NG", "Nigeria", "Africa"),
    ("AU", "Australia", "Oceania"),
]

# Patient distribution weights (must match COUNTRIES order)
COUNTRY_WEIGHTS = [0.25, 0.10, 0.05, 0.05, 0.12, 0.07, 0.05, 0.04, 0.06, 0.05, 0.04, 0.04, 0.03, 0.05]

# ── Specialties (15) ────────────────────────────────────────────────────────

SPECIALTIES = [
    "General Practice",
    "Internal Medicine",
    "Cardiology",
    "Orthopedics",
    "Dermatology",
    "Neurology",
    "Oncology",
    "Pediatrics",
    "Psychiatry",
    "Ophthalmology",
    "Dentistry",
    "Radiology",
    "Emergency Medicine",
    "Endocrinology",
    "Pulmonology",
]

FACILITY_TYPES = ["hospital", "clinic", "private_practice", "pharmacy", "lab"]
FACILITY_WEIGHTS = [0.30, 0.30, 0.25, 0.08, 0.07]

# ── Plans (8: 2 per tier) ──────────────────────────────────────────────────

PLANS = [
    # (name, tier, monthly_premium, annual_deductible, oop_max)
    ("Bronze Basic", "bronze", 250.00, 6000.00, 8500.00),
    ("Bronze Plus", "bronze", 300.00, 5500.00, 8000.00),
    ("Silver Basic", "silver", 400.00, 4000.00, 7000.00),
    ("Silver Plus", "silver", 450.00, 3500.00, 6500.00),
    ("Gold Basic", "gold", 550.00, 2000.00, 5000.00),
    ("Gold Plus", "gold", 600.00, 1500.00, 4500.00),
    ("Platinum Basic", "platinum", 750.00, 500.00, 3000.00),
    ("Platinum Plus", "platinum", 850.00, 250.00, 2500.00),
]

PLAN_WEIGHTS = [0.15, 0.10, 0.20, 0.15, 0.15, 0.10, 0.10, 0.05]

# ── Benefit Categories (5) ──────────────────────────────────────────────────

BENEFIT_CATEGORIES = ["medical", "dental", "vision", "pharmacy", "mental_health"]

# Coverage pct by tier × category (bronze, silver, gold, platinum)
COVERAGE_BY_TIER = {
    "bronze":   {"medical": 0.60, "dental": 0.40, "vision": 0.30, "pharmacy": 0.50, "mental_health": 0.50},
    "silver":   {"medical": 0.70, "dental": 0.50, "vision": 0.40, "pharmacy": 0.60, "mental_health": 0.60},
    "gold":     {"medical": 0.80, "dental": 0.65, "vision": 0.55, "pharmacy": 0.75, "mental_health": 0.75},
    "platinum": {"medical": 0.90, "dental": 0.80, "vision": 0.70, "pharmacy": 0.85, "mental_health": 0.85},
}

COPAY_BY_TIER = {
    "bronze":   {"medical": 50, "dental": 40, "vision": 30, "pharmacy": 20, "mental_health": 45},
    "silver":   {"medical": 40, "dental": 30, "vision": 25, "pharmacy": 15, "mental_health": 35},
    "gold":     {"medical": 25, "dental": 20, "vision": 15, "pharmacy": 10, "mental_health": 25},
    "platinum": {"medical": 10, "dental": 10, "vision": 10, "pharmacy": 5,  "mental_health": 10},
}

ANNUAL_LIMIT_BY_TIER = {
    "bronze":   {"medical": 50000, "dental": 2000, "vision": 500,  "pharmacy": 5000,  "mental_health": 5000},
    "silver":   {"medical": 75000, "dental": 3000, "vision": 750,  "pharmacy": 7500,  "mental_health": 7500},
    "gold":     {"medical": 150000, "dental": 5000, "vision": 1000, "pharmacy": 15000, "mental_health": 15000},
    "platinum": {"medical": 500000, "dental": 10000, "vision": 2000, "pharmacy": 30000, "mental_health": 30000},
}

# ── Specialty → default benefit category mapping ────────────────────────────

SPECIALTY_TO_CATEGORY = {
    "Dentistry": "dental",
    "Ophthalmology": "vision",
    "Psychiatry": "mental_health",
}
# All others default to "medical"

# ── Diagnoses ───────────────────────────────────────────────────────────────

DIAGNOSES = [
    "Hypertension",
    "Type 2 Diabetes",
    "Upper Respiratory Infection",
    "Lower Back Pain",
    "Major Depressive Disorder",
    "Anxiety Disorder",
    "Asthma",
    "Hyperlipidemia",
    "Urinary Tract Infection",
    "Osteoarthritis",
    "Migraine",
    "Allergic Rhinitis",
    "Gastroesophageal Reflux",
    "Hypothyroidism",
    "Chronic Kidney Disease",
    "Atrial Fibrillation",
    "Pneumonia",
    "Skin Dermatitis",
    "Iron Deficiency Anemia",
    "Obesity",
    "Dental Caries",
    "Gingivitis",
    "Myopia",
    "Glaucoma",
    "Bipolar Disorder",
    "PTSD",
    "ADHD",
    "Prescription Refill",
    "Vaccination",
    "Annual Physical",
]

# Diagnosis → benefit category overrides
DIAGNOSIS_TO_CATEGORY = {
    "Major Depressive Disorder": "mental_health",
    "Anxiety Disorder": "mental_health",
    "Bipolar Disorder": "mental_health",
    "PTSD": "mental_health",
    "ADHD": "mental_health",
    "Dental Caries": "dental",
    "Gingivitis": "dental",
    "Myopia": "vision",
    "Glaucoma": "vision",
    "Prescription Refill": "pharmacy",
}

# Weights per month (1=Jan, 12=Dec) — more claims in winter
MONTH_WEIGHTS = [1.3, 1.2, 1.1, 1.0, 0.9, 0.8, 0.8, 0.85, 0.9, 1.0, 1.1, 1.3]

STATUS_CHOICES = ["approved", "denied", "pending"]
STATUS_WEIGHTS = [0.70, 0.15, 0.15]

# ── Provider name parts ─────────────────────────────────────────────────────

PROVIDER_FIRST_NAMES = [
    "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael", "Linda",
    "David", "Elizabeth", "William", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Charles", "Karen", "Christopher", "Lisa", "Daniel", "Nancy",
    "Matthew", "Betty", "Anthony", "Margaret", "Mark", "Sandra", "Donald", "Ashley",
    "Steven", "Kimberly", "Paul", "Emily", "Andrew", "Donna", "Joshua", "Michelle",
    "Akira", "Yuki", "Priya", "Raj", "Wei", "Min", "Fatima", "Omar",
    "Luisa", "Carlos", "Hans", "Ingrid", "Pierre", "Sophie", "Jin", "Soo",
]

PROVIDER_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson",
    "Thomas", "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson",
    "White", "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson",
    "Tanaka", "Suzuki", "Patel", "Kumar", "Chen", "Wang", "Kim", "Park",
    "Mueller", "Schmidt", "Dubois", "Laurent", "Silva", "Santos", "Okafor", "Adeyemi",
]

# ── Helpers ──────────────────────────────────────────────────────────────────


def _random_date(rng: random.Random, year: int = 2025) -> str:
    """Generate a random date in the given year, weighted by month."""
    month = rng.choices(range(1, 13), weights=MONTH_WEIGHTS, k=1)[0]
    if month == 12:
        days_in_month = (date(year + 1, 1, 1) - date(year, month, 1)).days
    else:
        days_in_month = (date(year, month + 1, 1) - date(year, month, 1)).days
    day = rng.randint(1, days_in_month)
    return date(year, month, day).isoformat()


def _random_dob(rng: random.Random) -> str:
    """Generate a random date of birth (age 18-85)."""
    age = rng.randint(18, 85)
    year = 2025 - age
    month = rng.randint(1, 12)
    if month == 12:
        days_in_month = (date(year + 1, 1, 1) - date(year, month, 1)).days
    else:
        days_in_month = (date(year, month + 1, 1) - date(year, month, 1)).days
    day = rng.randint(1, days_in_month)
    return date(year, month, day).isoformat()


def _random_amount(rng: random.Random) -> float:
    """Generate a realistic billed amount (skewed toward lower values)."""
    r = rng.random()
    if r < 0.70:
        amount = rng.uniform(50, 500)
    elif r < 0.90:
        amount = rng.uniform(500, 2000)
    elif r < 0.97:
        amount = rng.uniform(2000, 5000)
    else:
        amount = rng.uniform(5000, 15000)
    return round(amount, 2)


def _payment_date(rng: random.Random, claim_date_str: str) -> str:
    """Generate a payment date 7-45 days after claim date."""
    y, m, d = claim_date_str.split("-")
    claim_dt = date(int(y), int(m), int(d))
    delta = rng.randint(7, 45)
    return (claim_dt + timedelta(days=delta)).isoformat()


# ── Main seed function ──────────────────────────────────────────────────────


def generate_claims() -> int:
    """Generate all 7 tables of synthetic data. Returns total claims inserted."""
    rng = random.Random(RANDOM_SEED)

    conn = get_connection()

    # Drop existing tables in reverse FK order
    conn.executescript("""
        DROP TABLE IF EXISTS claims;
        DROP TABLE IF EXISTS plan_benefits;
        DROP TABLE IF EXISTS patients;
        DROP TABLE IF EXISTS providers;
        DROP TABLE IF EXISTS benefit_categories;
        DROP TABLE IF EXISTS plans;
        DROP TABLE IF EXISTS countries;
    """)

    create_schema(conn)

    # ── 1. Countries (14 rows) ──
    conn.executemany(
        "INSERT INTO countries (code, name, region) VALUES (?, ?, ?)",
        COUNTRIES,
    )
    country_ids = {
        row[0]: row[1]
        for row in conn.execute("SELECT code, id FROM countries").fetchall()
    }
    country_codes = [c[0] for c in COUNTRIES]

    # ── 2. Plans (8 rows) ──
    conn.executemany(
        "INSERT INTO plans (name, tier, monthly_premium, annual_deductible, oop_max) "
        "VALUES (?, ?, ?, ?, ?)",
        PLANS,
    )
    plan_rows = conn.execute("SELECT id, name, tier FROM plans").fetchall()
    plan_ids = [row[0] for row in plan_rows]
    plan_tier_map = {row[0]: row[2] for row in plan_rows}  # plan_id → tier

    # ── 3. Benefit Categories (5 rows) ──
    conn.executemany(
        "INSERT INTO benefit_categories (name) VALUES (?)",
        [(cat,) for cat in BENEFIT_CATEGORIES],
    )
    cat_ids = {
        row[0]: row[1]
        for row in conn.execute("SELECT name, id FROM benefit_categories").fetchall()
    }

    # ── 4. Plan Benefits (40 rows = 8 plans × 5 categories) ──
    plan_benefits_data = []
    for plan_id, tier in plan_tier_map.items():
        for cat_name, cat_id in cat_ids.items():
            plan_benefits_data.append((
                plan_id,
                cat_id,
                COVERAGE_BY_TIER[tier][cat_name],
                COPAY_BY_TIER[tier][cat_name],
                ANNUAL_LIMIT_BY_TIER[tier][cat_name],
            ))
    conn.executemany(
        "INSERT INTO plan_benefits (plan_id, benefit_category_id, coverage_pct, copay, annual_limit) "
        "VALUES (?, ?, ?, ?, ?)",
        plan_benefits_data,
    )

    # Build lookup: (plan_id, category_name) → (coverage_pct, copay)
    benefit_lookup = {}
    for plan_id, tier in plan_tier_map.items():
        for cat_name in BENEFIT_CATEGORIES:
            benefit_lookup[(plan_id, cat_name)] = (
                COVERAGE_BY_TIER[tier][cat_name],
                COPAY_BY_TIER[tier][cat_name],
            )

    # ── 5. Providers (200 rows) ──
    providers_data = []
    for _ in range(NUM_PROVIDERS):
        first = rng.choice(PROVIDER_FIRST_NAMES)
        last = rng.choice(PROVIDER_LAST_NAMES)
        specialty = rng.choice(SPECIALTIES)
        facility = rng.choices(FACILITY_TYPES, weights=FACILITY_WEIGHTS, k=1)[0]
        code = rng.choices(country_codes, weights=COUNTRY_WEIGHTS, k=1)[0]
        providers_data.append((
            f"Dr. {first} {last}",
            specialty,
            facility,
            country_ids[code],
        ))
    conn.executemany(
        "INSERT INTO providers (name, specialty, facility_type, country_id) "
        "VALUES (?, ?, ?, ?)",
        providers_data,
    )
    provider_rows = conn.execute(
        "SELECT id, specialty, country_id FROM providers"
    ).fetchall()
    provider_info = [(row[0], row[1], row[2]) for row in provider_rows]

    # Group providers by country_id for same-country preference
    providers_by_country: dict[int, list[tuple]] = {}
    for pid, spec, cid in provider_info:
        providers_by_country.setdefault(cid, []).append((pid, spec, cid))

    # ── 6. Patients (500 rows) ──
    patients_data = []
    for i in range(1, NUM_PATIENTS + 1):
        code = rng.choices(country_codes, weights=COUNTRY_WEIGHTS, k=1)[0]
        plan_id = rng.choices(plan_ids, weights=PLAN_WEIGHTS, k=1)[0]
        patients_data.append((
            f"PAT-{i:04d}",
            _random_dob(rng),
            rng.choice(["M", "F"]),
            country_ids[code],
            plan_id,
        ))
    conn.executemany(
        "INSERT INTO patients (patient_id, date_of_birth, gender, country_id, plan_id) "
        "VALUES (?, ?, ?, ?, ?)",
        patients_data,
    )
    patient_rows = conn.execute(
        "SELECT id, country_id, plan_id FROM patients"
    ).fetchall()
    patient_info = [(row[0], row[1], row[2]) for row in patient_rows]

    # ── 7. Claims (15,000 rows) ──
    claims_data = []
    for _ in range(NUM_CLAIMS):
        # Pick a random patient
        pat_id, pat_country_id, pat_plan_id = rng.choice(patient_info)

        # Pick provider: 70% same country, 30% any country
        if rng.random() < 0.70 and pat_country_id in providers_by_country:
            prov_id, prov_spec, _ = rng.choice(providers_by_country[pat_country_id])
        else:
            prov_id, prov_spec, _ = rng.choice(provider_info)

        # Determine diagnosis
        diagnosis = rng.choice(DIAGNOSES)

        # Determine benefit category: diagnosis override > specialty mapping > medical
        if diagnosis in DIAGNOSIS_TO_CATEGORY:
            benefit_cat = DIAGNOSIS_TO_CATEGORY[diagnosis]
        elif prov_spec in SPECIALTY_TO_CATEGORY:
            benefit_cat = SPECIALTY_TO_CATEGORY[prov_spec]
        else:
            benefit_cat = "medical"

        benefit_cat_id = cat_ids[benefit_cat]

        # Dates
        claim_date = _random_date(rng)
        status = rng.choices(STATUS_CHOICES, weights=STATUS_WEIGHTS, k=1)[0]

        # Billed amount
        amount_billed = _random_amount(rng)

        # Payment math
        if status == "approved":
            coverage_pct, copay = benefit_lookup[(pat_plan_id, benefit_cat)]
            pay_date = _payment_date(rng, claim_date)

            # 90% paid to provider, 10% reimbursed to patient
            if rng.random() < 0.90:
                paid_to_provider = round(amount_billed * coverage_pct, 2)
                reimbursed_to_patient = 0.0
            else:
                paid_to_provider = 0.0
                reimbursed_to_patient = round(amount_billed * coverage_pct, 2)

            covered_amount = paid_to_provider + reimbursed_to_patient
            patient_responsibility = round(amount_billed - covered_amount + copay, 2)
        elif status == "denied":
            pay_date = None
            paid_to_provider = 0.0
            reimbursed_to_patient = 0.0
            patient_responsibility = amount_billed
        else:  # pending
            pay_date = None
            paid_to_provider = 0.0
            reimbursed_to_patient = 0.0
            patient_responsibility = 0.0

        claims_data.append((
            pat_id,
            prov_id,
            benefit_cat_id,
            claim_date,
            pay_date,
            diagnosis,
            amount_billed,
            paid_to_provider,
            reimbursed_to_patient,
            patient_responsibility,
            status,
        ))

    conn.executemany(
        "INSERT INTO claims "
        "(patient_id, provider_id, benefit_category_id, claim_date, payment_date, "
        "diagnosis, amount_billed, amount_paid_to_provider, amount_reimbursed_to_patient, "
        "patient_responsibility, claim_status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        claims_data,
    )

    conn.commit()
    conn.close()
    return len(claims_data)
