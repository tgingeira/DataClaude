# DataClaude — Project Conventions

## Overview
Python CLI tool that uses Claude to answer natural language questions about a normalized medical claims database (7 tables) in SQLite.

## Tech Stack
- **Python 3.13+** managed by `uv`
- **SQLite** (built-in `sqlite3`) for data storage
- **Anthropic SDK** for Claude API
- **Click** for CLI commands
- **Rich** for terminal output formatting
- **prompt-toolkit** for REPL history, arrow keys, tab completion
- **plotext** for terminal-native charts
- **Streamlit** for web GUI (optional: `uv sync --extra web`)
- **Plotly** for interactive web charts (optional, bundled with web)
- **python-dotenv** for `.env` file loading

## Project Structure
```
dataclaude/           # Flat layout (no src/)
├── __init__.py       # Package marker + __version__
├── __main__.py       # Allows `python -m dataclaude`
├── cli.py            # Click CLI commands (seed, chat), REPL loop, all command handlers
├── db.py             # Database connection, schema, query execution, stats
├── seed.py           # Synthetic data generation (7 tables, 15k claims)
├── agent.py          # Claude API conversation logic (sync + streaming)
├── banner.py         # Intro screen with Unicode block art + DB stats
├── bookmarks.py      # Canned query definitions (/q command)
├── charts.py         # Terminal chart rendering via plotext
├── history.py        # Session save/load to JSON
├── app.py            # Streamlit web GUI (optional)
└── web_charts.py     # Plotly chart rendering for web GUI
```

## Commands
```bash
uv run dataclaude seed    # Generate SQLite DB with 7 tables (~15k claims)
uv run dataclaude chat    # Start interactive chat REPL
uv run dataclaude web     # Launch Streamlit web GUI (requires: uv sync --extra web)
```

## macOS Sequoia + Python 3.13 Workaround
On macOS Sequoia, `uv` binaries carry the `com.apple.provenance` xattr which propagates
to files they create. This causes `.pth` files starting with `_` (like `_dataclaude.pth`)
to get the `UF_HIDDEN` flag. Python 3.13's `site.py` skips hidden `.pth` files, breaking
editable installs.

**Fix:** A `sitecustomize.py` in `.venv/lib/python3.13/site-packages/` re-processes hidden
`.pth` files at startup. If the venv is recreated, restore it:
```bash
cp setup/sitecustomize.py .venv/lib/python3.13/site-packages/
```

**Alternative:** Use `python -m` which always adds CWD to `sys.path`:
```bash
uv run python -m dataclaude chat
```

## Chat Commands
| Command | Description |
|---|---|
| `/help` | Show all commands |
| `/schema` | Show database schema (no API call) |
| `/q` / `/q <name>` | List or run canned queries |
| `/chart` | Visualize last query result as terminal chart |
| `/save [name]` | Save current session to JSON |
| `/load` | Load a saved session |
| `/compare` | Compare 2 models on the same question |
| `/sql` | Toggle SQL display (off → on-error → always) |
| `/cost` | Show session token usage and estimated cost |
| `export` | Export last query result to CSV |
| `1`, `2`, `3` | Select a follow-up suggestion |
| `quit` / `exit` | Exit (prompts to save session) |

## Database Schema (7 tables)
- **countries** (14) — code, name, region (US, CA, GB, DE, JP, IN, etc.)
- **providers** (200) — name, specialty, facility_type, country_id FK
- **plans** (8) — name, tier (bronze/silver/gold/platinum), premium, deductible, oop_max
- **benefit_categories** (5) — medical, dental, vision, pharmacy, mental_health
- **plan_benefits** (40) — plan_id FK × benefit_category_id FK → coverage_pct, copay, annual_limit
- **patients** (500) — patient_id (text), date_of_birth, gender, country_id FK, plan_id FK
- **claims** (15k) — patient_id (integer FK), provider_id FK, benefit_category_id FK, claim_date, payment_date, diagnosis, amount_billed, amount_paid_to_provider, amount_reimbursed_to_patient, patient_responsibility, claim_status

## Key Conventions
- All SQL execution is **read-only** (SELECT only) in chat mode
- Data directory defaults to `~/.dataclaude/data/` (override with `DATACLAUDE_DATA_DIR` env var)
- Database lives at `<DATA_DIR>/claims.db`
- `ANTHROPIC_API_KEY` loaded from `.env` via python-dotenv or from environment
- Default model: `claude-sonnet-4-5-20250929`
- Seed uses fixed random seed (42) for reproducibility
- Responses are streamed via `Rich.Live` with progressive Markdown rendering
- Claude suggests 3 follow-up questions after each answer
- Sessions saved to `<DATA_DIR>/sessions/` as JSON
- REPL history persisted at `<DATA_DIR>/.dataclaude_history`

## Web GUI (Streamlit)
Optional browser-based interface. Install with `uv sync --extra web`, launch with `uv run dataclaude web`.

- `app.py` — main Streamlit app (sidebar + chat interface)
- `web_charts.py` — Plotly chart rendering (replaces plotext for web)
- Uses `st.session_state` for agent, messages, and UI state
- `StreamAdapter` class wraps `ask_stream()` for `st.write_stream()`
- DB connection cached via `@st.cache_resource` with `check_same_thread=False`

## Dependencies
Managed in `pyproject.toml`, installed via `uv sync`. Web GUI extras: `uv sync --extra web`.
