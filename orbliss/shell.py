from prompt_toolkit import prompt
from rich.console import Console

from orbliss.banner import show_banner
from orbliss.storage import (
    save_message,
    load_history
)

console = Console()

def handle_command(cmd):
    cmd = cmd.strip()

    save_message("user", cmd)

    if cmd == "help":
        response = """
Commands:
- help
- status
- history
- exit
"""
        console.print(f"\n[yellow]{response}[/yellow]")

    elif cmd == "status":
        from orbliss.aws import check_aws_status
        check_aws_status()
        return

    elif cmd == "history":
        history = load_history()

        console.print("\n[bold cyan]Session History[/bold cyan]\n")

        for item in history:
            role = item["role"]
            message = item["message"]

            console.print(f"[yellow]{role}:[/yellow] {message}")

        return

    elif cmd == "exit":
        raise KeyboardInterrupt

    else:
        response = f"You said: {cmd}"
        console.print(f"\n[cyan]{response}[/cyan]")

    save_message("assistant", response)

def start_shell():
    show_banner()

    history = load_history()

    if history:
        console.print(
            f"[green]Recovered {len(history)} previous messages[/green]\n"
        )

    while True:
        try:
            cmd = prompt("orbliss > ")
            handle_command(cmd)

        except KeyboardInterrupt:
            console.print("\n[yellow]Goodbye.[/yellow]")
            break