"""DataClaude — CLI tool for medical claims data analysis with Claude."""

import os
from pathlib import Path

__version__ = "0.2.0"

# Centralized path constants — override with DATACLAUDE_DATA_DIR env var.
# Note: this reads a real env var, not .env (load_dotenv runs later in the CLI).
DATA_DIR = Path(
    os.environ.get("DATACLAUDE_DATA_DIR")
    or Path(__file__).resolve().parent.parent / "data"
).resolve()
DB_PATH = DATA_DIR / "claims.db"
SESSIONS_DIR = DATA_DIR / "sessions"
HISTORY_FILE = DATA_DIR / ".dataclaude_history"
