"""Canned query definitions for quick analysis shortcuts."""

from dataclasses import dataclass


@dataclass
class Bookmark:
    name: str
    description: str
    question: str


BOOKMARKS: list[Bookmark] = [
    Bookmark(
        name="top-diagnoses",
        description="Top 10 diagnoses by claim count",
        question="What are the top 10 most common diagnoses by number of claims? Show count and percentage.",
    ),
    Bookmark(
        name="monthly-trend",
        description="Monthly claim volume and amounts",
        question="Show me the monthly trend of total claims and total amount paid for each month, ordered chronologically.",
    ),
    Bookmark(
        name="expensive-claims",
        description="Highest value claims",
        question="What are the 15 most expensive individual claims? Show patient ID, diagnosis, amount, date, and status.",
    ),
    Bookmark(
        name="denial-rate",
        description="Denial rates by diagnosis",
        question="What is the denial rate for each diagnosis? Show diagnosis, total claims, denied claims, and denial percentage, sorted by denial rate descending.",
    ),
    Bookmark(
        name="patient-summary",
        description="Top patients by total spend",
        question="Who are the top 10 patients by total amount paid? Show patient ID, number of claims, total amount, and average claim amount.",
    ),
    Bookmark(
        name="status-breakdown",
        description="Claim status distribution",
        question="Give me a breakdown of claims by status — count, total amount, and average amount for each status (approved, denied, pending).",
    ),
    Bookmark(
        name="seasonal",
        description="Seasonal patterns in claims",
        question="Analyze seasonal patterns: group claims by quarter, showing total claims, total amount, and average claim amount per quarter.",
    ),
    Bookmark(
        name="high-utilizers",
        description="Patients with most claims",
        question="Find the top 10 high-utilizer patients — those with the most claims. Show patient ID, claim count, distinct diagnoses count, total amount, and date range.",
    ),
    Bookmark(
        name="amount-distribution",
        description="Distribution of claim amounts",
        question="Show the distribution of claim amounts in buckets: $0-100, $100-500, $500-1000, $1000-2000, $2000+. Show count and percentage for each bucket.",
    ),
    Bookmark(
        name="diagnosis-cost",
        description="Average cost by diagnosis",
        question="What is the average claim amount for each diagnosis? Sort by average amount descending and include claim count.",
    ),
]

BOOKMARK_MAP: dict[str, Bookmark] = {b.name: b for b in BOOKMARKS}


def get_bookmark(name: str) -> Bookmark | None:
    """Look up a bookmark by name."""
    return BOOKMARK_MAP.get(name)


def list_bookmark_names() -> list[str]:
    """Return all bookmark names for tab completion."""
    return [b.name for b in BOOKMARKS]
