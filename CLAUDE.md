# DataClaude — Project Conventions

## Overview
Python CLI tool that uses Claude to answer natural language questions about medical claims data in SQLite.

## Tech Stack
- **Python 3.13+** managed by `uv`
- **SQLite** (built-in `sqlite3`) for data storage
- **Anthropic SDK** for Claude API
- **Click** for CLI commands
- **Rich** for terminal output formatting
- **prompt-toolkit** for REPL history, arrow keys, tab completion
- **plotext** for terminal-native charts
- **python-dotenv** for `.env` file loading

## Project Structure
```
dataclaude/           # Flat layout (no src/)
├── __init__.py       # Package marker + __version__
├── __main__.py       # Allows `python -m dataclaude`
├── cli.py            # Click CLI commands (seed, chat), REPL loop, all command handlers
├── db.py             # Database connection, schema, query execution, stats
├── seed.py           # Synthetic data generation
├── agent.py          # Claude API conversation logic (sync + streaming)
├── banner.py         # Intro screen with Unicode block art + DB stats
├── bookmarks.py      # Canned query definitions (/q command)
├── charts.py         # Terminal chart rendering via plotext
└── history.py        # Session save/load to JSON
```

## Commands
```bash
uv run dataclaude seed    # Generate SQLite DB with ~10k claims
uv run dataclaude chat    # Start interactive chat REPL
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
| `export` | Export last query result to CSV |
| `1`, `2`, `3` | Select a follow-up suggestion |
| `quit` / `exit` | Exit (prompts to save session) |

## Key Conventions
- All SQL execution is **read-only** (SELECT only) in chat mode
- Database lives at `data/claims.db` (gitignored)
- `ANTHROPIC_API_KEY` loaded from `.env` via python-dotenv or from environment
- Default model: `claude-sonnet-4-5-20250929`
- Seed uses fixed random seed (42) for reproducibility
- Responses are streamed via `Rich.Live` with progressive Markdown rendering
- Claude suggests 3 follow-up questions after each answer
- Sessions saved to `data/sessions/` as JSON
- REPL history persisted at `data/.dataclaude_history`

## Dependencies
Managed in `pyproject.toml`, installed via `uv sync`.
