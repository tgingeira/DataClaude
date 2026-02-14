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
        question="Show me the monthly trend of total claims and total amount billed for each month, ordered chronologically.",
    ),
    Bookmark(
        name="expensive-claims",
        description="Highest value claims",
        question="What are the 15 most expensive individual claims? Show patient ID (the text one), diagnosis, amount billed, provider name, country, date, and status.",
    ),
    Bookmark(
        name="denial-rate",
        description="Denial rates by diagnosis",
        question="What is the denial rate for each diagnosis? Show diagnosis, total claims, denied claims, and denial percentage, sorted by denial rate descending.",
    ),
    Bookmark(
        name="patient-summary",
        description="Top patients by total spend",
        question="Who are the top 10 patients by total amount billed? Show patient ID, country, plan name, number of claims, total billed, and total patient responsibility.",
    ),
    Bookmark(
        name="status-breakdown",
        description="Claim status distribution",
        question="Give me a breakdown of claims by status — count, total amount billed, average amount billed, and total patient responsibility for each status.",
    ),
    Bookmark(
        name="country-analysis",
        description="Claims by country",
        question="Show claims breakdown by country: total claims, total amount billed, average claim amount, approval rate, and number of patients. Sort by total billed descending.",
    ),
    Bookmark(
        name="provider-top",
        description="Top providers by claim volume",
        question="Who are the top 10 providers by number of claims? Show provider name, specialty, facility type, country, claim count, and total amount billed.",
    ),
    Bookmark(
        name="plan-comparison",
        description="Plan tier comparison",
        question="Compare plan tiers (bronze, silver, gold, platinum): show number of patients, total claims, average amount billed, average coverage (amount paid by insurer vs billed), and denial rate for each tier.",
    ),
    Bookmark(
        name="benefit-category",
        description="Claims by benefit category",
        question="Break down claims by benefit category (medical, dental, vision, pharmacy, mental_health): show claim count, total billed, average billed, approval rate, and average patient responsibility.",
    ),
    Bookmark(
        name="seasonal",
        description="Seasonal patterns in claims",
        question="Analyze seasonal patterns: group claims by quarter, showing total claims, total amount billed, and average claim amount per quarter.",
    ),
    Bookmark(
        name="high-utilizers",
        description="Patients with most claims",
        question="Find the top 10 high-utilizer patients — those with the most claims. Show patient ID, country, plan, claim count, distinct diagnoses count, total billed, and date range.",
    ),
    Bookmark(
        name="amount-distribution",
        description="Distribution of claim amounts",
        question="Show the distribution of billed amounts in buckets: $0-100, $100-500, $500-1000, $1000-2000, $2000-5000, $5000+. Show count and percentage for each bucket.",
    ),
    Bookmark(
        name="diagnosis-cost",
        description="Average cost by diagnosis",
        question="What is the average billed amount for each diagnosis? Sort by average amount descending and include claim count.",
    ),
]

BOOKMARK_MAP: dict[str, Bookmark] = {b.name: b for b in BOOKMARKS}


def get_bookmark(name: str) -> Bookmark | None:
    """Look up a bookmark by name."""
    return BOOKMARK_MAP.get(name)


def list_bookmark_names() -> list[str]:
    """Return all bookmark names for tab completion."""
    return [b.name for b in BOOKMARKS]
