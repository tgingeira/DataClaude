"""CLI entry point with Click commands."""

import csv
import os
import sys
from datetime import datetime
from pathlib import Path

import click
from dotenv import load_dotenv
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from . import DATA_DIR, DB_PATH, HISTORY_FILE
from .db import get_connection, get_schema_description

console = Console()

MODEL_ORDER = ["sonnet", "haiku", "opus"]

# All slash commands for tab completion
SQL_MODES = ("off", "on-error", "always")

SLASH_COMMANDS = [
    "/schema", "/save", "/load", "/chart", "/compare",
    "/q", "/sql", "/cost", "/help", "export", "quit", "exit",
]


def select_model_interactive() -> str:
    """Show an interactive model selection panel and return the chosen key."""
    from .agent import MODELS

    lines = Text()
    for i, key in enumerate(MODEL_ORDER, 1):
        m = MODELS[key]
        price = f"${m['price_input']}/{m['price_output']} per 1M tokens"
        label = f"  [{i}] {m['name']}"
        if key == "sonnet":
            label += " (Recommended)"
        lines.append(label + "\n", style="bold")
        lines.append(f"      {m['description']} — {price}\n")
        lines.append(f"      + {m['strengths']}\n", style="green")
        lines.append(f"      - {m['weaknesses']}\n", style="red")
        if i < len(MODEL_ORDER):
            lines.append("\n")

    console.print(Panel(lines, title="Select a model", border_style="cyan"))

    while True:
        choice = console.input("Select [1-3] (default: 1): ").strip()
        if choice == "" or choice == "1":
            return "sonnet"
        elif choice == "2":
            return "haiku"
        elif choice == "3":
            return "opus"
        else:
            console.print("[red]Invalid choice. Enter 1, 2, or 3.[/red]")


def render_query_table(result: dict) -> None:
    """Render a query result dict as a Rich table."""
    columns = result["columns"]
    rows = result["rows"]

    if not rows or result["row_count"] > 50:
        return

    table = Table(show_header=True, header_style="bold cyan", row_styles=["", "dim"])
    for idx, col in enumerate(columns):
        table.add_column(col, justify="right" if _looks_numeric(rows, idx) else "left")

    for row in rows:
        table.add_row(*[str(v) for v in row])

    console.print(table)


def _looks_numeric(rows: list, col_idx: int) -> bool:
    """Check if a column's values look numeric."""
    for row in rows[:10]:
        val = row[col_idx]
        if val is not None and not isinstance(val, (int, float)):
            return False
    return True


