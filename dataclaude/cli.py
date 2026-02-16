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

from .db import DB_PATH, get_connection, get_schema_description
from .seed import generate_claims

console = Console()

MODEL_ORDER = ["sonnet", "haiku", "opus"]

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HISTORY_FILE = DATA_DIR / ".dataclaude_history"

# All slash commands for tab completion
SLASH_COMMANDS = [
    "/schema", "/save", "/load", "/chart", "/compare",
    "/q", "/help", "export", "quit", "exit",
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
    for col in columns:
        table.add_column(col, justify="right" if _looks_numeric(rows, columns.index(col)) else "left")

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


def stream_response(agent, question: str) -> "ChatResponse":
    """Stream a response with Rich Live display. Returns the ChatResponse."""
    from .agent import ChatResponse

    accumulated_text = ""
    result = None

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
                    live.update(
                        Text.from_markup(
                            accumulated_text + "\n\n[bold yellow]Querying database...[/bold yellow]"
                        ) if accumulated_text else Text.from_markup(
                            "[bold yellow]Querying database...[/bold yellow]"
                        )
                    )
                elif event.type == "tool_result":
                    accumulated_text = ""
                elif event.type == "done":
                    live.update(Markdown(event.data))
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        return ChatResponse(text=accumulated_text, input_tokens=0, output_tokens=0)

    if result is None:
        return ChatResponse(text=accumulated_text, input_tokens=0, output_tokens=0)
    return result


def handle_schema_command(conn) -> None:
    """Display the database schema inline."""
    schema = get_schema_description(conn)
    console.print()
    console.print(Markdown(schema))
    console.print()


def handle_bookmarks_command(agent, question_arg: str | None) -> "ChatResponse | None":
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
    return stream_response(agent, bookmark.question)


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
    from .agent import MODELS, ChatAgent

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
    price_a_in = MODELS[model_a]["price_input"]
    price_a_out = MODELS[model_a]["price_output"]
    cost_a = result_a.input_tokens * price_a_in / 1_000_000 + result_a.output_tokens * price_a_out / 1_000_000

    price_b_in = MODELS[model_b]["price_input"]
    price_b_out = MODELS[model_b]["price_output"]
    cost_b = result_b.input_tokens * price_b_in / 1_000_000 + result_b.output_tokens * price_b_out / 1_000_000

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


@cli.command()
def seed():
    """Generate the SQLite database with synthetic medical claims data."""
    console.print("[bold]Seeding database (7 tables)...[/bold]")
    num_claims = generate_claims()
    console.print(f"[green]Done![/green] Created {DB_PATH} with {num_claims:,} claims.")


@cli.command()
@click.option(
    "--model", "-m",
    type=click.Choice(MODEL_ORDER, case_sensitive=False),
    default=None,
    help="Model to use (sonnet, haiku, opus). Shows picker if omitted.",
)
def chat(model):
    """Start an interactive chat session to query claims data."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print(
            "[red]Error:[/red] ANTHROPIC_API_KEY environment variable is not set."
        )
        sys.exit(1)

    if not DB_PATH.exists():
        console.print(
            "[red]Error:[/red] Database not found. Run [bold]dataclaude seed[/bold] first."
        )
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
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prompt_session = PromptSession(
        history=FileHistory(str(HISTORY_FILE)),
        completer=build_completer(),
    )

    last_followups: list[str] = []

    while True:
        try:
            question = prompt_session.prompt(HTML("<b><ansiblue>You: </ansiblue></b>"))
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye!")
            break

        stripped = question.strip().lower()

        if stripped in ("quit", "exit", "q"):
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
            result = handle_bookmarks_command(agent, arg)
            if result:
                clean_text, followups = parse_followups(result.text)
                console.print()
                console.print(Markdown(clean_text))
                if agent.last_query_result and agent.last_query_result.get("rows"):
                    console.print()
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
            result = stream_response(agent, question)
            clean_text, followups = parse_followups(result.text)

            # Show Rich table if there's query data
            if agent.last_query_result and agent.last_query_result.get("rows"):
                console.print()
                render_query_table(agent.last_query_result)

            _show_followups(followups)
            last_followups = followups
            _show_token_usage(agent, result)
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")
            last_followups = []

    # Exit: prompt to save
    if agent.messages:
        save_choice = console.input("\nSave this session? (y/N): ").strip().lower()
        if save_choice == "y":
            name = console.input("Session name (optional): ").strip() or None
            handle_save_command(agent, name)

    # Session summary
    usage = agent.get_session_usage()
    if usage["input_tokens"] > 0:
        console.print(
            f"\n[bold]Session total:[/bold] {usage['input_tokens']:,} in / "
            f"{usage['output_tokens']:,} out — "
            f"Estimated cost: {format_cost(usage['estimated_cost'])}"
        )

    console.print("Goodbye!")
    conn.close()


@cli.command()
@click.option("--port", "-p", default=8501, help="Port to run Streamlit on.")
def web(port):
    """Launch the Streamlit web interface."""
    import subprocess

    if not DB_PATH.exists():
        console.print(
            "[red]Error:[/red] Database not found. Run [bold]dataclaude seed[/bold] first."
        )
        sys.exit(1)

    app_path = Path(__file__).resolve().parent / "app.py"
    console.print(f"[bold]Launching DataClaude Web UI on port {port}...[/bold]")
    subprocess.run([
        sys.executable, "-m", "streamlit", "run",
        str(app_path),
        "--server.port", str(port),
        "--server.headless", "true",
    ])


def _show_followups(followups: list[str]) -> None:
    """Display follow-up suggestions."""
    if followups:
        console.print()
        for i, f in enumerate(followups, 1):
            console.print(f"[dim]  [{i}] {f}[/dim]")


def _show_token_usage(agent, result) -> None:
    """Display per-response token usage."""
    price_in = agent.model_config["price_input"]
    price_out = agent.model_config["price_output"]
    call_cost = (
        result.input_tokens * price_in / 1_000_000
        + result.output_tokens * price_out / 1_000_000
    )
    console.print(
        f"\n[dim]tokens: {result.input_tokens:,} in / "
        f"{result.output_tokens:,} out "
        f"({format_cost(call_cost)})[/dim]"
    )
    console.print()
