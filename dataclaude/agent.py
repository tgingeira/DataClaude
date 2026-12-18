"""Claude API conversation logic with SQL tool use."""

import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Generator

import anthropic

from .db import execute_query, get_schema_description

MODELS = {
    "sonnet": {
        "id": "claude-sonnet-4-6",
        "name": "Claude Sonnet 4.6",
        "description": "Balanced speed and accuracy",
        "strengths": "Good SQL generation, fast responses, cost-effective",
        "weaknesses": "May miss nuance in complex multi-step analysis",
        "price_input": 3.0,
        "price_output": 15.0,
    },
    "haiku": {
        "id": "claude-haiku-4-5-20251001",
        "name": "Claude Haiku 4.5",
        "description": "Fastest and cheapest",
        "strengths": "Very fast, lowest cost, great for simple counts and lookups",
        "weaknesses": "Less accurate on complex queries, may need corrections",
        "price_input": 1.0,
        "price_output": 5.0,
    },
    "opus": {
        "id": "claude-opus-4-6",
        "name": "Claude Opus 4.6",
        "description": "Most capable",
        "strengths": "Best at complex analysis, multi-step reasoning, detailed insights",
        "weaknesses": "Slower responses, higher cost than Sonnet",
        "price_input": 5.0,
        "price_output": 25.0,
    },
}
DEFAULT_MODEL = "sonnet"

# Cap on rows serialized into a tool result. Claude sees at most this many rows
# per query; the full result is still kept locally for /chart and export.
MAX_TOOL_RESULT_ROWS = 200

# Cache write costs 1.25x input price, cache read costs 0.1x.
CACHE_WRITE_MULTIPLIER = 1.25
CACHE_READ_MULTIPLIER = 0.10


