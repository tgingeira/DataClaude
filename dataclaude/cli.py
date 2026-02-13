"""CLI entry point with Click commands."""

import os
import sys

import click
from rich.console import Console
from rich.markdown import Markdown

from .db import DB_PATH, get_connection
from .seed import generate_claims

console = Console()


@click.group()
def cli():
    """DataClaude — Ask questions about medical claims data using Claude."""
    pass


@cli.command()
def seed():
    """Generate the SQLite database with ~10,000 synthetic medical claims."""
    console.print("[bold]Seeding database...[/bold]")
    generate_claims()
    console.print(f"[green]Done![/green] Created {DB_PATH} with 10,000 claims.")


@cli.command()
def chat():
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

    from .agent import ChatAgent

    conn = get_connection(readonly=True)
    agent = ChatAgent(conn)

    console.print(
        "[bold]DataClaude[/bold] — Ask questions about medical claims data."
    )
    console.print("Type [bold]quit[/bold] or [bold]exit[/bold] to leave.\n")

    while True:
        try:
            question = console.input("[bold blue]You:[/bold blue] ")
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye!")
            break

        if question.strip().lower() in ("quit", "exit", "q"):
            console.print("Goodbye!")
            break

        if not question.strip():
            continue

        try:
            with console.status("[bold]Thinking...[/bold]"):
                answer = agent.ask(question)
            console.print()
            console.print(Markdown(answer))
            console.print()
        except Exception as e:
            console.print(f"[red]Error:[/red] {e}")

    conn.close()
