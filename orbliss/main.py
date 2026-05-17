"""
Orbliss CLI entry point.

Commands:
  orbliss              → start shell (most recent session)
  orbliss init         → initialize project
  orbliss run new      → create new session & start shell
  orbliss run <id>     → start shell with specific session
  orbliss sessions     → list all sessions
  orbliss aws setup    → configure AWS
  orbliss aws logout   → disconnect AWS
"""

import sys
from typing import Optional

import typer
from rich.console import Console

console = Console()

app = typer.Typer(
    add_completion=False,
    invoke_without_command=True,
)

aws_app = typer.Typer(help="AWS commands")
app.add_typer(aws_app, name="aws")

tools_app = typer.Typer(help="Tool pool commands")
app.add_typer(tools_app, name="tools")


@app.callback()
def default(ctx: typer.Context):
    """Orbliss — AI Infra Assistant."""
    # If no subcommand, start shell with active session
    if ctx.invoked_subcommand is None:
        from orbliss.shell import start_shell
        start_shell()


@app.command()
def init():
    """Initialize Orbliss in the current directory."""
    from orbliss.storage import initialize_orbliss
    initialize_orbliss()


@app.command()
def run(session_id: Optional[str] = typer.Argument(None, help="Session ID or 'new'")):
    """Start shell with a specific or new session."""
    from orbliss.shell import start_shell
    from orbliss.storage import create_session, set_active_session, get_active_session

    if session_id == "new":
        sid = create_session()
        console.print(
            f"[bold green]✓ New session:[/bold green] [cyan]{sid}[/cyan]\n"
        )
        start_shell(sid)

    elif session_id:
        if set_active_session(session_id):
            start_shell(session_id)
        else:
            console.print(f"[bold red]Session '{session_id}' not found.[/bold red]")
            raise typer.Exit(1)

    else:
        # No arg — start with active session
        start_shell()


@app.command()
def sessions():
    """List all sessions."""
    from orbliss.storage import list_sessions
    from rich.table import Table

    all_sessions = list_sessions()

    if not all_sessions:
        console.print("[yellow]No sessions. Run 'orbliss init' first.[/yellow]")
        return

    table = Table(title="Orbliss Sessions")
    table.add_column("", width=2)
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="white")
    table.add_column("Created", style="dim")

    for sid, info in all_sessions:
        marker = "→" if info.get("is_active") else ""
        created = info.get("created_at", "")[:16].replace("T", " ")
        table.add_row(marker, sid, info.get("name", ""), created)

    console.print(table)


@aws_app.command("setup")
def aws_setup():
    """Configure AWS credentials."""
    from orbliss.aws import setup_aws
    setup_aws()


@aws_app.command("logout")
def aws_logout():
    """Disconnect AWS."""
    from orbliss.aws import logout_aws
    logout_aws()


@tools_app.command("list")
def tools_list():
    """List all available tools in the tool pool."""
    from orbliss.tools import list_tools
    from rich.table import Table
    
    tools = list_tools()
    if not tools:
        console.print("[yellow]No tools found in the pool.[/yellow]")
        return
        
    table = Table(title="Orbliss Tool Pool")
    table.add_column("Name", style="cyan")
    table.add_column("Description", style="white")
    table.add_column("Uses", style="green", justify="right")
    table.add_column("Tags", style="dim")
    
    for t in tools:
        tags = ", ".join(t.get("tags", []))
        table.add_row(
            t["name"], 
            t.get("description", ""), 
            str(t.get("success_count", 0)),
            tags
        )
        
    console.print(table)


@tools_app.command("delete")
def tools_delete(name: str):
    """Delete a tool from the pool."""
    from orbliss.tools import delete_tool
    if delete_tool(name):
        console.print(f"[bold green]✓ Deleted tool:[/bold green] [cyan]{name}[/cyan]")
    else:
        console.print(f"[bold red]Tool '{name}' not found.[/bold red]")


def main():
    app()


if __name__ == "__main__":
    main()