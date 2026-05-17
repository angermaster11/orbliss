"""
Orbliss interactive shell — session-aware.
Shows current session in prompt, full memory via LangGraph checkpointer.
"""

from prompt_toolkit import prompt
from rich.console import Console
from rich.table import Table

from .agent.agent import stream_agent_response, warmup
from orbliss.banner import show_banner
from orbliss.storage import (
    get_active_session,
    list_sessions,
    create_session,
    set_active_session,
    delete_session,
)

console = Console()


def _show_sessions():
    """Pretty-print all sessions."""
    sessions = list_sessions()
    if not sessions:
        console.print("[yellow]No sessions found.[/yellow]")
        return

    table = Table(title="Sessions", show_lines=False)
    table.add_column("", width=2)
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="white")
    table.add_column("Created", style="dim")

    for sid, info in sessions:
        marker = "→" if info.get("is_active") else ""
        created = info.get("created_at", "")[:16].replace("T", " ")
        table.add_row(marker, sid, info.get("name", ""), created)

    console.print()
    console.print(table)
    console.print()


def handle_command(cmd: str, session_id: str) -> str:
    """Handle a command. Returns updated session_id."""
    cmd = cmd.strip()

    if not cmd:
        return session_id

    # ── Built-in commands ──
    if cmd == "help":
        console.print("""
[yellow]Commands:[/yellow]
  [cyan]help[/cyan]           → show this help
  [cyan]sessions[/cyan]       → list all sessions
  [cyan]new[/cyan]            → create a new session & switch to it
  [cyan]switch <id>[/cyan]    → switch to a session
  [cyan]status[/cyan]         → check AWS connection
  [cyan]exit[/cyan]           → quit orbliss
  [dim]anything else   → ask the AI[/dim]
""")
        return session_id

    elif cmd == "sessions":
        _show_sessions()
        return session_id

    elif cmd == "new":
        new_id = create_session()
        console.print(
            f"\n[bold green]✓ New session created:[/bold green] [cyan]{new_id}[/cyan]\n"
        )
        return new_id

    elif cmd.startswith("switch "):
        target = cmd.split(" ", 1)[1].strip()
        if set_active_session(target):
            console.print(
                f"\n[green]Switched to session:[/green] [cyan]{target}[/cyan]\n"
            )
            return target
        else:
            console.print(f"\n[red]Session '{target}' not found.[/red]\n")
            return session_id

    elif cmd == "status":
        from orbliss.aws import check_aws_status
        check_aws_status()
        return session_id

    elif cmd == "exit":
        raise KeyboardInterrupt

    else:
        # ── AI response — LangGraph handles memory per session ──
        console.print()
        stream_agent_response(cmd, session_id)
        return session_id


def start_shell(session_id: str = None):
    """Start the interactive shell for a given session."""
    show_banner()

    # Pre-warm LLM + graph in background
    import threading
    threading.Thread(target=warmup, daemon=True).start()

    # Resolve session
    if not session_id:
        session_id = get_active_session()

    if not session_id:
        # No sessions exist — create default
        session_id = create_session("default", "Default Session")
        console.print(
            "[green]✓ Created default session.[/green]\n"
        )
    else:
        console.print(
            f"[green]↻ Session:[/green] [bold cyan]{session_id}[/bold cyan]\n"
        )

    while True:
        try:
            cmd = prompt(f"orbliss [{session_id}] > ")
            session_id = handle_command(cmd, session_id)

        except KeyboardInterrupt:
            console.print("\n[yellow]Goodbye.[/yellow]")
            break