# DataClaude

A Python CLI tool that uses Claude to answer natural language questions about medical claims data stored in SQLite.

Ask questions like *"What's the denial rate by diagnosis?"* or *"Show me the top 5 patients by total amount paid"* and get instant answers powered by Claude's SQL generation and interpretation.

## Setup

Requires [uv](https://docs.astral.sh/uv/) for Python and dependency management.

```bash
# Clone and install
git clone <repo-url>
cd DataClaude
uv sync

# Set your Anthropic API key
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Usage

### 1. Seed the database

Generate a SQLite database with ~10,000 synthetic medical claims:

```bash
uv run dataclaude seed
```

This creates `data/claims.db` with claims data spanning all of 2025.

### 2. Chat with your data

Start an interactive session to ask questions about the claims:

```bash
uv run dataclaude chat
```

Example questions:
- "How many claims were filed in January?"
- "What's the most common diagnosis?"
- "Show me the top 5 patients by total amount paid"
- "What's the denial rate by diagnosis?"
- "Compare average claim amounts between approved and denied claims"

Type `quit` or `exit` to end the session.

## How It Works

1. On startup, the tool reads the SQLite schema and sends it to Claude as context
2. When you ask a question, Claude generates a SQL query
3. The tool executes the query (read-only) against the database
4. Claude interprets the results and provides a natural language answer
5. Conversation history is maintained for follow-up questions

## Data Schema

The `claims` table contains:

| Column       | Type    | Description                                |
|-------------|---------|-------------------------------------------|
| id          | INTEGER | Primary key                                |
| patient_id  | TEXT    | Patient identifier (PAT-0001 to PAT-0500) |
| claim_date  | TEXT    | Date of claim (2025-01-01 to 2025-12-31)  |
| diagnosis   | TEXT    | Diagnosis description                      |
| amount_paid | REAL    | Dollar amount ($10 - $5,000)              |
| claim_status| TEXT    | approved / denied / pending                |

## License

MIT
