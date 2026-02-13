"""Synthetic medical claims data generation."""

import random
from datetime import date, timedelta

from .db import create_schema, get_connection

RANDOM_SEED = 42
NUM_PATIENTS = 500
NUM_CLAIMS = 10_000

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
]

# Weights per month (1=Jan, 12=Dec) — more claims in winter
MONTH_WEIGHTS = [1.3, 1.2, 1.1, 1.0, 0.9, 0.8, 0.8, 0.85, 0.9, 1.0, 1.1, 1.3]

STATUS_CHOICES = ["approved", "denied", "pending"]
STATUS_WEIGHTS = [0.70, 0.15, 0.15]


def _random_date(rng: random.Random, year: int = 2025) -> str:
    """Generate a random date in the given year, weighted by month."""
    month = rng.choices(range(1, 13), weights=MONTH_WEIGHTS, k=1)[0]
    # Days in month
    if month == 12:
        days_in_month = (date(year + 1, 1, 1) - date(year, month, 1)).days
    else:
        days_in_month = (date(year, month + 1, 1) - date(year, month, 1)).days
    day = rng.randint(1, days_in_month)
    return date(year, month, day).isoformat()


def _random_amount(rng: random.Random) -> float:
    """Generate a realistic claim amount (skewed toward lower values)."""
    # 70% chance: $10-$500, 25% chance: $500-$2000, 5% chance: $2000-$5000
    r = rng.random()
    if r < 0.70:
        amount = rng.uniform(10, 500)
    elif r < 0.95:
        amount = rng.uniform(500, 2000)
    else:
        amount = rng.uniform(2000, 5000)
    return round(amount, 2)


def generate_claims() -> None:
    """Generate and insert ~10,000 synthetic claims into the database."""
    rng = random.Random(RANDOM_SEED)
    patient_ids = [f"PAT-{i:04d}" for i in range(1, NUM_PATIENTS + 1)]

    conn = get_connection()
    create_schema(conn)

    # Clear existing data
    conn.execute("DELETE FROM claims")

    claims = []
    for _ in range(NUM_CLAIMS):
        claims.append((
            rng.choice(patient_ids),
            _random_date(rng),
            rng.choice(DIAGNOSES),
            _random_amount(rng),
            rng.choices(STATUS_CHOICES, weights=STATUS_WEIGHTS, k=1)[0],
        ))

    conn.executemany(
        "INSERT INTO claims (patient_id, claim_date, diagnosis, amount_paid, claim_status) "
        "VALUES (?, ?, ?, ?, ?)",
        claims,
    )
    conn.commit()
    conn.close()
