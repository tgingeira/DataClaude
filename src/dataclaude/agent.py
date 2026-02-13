"""Claude API conversation logic with SQL tool use."""

import json
import sqlite3

import anthropic

from .db import execute_query, get_schema_description

MODEL = "claude-sonnet-4-5-20250929"

EXECUTE_SQL_TOOL = {
    "name": "execute_sql",
    "description": (
        "Execute a read-only SQL query against the medical claims SQLite database. "
        "Only SELECT statements are allowed. Use this to answer questions about the data."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "A SELECT SQL query to execute against the claims database",
            }
        },
        "required": ["query"],
    },
}


def build_system_prompt(conn: sqlite3.Connection) -> str:
    """Build the system prompt with database schema and instructions."""
    schema = get_schema_description(conn)
    return (
        "You are a medical claims data analyst. You have access to a SQLite database "
        "containing medical insurance claims data.\n\n"
        f"{schema}\n\n"
        "When the user asks a question about the data, use the execute_sql tool to "
        "query the database. You can make multiple queries if needed. After getting "
        "results, provide a clear, concise answer. Format numbers nicely (use commas, "
        "round percentages to 1 decimal place, format currency with $ signs).\n\n"
        "Important:\n"
        "- Only use SELECT statements\n"
        "- The claim_date column uses ISO format (YYYY-MM-DD)\n"
        "- Use SQLite-compatible SQL syntax\n"
        "- If a query returns too many rows, use LIMIT"
    )


def handle_tool_call(
    conn: sqlite3.Connection, tool_name: str, tool_input: dict
) -> str:
    """Execute a tool call and return the result as a string."""
    if tool_name != "execute_sql":
        return json.dumps({"error": f"Unknown tool: {tool_name}"})

    query = tool_input.get("query", "")
    try:
        result = execute_query(conn, query)
        return json.dumps(result, default=str)
    except (ValueError, sqlite3.Error) as e:
        return json.dumps({"error": str(e)})


class ChatAgent:
    """Manages a conversation with Claude about the claims database."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.client = anthropic.Anthropic()
        self.system_prompt = build_system_prompt(conn)
        self.messages: list[dict] = []

    def ask(self, question: str) -> str:
        """Send a question and return Claude's final text response."""
        self.messages.append({"role": "user", "content": question})

        while True:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=self.system_prompt,
                tools=[EXECUTE_SQL_TOOL],
                messages=self.messages,
            )

            # Collect the assistant message
            self.messages.append({"role": "assistant", "content": response.content})

            # If the model wants to use a tool, handle it
            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        result = handle_tool_call(
                            self.conn, block.name, block.input
                        )
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                self.messages.append({"role": "user", "content": tool_results})
                continue

            # Extract text response
            text_parts = [
                block.text for block in response.content if block.type == "text"
            ]
            return "\n".join(text_parts)