def calc_cost(
    model_key: str,
    input_tokens: int,
    output_tokens: int,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float:
    """Estimated cost in USD for a call or session."""
    m = MODELS[model_key]
    return (
        input_tokens * m["price_input"]
        + cache_creation_tokens * m["price_input"] * CACHE_WRITE_MULTIPLIER
        + cache_read_tokens * m["price_input"] * CACHE_READ_MULTIPLIER
        + output_tokens * m["price_output"]
    ) / 1_000_000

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

FOLLOWUP_INSTRUCTION = (
    "\n\nAfter answering, always suggest 3 natural follow-up questions the user might ask. "
    "Format them at the very end of your response like this:\n"
    "---\n"
    "[1] First follow-up question?\n"
    "[2] Second follow-up question?\n"
    "[3] Third follow-up question?"
)


@dataclass
class ChatResponse:
    """Response from a single ask() call."""
    text: str
    input_tokens: int
    output_tokens: int
    cache_creation_tokens: int = 0
    cache_read_tokens: int = 0


@dataclass
class StreamEvent:
    """Event emitted during streaming."""
    type: str  # "text_delta", "tool_start", "tool_result", "done"
    data: str = ""
    sql: str = ""     # SQL query text (on tool_start events)
    error: bool = False  # Whether tool_result is an error


def parse_followups(text: str) -> tuple[str, list[str]]:
    """Split response text into clean text and follow-up suggestions."""
    # Lenient about blank lines, longer rules, and bolded [n] markers.
    pattern = (
        r"\n-{3,}\s*\n\s*\**\[1\]\**\s*(.+?)"
        r"\n\s*\**\[2\]\**\s*(.+?)"
        r"\n\s*\**\[3\]\**\s*(.+?)$"
    )
    match = re.search(pattern, text.strip())
    if match:
        clean = text[:match.start()].rstrip()
        followups = [match.group(1).strip(), match.group(2).strip(), match.group(3).strip()]
        return clean, followups
    return text, []


def build_system_prompt(conn: sqlite3.Connection) -> str:
    """Build the system prompt with database schema and instructions."""
    schema = get_schema_description(conn)
    return (
        "You are a medical claims data analyst. You have access to a SQLite database "
        "with a normalized schema of 7 tables covering global medical insurance claims.\n\n"
        f"{schema}\n\n"
        "When the user asks a question about the data, use the execute_sql tool to "
        "query the database. You can make multiple queries if needed. After getting "
        "results, provide a clear, concise answer. Format numbers nicely (use commas, "
        "round percentages to 1 decimal place, format currency with $ signs).\n\n"
        "Important:\n"
        "- Only use SELECT statements\n"
        "- The database has 7 tables linked by foreign keys: countries, providers, plans, "
        "benefit_categories, plan_benefits, patients, and claims\n"
        "- Use JOINs to combine data across tables (e.g., claims JOIN patients JOIN countries)\n"
        "- claims.patient_id is an INTEGER FK to patients.id (not the text patient_id)\n"
        "- patients.patient_id is the human-readable TEXT identifier (e.g., 'PAT-0001')\n"
        "- Date columns (claim_date, payment_date, date_of_birth) use ISO format (YYYY-MM-DD)\n"
        "- payment_date is NULL for pending and denied claims\n"
        "- Payment split: amount_billed = amount_paid_to_provider + amount_reimbursed_to_patient + patient_responsibility (for approved claims, minus copay)\n"
        "- Denied claims: all payment amounts are 0, patient_responsibility = amount_billed\n"
        "- Pending claims: all payment amounts are 0\n"
        "- Use SQLite-compatible SQL syntax\n"
        "- If a query returns too many rows, use LIMIT\n"
        f"- Tool results are capped at {MAX_TOOL_RESULT_ROWS} rows; if a result has "
        '"truncated": true, refine the query with aggregation or LIMIT instead of '
        "relying on the partial rows\n\n"
        "You are strictly a medical claims data analyst. You must ONLY answer questions "
        "related to the medical claims data in the database. If a user asks about anything "
        "unrelated to the claims data (e.g., general knowledge, coding, creative writing), "
        "politely decline and remind them this tool is for medical claims analysis only. "
        "Do not generate code, write stories, or answer questions outside the scope of "
        "this database."
        + FOLLOWUP_INSTRUCTION
    )


def handle_tool_call(
    conn: sqlite3.Connection, tool_name: str, tool_input: dict
) -> tuple[str, dict | None]:
    """Execute a tool call and return the result string and raw result dict."""
    if tool_name != "execute_sql":
        return json.dumps({"error": f"Unknown tool: {tool_name}"}), None

    query = tool_input.get("query", "")
    try:
        result = execute_query(conn, query)
        payload = result
        if result["row_count"] > MAX_TOOL_RESULT_ROWS:
            payload = {
                "columns": result["columns"],
                "rows": result["rows"][:MAX_TOOL_RESULT_ROWS],
                "row_count": result["row_count"],
                "truncated": True,
                "note": (
                    f"Showing first {MAX_TOOL_RESULT_ROWS} of "
                    f"{result['row_count']} rows. Refine with aggregation or LIMIT."
                ),
            }
        return json.dumps(payload, default=str), result
    except (ValueError, sqlite3.Error) as e:
        return json.dumps({"error": str(e)}), None


class ChatAgent:
    """Manages a conversation with Claude about the claims database."""

    def __init__(self, conn: sqlite3.Connection, model: str = DEFAULT_MODEL):
        self.conn = conn
        self.client = anthropic.Anthropic()
        self.model_key = model
        self.model_config = MODELS[model]
        self.system_prompt = build_system_prompt(conn)
        # Block-level cache breakpoint: caches the tool definitions + system
        # prompt prefix so the schema isn't re-billed at full price every call.
        self.system_param = [{
            "type": "text",
            "text": self.system_prompt,
            "cache_control": {"type": "ephemeral"},
        }]
        self.messages: list[dict] = []
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_cache_creation_tokens = 0
        self.total_cache_read_tokens = 0
        self.last_query_result: dict | None = None

    def load_session_data(self, session_data: dict) -> None:
        """Restore messages and token counts from a saved session."""
        self.messages = session_data.get("messages", [])
        self.total_input_tokens = session_data.get("total_input_tokens", 0)
        self.total_output_tokens = session_data.get("total_output_tokens", 0)
        self.total_cache_creation_tokens = session_data.get("total_cache_creation_tokens", 0)
        self.total_cache_read_tokens = session_data.get("total_cache_read_tokens", 0)

    def ask(self, question: str) -> ChatResponse:
        """Send a question and return Claude's final text response with token usage."""
        checkpoint = len(self.messages)
        prev_query_result = self.last_query_result
        self.messages.append({"role": "user", "content": question})
        self.last_query_result = None

        call_input_tokens = 0
        call_output_tokens = 0
        call_cache_creation = 0
        call_cache_read = 0

        try:
            while True:
                response = self.client.messages.create(
                    model=self.model_config["id"],
                    max_tokens=4096,
                    system=self.system_param,
                    tools=[EXECUTE_SQL_TOOL],
                    messages=self.messages,
                )

                call_input_tokens += response.usage.input_tokens
                call_output_tokens += response.usage.output_tokens
                call_cache_creation += response.usage.cache_creation_input_tokens or 0
                call_cache_read += response.usage.cache_read_input_tokens or 0

                # Collect the assistant message
                self.messages.append({"role": "assistant", "content": response.content})

                # If the model wants to use a tool, handle it
                if response.stop_reason == "tool_use":
                    tool_results = []
                    for block in response.content:
                        if block.type == "tool_use":
                            result_str, result_dict = handle_tool_call(
                                self.conn, block.name, block.input
                            )
                            if result_dict is not None:
                                self.last_query_result = result_dict
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result_str,
                            })
                    self.messages.append({"role": "user", "content": tool_results})
                    continue

                # Accumulate session totals
                self.total_input_tokens += call_input_tokens
                self.total_output_tokens += call_output_tokens
                self.total_cache_creation_tokens += call_cache_creation
                self.total_cache_read_tokens += call_cache_read

                # Extract text response
                text_parts = [
                    block.text for block in response.content if block.type == "text"
                ]
                return ChatResponse(
                    text="\n".join(text_parts),
                    input_tokens=call_input_tokens,
                    output_tokens=call_output_tokens,
                    cache_creation_tokens=call_cache_creation,
                    cache_read_tokens=call_cache_read,
                )
        except BaseException:
            # Roll back to the last complete state so the history never ends
            # with a tool_use block missing its tool_result (which would 400
            # every subsequent request) or a dangling re-billed user message.
            del self.messages[checkpoint:]
            self.last_query_result = prev_query_result
            self._add_to_totals(call_input_tokens, call_output_tokens, call_cache_creation, call_cache_read)
            raise

    def ask_stream(self, question: str) -> Generator[StreamEvent, None, ChatResponse]:
        """Stream a response, yielding events. Final return is the ChatResponse."""
        checkpoint = len(self.messages)
        prev_query_result = self.last_query_result
        self.messages.append({"role": "user", "content": question})
        self.last_query_result = None
        completed = False

        call_input_tokens = 0
        call_output_tokens = 0
        call_cache_creation = 0
        call_cache_read = 0

        try:
            while True:
                with self.client.messages.stream(
                    model=self.model_config["id"],
                    max_tokens=4096,
                    system=self.system_param,
                    tools=[EXECUTE_SQL_TOOL],
                    messages=self.messages,
                ) as stream:
                    # Yield text deltas as they arrive
                    for text in stream.text_stream:
                        yield StreamEvent(type="text_delta", data=text)

                    # Get the final message for metadata
                    response = stream.get_final_message()

                call_input_tokens += response.usage.input_tokens
                call_output_tokens += response.usage.output_tokens
                call_cache_creation += response.usage.cache_creation_input_tokens or 0
                call_cache_read += response.usage.cache_read_input_tokens or 0

                self.messages.append({"role": "assistant", "content": response.content})

                if response.stop_reason == "tool_use":
                    tool_results = []
                    for block in response.content:
                        if block.type == "tool_use":
                            sql = block.input.get("query", "") if block.name == "execute_sql" else ""
                            yield StreamEvent(type="tool_start", data=block.name, sql=sql)
                            result_str, result_dict = handle_tool_call(
                                self.conn, block.name, block.input
                            )
                            if result_dict is not None:
                                self.last_query_result = result_dict
                            tool_results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": result_str,
                            })
                            yield StreamEvent(type="tool_result", data=result_str, error=(result_dict is None))
                    self.messages.append({"role": "user", "content": tool_results})
                    continue

                # Accumulate session totals
                self.total_input_tokens += call_input_tokens
                self.total_output_tokens += call_output_tokens
                self.total_cache_creation_tokens += call_cache_creation
                self.total_cache_read_tokens += call_cache_read

                text_parts = [
                    block.text for block in response.content if block.type == "text"
                ]
                full_text = "\n".join(text_parts)

                # The exchange is complete and recorded: closing the generator
                # while it is paused at the 'done' yield must not roll it back.
                completed = True
                yield StreamEvent(type="done", data=full_text)

                return ChatResponse(
                    text=full_text,
                    input_tokens=call_input_tokens,
                    output_tokens=call_output_tokens,
                    cache_creation_tokens=call_cache_creation,
                    cache_read_tokens=call_cache_read,
                )
        except BaseException:
            # Covers GeneratorExit (caller interrupted and closed the generator)
            # and API errors alike: roll back to the last complete state so the
            # history never ends with a tool_use missing its tool_result (which
            # would 400 every subsequent request) or a dangling user message.
            if not completed:
                del self.messages[checkpoint:]
                self.last_query_result = prev_query_result
                self._add_to_totals(call_input_tokens, call_output_tokens, call_cache_creation, call_cache_read)
            raise

    def _add_to_totals(self, input_tokens: int, output_tokens: int, cache_creation: int, cache_read: int) -> None:
        """Count tokens from API calls that finished, even if the exchange is discarded (they were billed)."""
        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cache_creation_tokens += cache_creation
        self.total_cache_read_tokens += cache_read

    def get_session_usage(self) -> dict:
        """Return session totals and estimated cost."""
        return {
            "input_tokens": self.total_input_tokens,
            "output_tokens": self.total_output_tokens,
            "cache_creation_tokens": self.total_cache_creation_tokens,
            "cache_read_tokens": self.total_cache_read_tokens,
            "estimated_cost": calc_cost(
                self.model_key,
                self.total_input_tokens,
                self.total_output_tokens,
                self.total_cache_creation_tokens,
                self.total_cache_read_tokens,
            ),
        }