def export_csv(result: dict) -> str:
    """Export a query result dict to a CSV file. Returns the file path."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = DATA_DIR / f"export_{timestamp}.csv"

    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(result["columns"])
        writer.writerows(result["rows"])

    return str(path)


def format_cost(cost: float) -> str:
    """Format a cost value with appropriate precision."""
    if cost < 0.01:
        return f"${cost:.4f}"
    return f"${cost:.2f}"


def build_completer() -> WordCompleter:
    """Build a WordCompleter with all commands and bookmark names."""
    from .bookmarks import list_bookmark_names

    words = list(SLASH_COMMANDS)
    for name in list_bookmark_names():
        words.append(f"/q {name}")
    return WordCompleter(words, sentence=True)


def stream_response(agent, question: str, sql_mode: str = "off") -> "ChatResponse | None":
    """Stream a response with Rich Live display.

    Returns the ChatResponse, or None if the user interrupted before the
    answer finished (the exchange is then discarded from history).
    """
    accumulated_text = ""
    result = None
    done = False  # set once the agent has emitted the final 'done' event
    pending_sql = ""  # stash SQL from tool_start for on-error mode

    gen = agent.ask_stream(question)
    try:
        with Live(console=console, refresh_per_second=8, vertical_overflow="visible") as live:
            while True:
                try:
                    event = next(gen)
                except StopIteration as e:
                    result = e.value
                    break

                if event.type == "text_delta":
                    accumulated_text += event.data
                    live.update(Markdown(accumulated_text))
                elif event.type == "tool_start":
                    pending_sql = event.sql
                    if sql_mode == "always" and event.sql:
                        console.print(Markdown(f"```sql\n{event.sql}\n```"))
                    live.update(
                        Text.from_markup(
                            accumulated_text + "\n\n[bold yellow]Querying database...[/bold yellow]"
                        ) if accumulated_text else Text.from_markup(
                            "[bold yellow]Querying database...[/bold yellow]"
                        )
                    )
                elif event.type == "tool_result":
                    if sql_mode == "on-error" and event.error and pending_sql:
                        console.print(Markdown(f"**Failed SQL:**\n```sql\n{pending_sql}\n```"))
                    pending_sql = ""
                    accumulated_text = ""
                elif event.type == "done":
                    done = True
                    live.update(Markdown(event.data))
    except KeyboardInterrupt:
        if done:
            # The answer already finished and is kept in history; just collect
            # the generator's return value instead of discarding the exchange.
            try:
                next(gen)
            except StopIteration as e:
                return e.value
        # Close the generator so the agent rolls its message history back to
        # the last complete state (a dangling tool_use would 400 later calls).
        gen.close()
        console.print(
            "\n[yellow]Interrupted — this exchange was discarded from the "
            "conversation history.[/yellow]"
        )
        return None

    return result


def handle_schema_command(conn) -> None:
    """Display the database schema inline."""
    schema = get_schema_description(conn)
    console.print()
    console.print(Markdown(schema))
    console.print()


def handle_bookmarks_command(agent, question_arg: str | None, sql_mode: str = "off") -> "ChatResponse | None":
    """Handle /q command. Returns ChatResponse if a query was run, else None."""
    from .bookmarks import BOOKMARKS, get_bookmark

    if not question_arg:
        table = Table(title="Canned Queries", show_header=True, header_style="bold cyan")
        table.add_column("Name", style="bold")
        table.add_column("Description")
        for b in BOOKMARKS:
            table.add_row(b.name, b.description)
        console.print(table)
        console.print("\n[dim]Usage: /q <name>[/dim]\n")
        return None

    bookmark = get_bookmark(question_arg.strip())
    if bookmark is None:
        console.print(f"[red]Unknown bookmark:[/red] {question_arg.strip()}")
        console.print("[dim]Type /q to see available bookmarks.[/dim]")
        return None

    console.print(f"[bold blue]Running:[/bold blue] {bookmark.question}\n")
    return stream_response(agent, bookmark.question, sql_mode=sql_mode)


def handle_save_command(agent, name_arg: str | None) -> None:
    """Handle /save command."""
    from .history import save_session

    if not agent.messages:
        console.print("[yellow]Nothing to save — no messages yet.[/yellow]")
        return

    name = name_arg.strip() if name_arg else None
    path = save_session(
        agent.messages,
        agent.model_key,
        agent.total_input_tokens,
        agent.total_output_tokens,
        total_cache_creation_tokens=agent.total_cache_creation_tokens,
        total_cache_read_tokens=agent.total_cache_read_tokens,
        name=name,
    )
    console.print(f"[green]Session saved to {path}[/green]")


def handle_load_command(agent) -> None:
    """Handle /load command. Loads a session into the agent."""
    from .history import list_sessions, load_session

    sessions = list_sessions()
    if not sessions:
        console.print("[yellow]No saved sessions found.[/yellow]")
        return

    table = Table(title="Saved Sessions", show_header=True, header_style="bold cyan")
    table.add_column("#", style="bold", width=4)
    table.add_column("Filename")
    table.add_column("Model")
    table.add_column("Messages", justify="right")
    table.add_column("Tokens (in/out)", justify="right")

    for i, s in enumerate(sessions, 1):
        table.add_row(
            str(i),
            s["filename"],
            s["model"],
            str(s["message_count"]),
            f"{s['total_input_tokens']:,} / {s['total_output_tokens']:,}",
        )

    console.print(table)

    choice = console.input("\nLoad session # (or Enter to cancel): ").strip()
    if not choice:
        return

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(sessions):
            session_data = load_session(sessions[idx]["path"])
            agent.load_session_data(session_data)
            console.print(
                f"[green]Loaded session with {session_data['message_count']} messages.[/green]"
            )
        else:
            console.print("[red]Invalid selection.[/red]")
    except ValueError:
        console.print("[red]Invalid number.[/red]")


def handle_chart_command(agent) -> None:
    """Handle /chart command."""
    from .charts import render_chart

    if agent.last_query_result is None:
        console.print("[yellow]No query result to chart. Ask a question first.[/yellow]")
        return

    error = render_chart(agent.last_query_result)
    if error:
        console.print(f"[yellow]{error}[/yellow]")


def handle_compare_command(conn) -> None:
    """Handle /compare command — run a question through 2 models side by side."""
    from .agent import MODELS, ChatAgent, calc_cost

    console.print(Panel("[bold]Comparison Mode[/bold]\nPick 2 models, ask a question, compare results.", border_style="magenta"))

    lines = Text()
    for i, key in enumerate(MODEL_ORDER, 1):
        m = MODELS[key]
        lines.append(f"  [{i}] {m['name']}\n", style="bold")
    console.print(lines)

    # Pick first model
    while True:
        c1 = console.input("First model [1-3]: ").strip()
        if c1 in ("1", "2", "3"):
            model_a = MODEL_ORDER[int(c1) - 1]
            break
        console.print("[red]Enter 1, 2, or 3.[/red]")

    # Pick second model
    while True:
        c2 = console.input("Second model [1-3]: ").strip()
        if c2 in ("1", "2", "3") and c2 != c1:
            model_b = MODEL_ORDER[int(c2) - 1]
            break
        if c2 == c1:
            console.print("[red]Pick a different model.[/red]")
        else:
            console.print("[red]Enter 1, 2, or 3.[/red]")

    question = console.input("\n[bold blue]Question:[/bold blue] ").strip()
    if not question:
        console.print("[yellow]No question entered.[/yellow]")
        return

    name_a = MODELS[model_a]["name"]
    name_b = MODELS[model_b]["name"]

    # Run model A
    console.print(f"\n[bold]Running {name_a}...[/bold]")
    agent_a = ChatAgent(conn, model=model_a)
    with console.status(f"[bold]{name_a} thinking...[/bold]"):
        result_a = agent_a.ask(question)

    # Run model B
    console.print(f"[bold]Running {name_b}...[/bold]")
    agent_b = ChatAgent(conn, model=model_b)
    with console.status(f"[bold]{name_b} thinking...[/bold]"):
        result_b = agent_b.ask(question)

    # Display results
    cost_a = calc_cost(
        model_a, result_a.input_tokens, result_a.output_tokens,
        result_a.cache_creation_tokens, result_a.cache_read_tokens,
    )
    cost_b = calc_cost(
        model_b, result_b.input_tokens, result_b.output_tokens,
        result_b.cache_creation_tokens, result_b.cache_read_tokens,
    )

    console.print()
    console.print(Panel(
        Markdown(result_a.text),
        title=f"[bold]{name_a}[/bold]",
        subtitle=f"{result_a.input_tokens:,} in / {result_a.output_tokens:,} out — {format_cost(cost_a)}",
        border_style="cyan",
    ))
    console.print()
    console.print(Panel(
        Markdown(result_b.text),
        title=f"[bold]{name_b}[/bold]",
        subtitle=f"{result_b.input_tokens:,} in / {result_b.output_tokens:,} out — {format_cost(cost_b)}",
        border_style="magenta",
    ))
    console.print()


def show_help() -> None:
    """Show available commands."""
    table = Table(title="Commands", show_header=True, header_style="bold cyan")
    table.add_column("Command", style="bold")
    table.add_column("Description")
    table.add_row("/schema", "Show database schema (no API call)")
    table.add_row("/q", "List canned queries")
    table.add_row("/q <name>", "Run a canned query")
    table.add_row("/chart", "Chart the last query result")
    table.add_row("/save [name]", "Save current session")
    table.add_row("/load", "Load a saved session")
    table.add_row("/compare", "Compare 2 models on the same question")
    table.add_row("/sql", "Toggle SQL display (off → on-error → always)")
    table.add_row("/cost", "Show session token usage and estimated cost")
    table.add_row("/help", "Show this help")
    table.add_row("export", "Export last query result to CSV")
    table.add_row("quit / exit", "Exit the chat")
    table.add_row("1, 2, 3", "Select a follow-up suggestion")
    console.print(table)
    console.print()


@click.group()
def cli():
    """DataClaude — Ask questions about medical claims data using Claude."""
    load_dotenv()


def _ensure_db_or_seed() -> bool:
    """Check if the DB exists; offer to seed if not. Returns True if DB is ready."""
    if DB_PATH.exists():
        return True

    console.print("[yellow]Database not found.[/yellow]")
    choice = console.input("Generate sample data now? (Y/n): ").strip().lower()
    if choice in ("", "y", "yes"):
        from .seed import generate_claims

        console.print("[bold]Seeding database (7 tables)...[/bold]")
        num_claims = generate_claims()
        console.print(f"[green]Done![/green] Created {DB_PATH} with {num_claims:,} claims.\n")
        return True
    else:
        console.print("Run [bold]dataclaude seed[/bold] when you're ready.")
        return False


@cli.command()
def seed():
    """Generate the SQLite database with synthetic medical claims data."""
    from .seed import generate_claims

    console.print("[bold]Seeding database (7 tables)...[/bold]")
    num_claims = generate_claims()
    console.print(f"[green]Done![/green] Created {DB_PATH} with {num_claims:,} claims.")


@cli.command()
def init():
    """Validate environment setup: API key, database, optional web deps."""
    ok = True

    # 1. API key
    if os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[green]\u2714[/green] ANTHROPIC_API_KEY is set")
    else:
        console.print("[red]\u2718[/red] ANTHROPIC_API_KEY is not set")
        ok = False

    # 2. Database
    if DB_PATH.exists():
        console.print(f"[green]\u2714[/green] Database exists at {DB_PATH}")
    else:
        console.print(f"[red]\u2718[/red] Database not found at {DB_PATH}")
        if not _ensure_db_or_seed():
            ok = False

    # 3. Optional web deps
    try:
        import streamlit  # noqa: F401
        console.print("[green]\u2714[/green] Streamlit is installed (web GUI available)")
    except ImportError:
        console.print("[yellow]\u2022[/yellow] Streamlit not installed (install with: uv sync --extra web)")

    if ok:
        console.print("\n[green bold]All set![/green bold] Run [bold]dataclaude chat[/bold] to start.")
    else:
        console.print("\n[red]Some checks failed.[/red] Fix the issues above and run [bold]dataclaude init[/bold] again.")
        sys.exit(1)


@cli.command()
@click.option(
    "--model", "-m",
    type=click.Choice(MODEL_ORDER, case_sensitive=False),
    default=None,
    help="Model to use (sonnet, haiku, opus). Shows picker if omitted.",
)
@click.option(
    "--show-sql",
    type=click.Choice(SQL_MODES, case_sensitive=False),
    default="off",
    help="Show SQL queries: always, on-error, or off (default).",
)
@click.option("--no-history", is_flag=True, help="Don't persist REPL history to disk.")
@click.option("--no-save-prompt", is_flag=True, help="Skip the save-session prompt on exit.")
def chat(model, show_sql, no_history, no_save_prompt):
    """Start an interactive chat session to query claims data."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(
            "[red]Error:[/red] ANTHROPIC_API_KEY environment variable is not set."
        )
        sys.exit(1)

    if not _ensure_db_or_seed():
        sys.exit(1)

    from .agent import ChatAgent, MODELS, parse_followups
    from . import __version__
    from .banner import show_intro

    # Model selection
    if model is None:
        model = select_model_interactive()

    model_name = MODELS[model]["name"]

    conn = get_connection(readonly=True)
    agent = ChatAgent(conn, model=model)

    # Show intro banner
    show_intro(console, conn, model_name, __version__)

    console.print(
        "Type [bold]/help[/bold] for commands. "
        "Type [bold]quit[/bold] to leave.\n"
    )

    # Set up prompt_toolkit session with history and completion
    if no_history:
        from prompt_toolkit.history import InMemoryHistory
        history = InMemoryHistory()
    else:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        history = FileHistory(str(HISTORY_FILE))
    prompt_session = PromptSession(
        history=history,
        completer=build_completer(),
    )

    last_followups: list[str] = []
    sql_mode = show_sql  # mutable: toggled by /sql command

    while True:
        try:
            question = prompt_session.prompt(HTML("<b><ansiblue>You: </ansiblue></b>"))
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye!")
            break

        stripped = question.strip().lower()

        if stripped in ("quit", "exit", "q", "/quit", "/exit"):
            break

        if not question.strip():
            continue

        # --- Slash commands ---
        if stripped == "/help":
            show_help()
            continue

        if stripped == "/schema":
            handle_schema_command(conn)
            continue

        if stripped.startswith("/q"):
            arg = question.strip()[2:].strip() if len(question.strip()) > 2 else None
            result = handle_bookmarks_command(agent, arg, sql_mode=sql_mode)
            if result:
                clean_text, followups = parse_followups(result.text)
                console.print()
                console.print(Markdown(clean_text))
                if agent.last_query_result and agent.last_query_result.get("rows"):
                    count = agent.last_query_result["row_count"]
                    console.print(f"[dim]({count} row{'s' if count != 1 else ''})[/dim]")
                    render_query_table(agent.last_query_result)
                _show_followups(followups)
                last_followups = followups
                _show_token_usage(agent, result)
            continue

        if stripped == "/chart":
            handle_chart_command(agent)
            continue

        if stripped.startswith("/save"):
            arg = question.strip()[5:].strip() or None
            handle_save_command(agent, arg)
            continue

        if stripped == "/load":
            handle_load_command(agent)
            continue

        if stripped == "/compare":
            handle_compare_command(conn)
            continue

        if stripped == "/sql":
            idx = SQL_MODES.index(sql_mode)
            sql_mode = SQL_MODES[(idx + 1) % len(SQL_MODES)]
            console.print(f"[bold]SQL display:[/bold] {sql_mode}")
            continue

        if stripped == "/cost":
            usage = agent.get_session_usage()
            if usage["input_tokens"] == 0 and usage["output_tokens"] == 0:
                console.print("[dim]No API calls yet.[/dim]")
            else:
                console.print(_format_session_usage(usage))
            continue

        if stripped == "export":
            if agent.last_query_result is None:
                console.print("[yellow]No query result to export.[/yellow]")
            else:
                path = export_csv(agent.last_query_result)
                console.print(f"[green]Exported to {path}[/green]")
            continue

        # --- Follow-up selection ---
        if stripped in ("1", "2", "3") and last_followups:
            idx = int(stripped) - 1
            if idx < len(last_followups):
                question = last_followups[idx]
                console.print(f"[bold blue]You:[/bold blue] {question}\n")

        # --- Normal question (streamed) ---
        try:
            result = stream_response(agent, question, sql_mode=sql_mode)
            if result is None:
                # Interrupted and rolled back: the previous exchange (and its
                # follow-up suggestions) is still the latest in history.
                continue
            clean_text, followups = parse_followups(result.text)

            # Show Rich table if there's query data
            if agent.last_query_result and agent.last_query_result.get("rows"):
                count = agent.last_query_result["row_count"]
                console.print(f"[dim]({count} row{'s' if count != 1 else ''})[/dim]")
                render_query_table(agent.last_query_result)

            _show_followups(followups)
            last_followups = followups
            _show_token_usage(agent, result)
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")
            last_followups = []

    # Exit: prompt to save
    if agent.messages and not no_save_prompt:
        save_choice = console.input("\nSave this session? (y/N): ").strip().lower()
        if save_choice == "y":
            name = console.input("Session name (optional): ").strip() or None
            handle_save_command(agent, name)

    # Session summary
    usage = agent.get_session_usage()
    if usage["input_tokens"] > 0 or usage["output_tokens"] > 0:
        console.print("\n" + _format_session_usage(usage))

    console.print("Goodbye!")
    conn.close()


