# DataClaude

A Python CLI tool that uses Claude to answer natural language questions about medical claims data stored in SQLite. Features a normalized 7-table schema with 15,000 claims across 14 countries, streamed responses, terminal charts, canned queries, model comparison, and session management.

Ask questions like *"What's the denial rate by diagnosis?"* or *"Compare plan tiers by approval rate"* and get instant answers powered by Claude's SQL generation and interpretation.

## Requirements

- **Python 3.13+**
- **[uv](https://docs.astral.sh/uv/)** — Python package manager (install: `curl -LsSf https://astral.sh/uv/install.sh | sh`)
- **[Anthropic API key](https://console.anthropic.com/)** — sign up and create a key

## Setup

```bash
# 1. Clone the repo
git clone <repo-url>
cd DataClaude

# 2. Install dependencies
uv sync

# 3. Add your API key
cp .env.example .env
# Then edit .env and replace sk-ant-your-key-here with your actual key
```

## Usage

### 1. Seed the database

Generate a SQLite database with 7 normalized tables and ~15,000 synthetic claims:

```bash
uv run dataclaude seed
```

This creates `~/.dataclaude/data/claims.db` (override with `DATACLAUDE_DATA_DIR` env var) with claims spanning all of 2025 across 14 countries, 200 providers, 500 patients, and 8 insurance plans.

### 2. Chat with your data

```bash
uv run dataclaude chat                # interactive model picker
uv run dataclaude chat -m sonnet      # skip picker, use Sonnet
uv run dataclaude chat -m haiku       # fastest/cheapest
uv run dataclaude chat -m opus        # most capable
```

Example questions:
- "What are the top 10 diagnoses by claim count?"
- "Show me denial rates by country"
- "Compare plan tiers by average claim amount and approval rate"
- "Who are the top 5 high-utilizer patients?"
- "Break down claims by benefit category"

### 3. Web GUI (optional)

A browser-based interface with interactive tables, Plotly charts, and clickable follow-ups:

```bash
uv sync --extra web              # install Streamlit + Plotly
uv run dataclaude web            # launch on http://localhost:8501
uv run dataclaude web -p 8502   # custom port
```

### 4. Chat commands (CLI)

| Command | Description |
|---|---|
| `/help` | Show all commands |
| `/schema` | Show database schema (no API call) |
| `/q` | List 14 canned queries |
| `/q <name>` | Run a canned query (e.g. `/q denial-rate`) |
| `/chart` | Visualize last query result as a terminal chart |
| `/save [name]` | Save current session to JSON |
| `/load` | Load a saved session |
| `/compare` | Compare 2 models on the same question |
| `/sql` | Toggle SQL display (off → on-error → always) |
| `/cost` | Show session token usage and estimated cost |
| `export` | Export last query result to CSV |
| `1`, `2`, `3` | Select a follow-up suggestion |
| `quit` / `exit` | Exit (prompts to save session) |

## How It Works

1. On startup, the tool reads the SQLite schema and sends it to Claude as context
2. When you ask a question, Claude generates SQL queries using the 7-table schema
3. The tool executes queries (read-only) and streams Claude's response in real-time
4. Claude interprets the results, formats the answer, and suggests 3 follow-up questions
5. Conversation history is maintained for follow-up questions

## Database Schema

7 normalized tables linked by foreign keys:

| Table | Rows | Key Columns |
|---|---|---|
| **countries** | 14 | code, name, region |
| **providers** | 200 | name, specialty, facility_type, country_id FK |
| **plans** | 8 | name, tier (bronze/silver/gold/platinum), premium, deductible, oop_max |
| **benefit_categories** | 5 | medical, dental, vision, pharmacy, mental_health |
| **plan_benefits** | 40 | plan_id FK, benefit_category_id FK, coverage_pct, copay, annual_limit |
| **patients** | 500 | patient_id (text), date_of_birth, gender, country_id FK, plan_id FK |
| **claims** | 15,000 | patient_id (integer FK), provider_id FK, benefit_category_id FK, claim_date, diagnosis, amount_billed, amount_paid_to_provider, amount_reimbursed_to_patient, patient_responsibility, claim_status |

## Troubleshooting

**`ModuleNotFoundError: No module named 'dataclaude'`** on macOS Sequoia:

macOS Sequoia can mark internal Python files as hidden, breaking the install. Fix with:
```bash
cp setup/sitecustomize.py .venv/lib/python3.13/site-packages/
```

Or use this alternative command which always works:
```bash
uv run python -m dataclaude chat
```

## License

MIT
