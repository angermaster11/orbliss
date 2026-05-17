from pathlib import Path
import json

from rich.console import Console

console = Console()

BASE_PATH = Path(".orbliss")
HISTORY_FILE = BASE_PATH / "history.json"

def initialize_orbliss():
    folders = [
        "logs",
        "sessions",
        "memory",
        "workflows"
    ]

    BASE_PATH.mkdir(exist_ok=True)

    for folder in folders:
        (BASE_PATH / folder).mkdir(exist_ok=True)

    config = {
        "project_name": Path.cwd().name,
        "aws_connected": False,
        "default_region": "ap-south-1"
    }

    if not (BASE_PATH / "config.json").exists():
        with open(BASE_PATH / "config.json", "w") as f:
            json.dump(config, f, indent=4)

    if not HISTORY_FILE.exists():
        with open(HISTORY_FILE, "w") as f:
            json.dump([], f, indent=4)

    console.print(
        "\n[bold green]✓ Orbliss initialized successfully[/bold green]"
    )

def save_message(role, message):
    history = load_history()

    history.append({
        "role": role,
        "message": message
    })

    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=4)

def load_history():
    if not HISTORY_FILE.exists():
        return []

    with open(HISTORY_FILE, "r") as f:
        return json.load(f)