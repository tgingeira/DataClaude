"""Intro screen with Unicode block art and DB stats."""

import sqlite3

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from .db import get_db_stats

# "DATA" + "CLAUDE" stacked in block characters with ECG heartbeat line
BANNER_ART = r"""
[bold bright_cyan]        ██████╗  █████╗ ████████╗ █████╗[/]
[bold cyan]        ██╔══██╗██╔══██╗╚══██╔══╝██╔══██╗[/]
[bold bright_blue]        ██║  ██║███████║   ██║   ███████║[/]
[bold blue]        ██║  ██║██╔══██║   ██║   ██╔══██║[/]
[bold bright_magenta]        ██████╔╝██║  ██║   ██║   ██║  ██║[/]
[bold magenta]        ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝[/]
[bold bright_cyan] ██████╗██╗      █████╗ ██╗   ██╗██████╗ ███████╗[/]
[bold cyan]██╔════╝██║     ██╔══██╗██║   ██║██╔══██╗██╔════╝[/]
[bold bright_blue]██║     ██║     ███████║██║   ██║██║  ██║█████╗[/]
[bold blue]██║     ██║     ██╔══██║██║   ██║██║  ██║██╔══╝[/]
[bold bright_magenta]╚██████╗███████╗██║  ██║╚██████╔╝██████╔╝███████╗[/]
[bold magenta] ╚═════╝╚══════╝╚═╝  ╚═╝ ╚═════╝ ╚═════╝ ╚══════╝[/]

[dim]──╱╲──────────────────── Medical Claims Analytics ──[/]
"""


def show_intro(
    console: Console,
    conn: sqlite3.Connection,
    model_name: str,
    version: str,
) -> None:
    """Display the intro banner with DB stats."""
    stats = get_db_stats(conn)

    info_line = (
        f"[bold]{stats['row_count']:,}[/bold] claims  "
        f"[dim]|[/dim]  [bold]{stats['patients']:,}[/bold] patients  "
        f"[dim]|[/dim]  [bold]{stats['providers']:,}[/bold] providers  "
        f"[dim]|[/dim]  [bold]{stats['countries']:,}[/bold] countries  "
        f"[dim]|[/dim]  {stats['date_min']} → {stats['date_max']}\n"
        f"Model: [bold cyan]{model_name}[/bold cyan]  "
        f"[dim]|[/dim]  v{version}"
    )

    content = Text.from_markup(BANNER_ART + "\n" + info_line)

    console.print(Panel(
        content,
        border_style="bright_blue",
        padding=(0, 2),
    ))
