from rich.console import Console
from rich.panel import Panel
from rich.align import Align

console = Console()

def show_banner():
    logo = r"""
   ____  ____  ____  __     ____  _____ _____
  / __ \/ __ \/ __ )/ /    /  _/ / ___// ___/
 / / / / /_/ / __  / /     / /   \__ \ \__ \ 
/ /_/ / _, _/ /_/ / /_____/ /   ___/ /___/ / 
\____/_/ |_/_____/_____/___/  /____//____/  
"""

    subtitle = """
[bold yellow]AI Infra Assistant[/bold yellow]

[white]• AWS Automation[/white]
[white]• Server Provisioning[/white]
[white]• Repo Deployment[/white]
[white]• Nginx / SSL Setup[/white]
"""

    welcome = """
[bold yellow]Hey! I'm Orbliss.[/bold yellow]

I can manage cloud infrastructure, deploy applications,
configure servers and automate DevOps workflows.

[cyan]Type 'help' to begin or just tell me what you want.[/cyan]
"""

    panel_content = (
        f"[bold yellow]{logo}[/bold yellow]\n"
        f"{subtitle}\n"
        f"{welcome}"
    )

    console.print("\n")

    console.print(
        Panel(
            Align.center(panel_content),
            border_style="yellow",
            padding=(1, 4),
            title="[bold yellow] ORBLISS [/bold yellow]",
            subtitle="[cyan]AI Powered Infra Automation[/cyan]"
        )
    )

    console.print()