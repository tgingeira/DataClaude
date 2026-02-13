# DataClaude — Project Conventions

## Overview
Python CLI tool that uses Claude to answer natural language questions about medical claims data in SQLite.

## Tech Stack
- **Python 3.13+** managed by `uv`
- **SQLite** (built-in `sqlite3`) for data storage
- **Anthropic SDK** for Claude API
- **Click** for CLI commands
- **Rich** for terminal output formatting

## Project Structure
```
dataclaude/           # Flat layout (no src/)
├── __init__.py       # Package marker
├── __main__.py       # Allows `python -m dataclaude`
├── cli.py            # Click CLI commands (seed, chat)
├── db.py             # Database connection, schema, query execution
├── seed.py           # Synthetic data generation
└── agent.py          # Claude API conversation logic
```

## Commands
```bash
uv run dataclaude seed    # Generate SQLite DB with ~10k claims
uv run dataclaude chat    # Start interactive chat REPL
```

## Key Conventions
- All SQL execution is **read-only** (SELECT only) in chat mode
- Database lives at `data/claims.db` (gitignored)
- `ANTHROPIC_API_KEY` must be set as environment variable
- Default model: `claude-sonnet-4-5-20250929`
- Seed uses fixed random seed (42) for reproducibility

## Dependencies
Managed in `pyproject.toml`, installed via `uv sync`.
