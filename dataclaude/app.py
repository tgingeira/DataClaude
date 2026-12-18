"""DataClaude — Streamlit Web GUI."""

import csv
import io
import os
import sqlite3

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="DataClaude",
    page_icon="\U0001f3e5",
    layout="wide",
    initial_sidebar_state="expanded",
)

from dataclaude import DB_PATH
from dataclaude.agent import MODELS, DEFAULT_MODEL, ChatAgent, parse_followups
from dataclaude.bookmarks import BOOKMARKS, get_bookmark
from dataclaude.db import get_db_stats, get_schema_description
from dataclaude.history import list_sessions, load_session, save_session


# ── Cached DB connection ─────────────────────────────────────────────────────

@st.cache_resource
def get_db() -> sqlite3.Connection:
    """Return a thread-safe read-only SQLite connection."""
    uri = f"file:{DB_PATH}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@st.cache_data
def get_cached_db_stats() -> dict:
    """DB stats for the sidebar, computed once instead of on every rerun."""
    return get_db_stats(get_db())


@st.cache_data
def get_cached_schema() -> str:
    """Schema description for the sidebar, computed once instead of on every rerun."""
    return get_schema_description(get_db())


# ── Session state init ────────────────────────────────────────────────────────

def init_state():
    defaults = {
        "model_key": DEFAULT_MODEL,
        "agent": None,
        "display_messages": [],  # [{role, content, query_result, followups, ...}]
        "pending_question": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_state()


# ── Environment checks ───────────────────────────────────────────────────────

if not os.environ.get("ANTHROPIC_API_KEY"):
    st.error("**ANTHROPIC_API_KEY** not set. Add it to your `.env` file.")
    st.stop()

if not DB_PATH.exists():
    st.warning("Database not found. Run `uv run dataclaude seed` first.")
    st.stop()


# ── Agent lifecycle ───────────────────────────────────────────────────────────

def get_or_create_agent() -> ChatAgent:
    conn = get_db()
    model_key = st.session_state.model_key

    agent = st.session_state.agent
    if agent is None or agent.model_key != model_key:
        new_agent = ChatAgent(conn, model=model_key)
        # Preserve conversation when switching models
        if agent is not None and agent.messages:
            new_agent.messages = agent.messages
            new_agent.total_input_tokens = agent.total_input_tokens
            new_agent.total_output_tokens = agent.total_output_tokens
            new_agent.total_cache_creation_tokens = agent.total_cache_creation_tokens
            new_agent.total_cache_read_tokens = agent.total_cache_read_tokens
        st.session_state.agent = new_agent

    return st.session_state.agent


# ── Stream adapter ────────────────────────────────────────────────────────────

class StreamAdapter:
    """Wraps ChatAgent.ask_stream() for st.write_stream()."""

    def __init__(self, agent: ChatAgent, question: str):
        self.agent = agent
        self.question = question
        self.response = None  # ChatResponse, set after generation completes

    def __iter__(self):
        gen = self.agent.ask_stream(self.question)
        try:
            while True:
                try:
                    event = next(gen)
                except StopIteration as e:
                    self.response = e.value
                    break

                if event.type == "text_delta":
                    yield event.data
                elif event.type == "tool_start":
                    yield "\n\n*Querying database...*\n\n"
        except Exception as e:
            yield f"\n\n**Error:** {e}\n\n"


# ── Helper: rebuild display messages from loaded session ──────────────────────

def _rebuild_display_from_agent(agent: ChatAgent):
    """Convert agent.messages (Anthropic format) into display_messages."""
    display = []
    for msg in agent.messages:
        if msg["role"] == "user":
            content = msg["content"]
            if isinstance(content, str):
                display.append({"role": "user", "content": content})
        elif msg["role"] == "assistant":
            content = msg["content"]
            text_parts = []
            if isinstance(content, str):
                text_parts.append(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text_parts.append(block["text"])
                    elif hasattr(block, "type") and block.type == "text":
                        text_parts.append(block.text)
            if text_parts:
                full = "\n".join(text_parts)
                clean, followups = parse_followups(full)
                display.append({
                    "role": "assistant",
                    "content": clean,
                    "followups": followups,
                })
    st.session_state.display_messages = display


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("DataClaude")
    st.caption("Medical Claims Analytics")

    # Model selector
    model_options = ["sonnet", "haiku", "opus"]
    current_idx = model_options.index(st.session_state.model_key)
    selected = st.selectbox(
        "Model",
        options=model_options,
        index=current_idx,
        format_func=lambda k: f"{MODELS[k]['name']} — {MODELS[k]['description']}",
    )
    if selected != st.session_state.model_key:
        st.session_state.model_key = selected
        st.session_state.agent = None
        st.rerun()

    m = MODELS[selected]
    st.caption(f"${m['price_input']}/1M in \u00b7 ${m['price_output']}/1M out")

    st.divider()

    # DB stats
    stats = get_cached_db_stats()
    st.metric("Claims", f"{stats['row_count']:,}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Patients", f"{stats['patients']:,}")
    c2.metric("Providers", f"{stats['providers']:,}")
    c3.metric("Countries", f"{stats['countries']:,}")
    st.caption(f"{stats['date_min']} \u2192 {stats['date_max']}")

    # Schema viewer
    with st.expander("Database Schema"):
        st.markdown(get_cached_schema())

    st.divider()

    # Canned queries
    with st.expander("Canned Queries"):
        for bm in BOOKMARKS:
            if st.button(
                bm.name,
                help=bm.description,
                key=f"bm_{bm.name}",
                use_container_width=True,
            ):
                st.session_state.pending_question = bm.question
                st.rerun()

    st.divider()

    # New Chat
    if st.button("New Chat", use_container_width=True, type="primary"):
        st.session_state.agent = None
        st.session_state.display_messages = []
        st.rerun()

    # Session save/load
    with st.expander("Sessions"):
        save_name = st.text_input("Session name", key="save_name")
        if st.button("Save Session", use_container_width=True):
            agent = st.session_state.agent
            if agent and agent.messages:
                path = save_session(
                    agent.messages,
                    agent.model_key,
                    agent.total_input_tokens,
                    agent.total_output_tokens,
                    total_cache_creation_tokens=agent.total_cache_creation_tokens,
                    total_cache_read_tokens=agent.total_cache_read_tokens,
                    name=save_name or None,
                )
                st.success(f"Saved: {path}")
            else:
                st.warning("No messages to save.")

        sessions = list_sessions()
        if sessions:
            session_names = [s["filename"] for s in sessions]
            chosen = st.selectbox("Load session", ["(none)"] + session_names)
            if chosen != "(none)" and st.button("Load", use_container_width=True):
                idx = session_names.index(chosen)
                data = load_session(sessions[idx]["path"])
                st.session_state.model_key = data.get("model", DEFAULT_MODEL)
                st.session_state.agent = None
                agent = get_or_create_agent()
                agent.load_session_data(data)
                _rebuild_display_from_agent(agent)
                st.rerun()

    # Cost tracker
    agent = st.session_state.agent
    if agent:
        usage = agent.get_session_usage()
        if usage["input_tokens"] > 0:
            st.caption(
                f"Session: {usage['input_tokens']:,} in / "
                f"{usage['output_tokens']:,} out \u00b7 "
                f"${usage['estimated_cost']:.4f}"
            )


# ── Main chat area ────────────────────────────────────────────────────────────

# Render existing messages
for i, msg in enumerate(st.session_state.display_messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        if msg["role"] == "assistant":
            qr = msg.get("query_result")
            if qr and qr.get("rows"):
                import pandas as pd

                df = pd.DataFrame(qr["rows"], columns=qr["columns"])
                st.dataframe(df, use_container_width=True)

                # CSV download
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(qr["columns"])
                writer.writerows(qr["rows"])
                st.download_button(
                    "Download CSV",
                    data=buf.getvalue(),
                    file_name="query_result.csv",
                    mime="text/csv",
                    key=f"csv_{i}",
                )

                # Chart toggle
                if st.button("Show Chart", key=f"chart_{i}"):
                    from dataclaude.web_charts import render_plotly_chart

                    fig = render_plotly_chart(qr)
                    if fig:
                        st.plotly_chart(fig, use_container_width=True)
                    else:
                        st.info("Cannot generate a chart for this data.")

            # Token usage
            if msg.get("input_tokens"):
                st.caption(
                    f"tokens: {msg['input_tokens']:,} in / "
                    f"{msg['output_tokens']:,} out"
                )

# Follow-up buttons (last assistant message only)
if st.session_state.display_messages:
    last = st.session_state.display_messages[-1]
    if last["role"] == "assistant" and last.get("followups"):
        cols = st.columns(len(last["followups"]))
        for j, followup in enumerate(last["followups"]):
            if cols[j].button(followup, key=f"followup_{j}", use_container_width=True):
                st.session_state.pending_question = followup
                st.rerun()


# ── Chat input + streaming ────────────────────────────────────────────────────

# Consume pending question (from bookmark or follow-up click)
question = st.session_state.pop("pending_question", None)

# Normal chat input
user_input = st.chat_input("Ask a question about the claims data...")
if user_input:
    question = user_input

if question:
    agent = get_or_create_agent()

    # Display user message
    st.session_state.display_messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    # Stream assistant response
    with st.chat_message("assistant"):
        adapter = StreamAdapter(agent, question)
        full_text = st.write_stream(adapter)

    # Parse follow-ups
    clean_text, followups = parse_followups(full_text or "")

    # Store assistant message
    assistant_msg = {
        "role": "assistant",
        "content": clean_text,
        "query_result": agent.last_query_result,
        "followups": followups,
        "input_tokens": adapter.response.input_tokens if adapter.response else 0,
        "output_tokens": adapter.response.output_tokens if adapter.response else 0,
    }
    st.session_state.display_messages.append(assistant_msg)

    # Rerun to render tables, follow-ups, and charts properly
    st.rerun()
