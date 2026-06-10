"""Session save/load to JSON files."""

import json
import re
from datetime import datetime

from . import SESSIONS_DIR


def _serialize_content(content):
    """Serialize message content, handling Anthropic ContentBlock objects."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        result = []
        for item in content:
            if hasattr(item, "model_dump"):
                result.append(item.model_dump(mode="json"))
            elif isinstance(item, dict):
                result.append(item)
            else:
                result.append(str(item))
        return result
    if hasattr(content, "model_dump"):
        return content.model_dump(mode="json")
    return content


def save_session(
    messages: list[dict],
    model_key: str,
    total_input_tokens: int,
    total_output_tokens: int,
    total_cache_creation_tokens: int = 0,
    total_cache_read_tokens: int = 0,
    name: str | None = None,
) -> str:
    """Save a session to a JSON file. Returns the file path."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-z0-9_-]", "", name.replace(" ", "-").lower()) if name else "session"
    slug = slug or "session"
    filename = f"{timestamp}_{slug}.json"
    path = SESSIONS_DIR / filename

    serialized_messages = []
    for msg in messages:
        serialized_messages.append({
            "role": msg["role"],
            "content": _serialize_content(msg["content"]),
        })

    data = {
        "timestamp": datetime.now().isoformat(),
        "model": model_key,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_cache_creation_tokens": total_cache_creation_tokens,
        "total_cache_read_tokens": total_cache_read_tokens,
        "message_count": len(messages),
        "messages": serialized_messages,
    }

    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)

    return str(path)


def list_sessions() -> list[dict]:
    """List saved sessions with metadata. Returns list of dicts sorted newest first."""
    if not SESSIONS_DIR.exists():
        return []

    sessions = []
    for path in sorted(SESSIONS_DIR.glob("*.json"), reverse=True):
        try:
            with open(path) as f:
                data = json.load(f)
            sessions.append({
                "path": str(path),
                "filename": path.name,
                "timestamp": data.get("timestamp", "unknown"),
                "model": data.get("model", "unknown"),
                "message_count": data.get("message_count", 0),
                "total_input_tokens": data.get("total_input_tokens", 0),
                "total_output_tokens": data.get("total_output_tokens", 0),
            })
        except (json.JSONDecodeError, KeyError):
            continue

    return sessions


def load_session(path: str) -> dict:
    """Load a session from a JSON file. Returns the full session data."""
    with open(path) as f:
        return json.load(f)