@cli.command()
@click.option("--port", "-p", default=8501, help="Port to run Streamlit on.")
def web(port):
    """Launch the Streamlit web interface."""
    import subprocess

    if not _ensure_db_or_seed():
        sys.exit(1)

    app_path = Path(__file__).resolve().parent / "app.py"
    console.print(f"[bold]Launching DataClaude Web UI on port {port}...[/bold]")
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        str(app_path),
        "--server.port", str(port),
        "--server.headless", "true",
    ])


def _format_session_usage(usage: dict) -> str:
    """Format session totals (with cache reads, when present) for display."""
    cached = ""
    if usage.get("cache_read_tokens"):
        cached = f" / {usage['cache_read_tokens']:,} cached"
    return (
        f"[bold]Session total:[/bold] {usage['input_tokens']:,} in / "
        f"{usage['output_tokens']:,} out{cached} — "
        f"Estimated cost: {format_cost(usage['estimated_cost'])}"
    )


def _show_followups(followups: list[str]) -> None:
    """Display follow-up suggestions."""
    if followups:
        console.print()
        for i, f in enumerate(followups, 1):
            console.print(f"[dim]  [{i}] {f}[/dim]")


def _show_token_usage(agent, result) -> None:
    """Display per-response token usage."""
    from .agent import calc_cost

    call_cost = calc_cost(
        agent.model_key,
        result.input_tokens,
        result.output_tokens,
        result.cache_creation_tokens,
        result.cache_read_tokens,
    )
    cached = ""
    if result.cache_read_tokens:
        cached = f" / {result.cache_read_tokens:,} cached"
    console.print(
        f"\n[dim]tokens: {result.input_tokens:,} in / "
        f"{result.output_tokens:,} out{cached} "
        f"({format_cost(call_cost)})[/dim]"
    )
    console.print()
