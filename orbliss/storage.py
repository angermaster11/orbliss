"""
Storage layer — config, sessions (hashmap + ordered array).
Session conversations are handled by LangGraph SqliteSaver.
"""

from pathlib import Path
import json
import uuid
from datetime import datetime

from rich.console import Console
from rich.prompt import Prompt
from getpass import getpass

from .sandbox import create_sandbox
from .tools import init_tool_pool

console = Console()

BASE_PATH = Path(".orbliss")
SESSIONS_FILE = BASE_PATH / "sessions.json"
MEMORY_DB = BASE_PATH / "memory.db"


# ─── Config ─────────────────────────────────────────────────────────

_config_cache = None


def load_config():
    global _config_cache
    if _config_cache is not None:
        return _config_cache
    try:
        with open(BASE_PATH / "config.json", "r") as f:
            _config_cache = json.load(f)
            return _config_cache
    except FileNotFoundError:
        console.print(
            "\n[bold red]Config not found. Run 'orbliss init' first.[/bold red]"
        )
        return None


# ─── Init ────────────────────────────────────────────────────────────

def initialize_orbliss():
    folders = ["logs", "sessions", "memory", "workflows"]

    BASE_PATH.mkdir(exist_ok=True)
    for folder in folders:
        (BASE_PATH / folder).mkdir(exist_ok=True)

    openai_api_url = Prompt.ask(
        "OpenAI API URL",
        default="https://api.openai.com/v1"
    )
    openai_api_key = getpass("OpenAI API Key: ").strip()
    tavily_api_key = getpass("Tavily API Key (optional): ").strip()

    config = {
        "project_name": Path.cwd().name,
        "aws_connected": False,
        "default_region": "ap-south-1",
        "openai_api_url": openai_api_url,
        "openai_api_key": openai_api_key,
        "tavily_api_key": tavily_api_key,
    }

    config_path = BASE_PATH / "config.json"
    if not config_path.exists():
        with open(config_path, "w") as f:
            json.dump(config, f, indent=4)

    # Create default session
    create_session("default", "Default Session")

    # Initialize Tool Pool & Sandbox
    init_tool_pool()
    create_sandbox()

    console.print(
        "\n[bold green]✓ Orbliss initialized successfully[/bold green]"
    )
    console.print(
        "[dim]  Session 'default' created and active.[/dim]\n"
    )


# ─── Session management (hashmap + ordered array) ───────────────────

def _load_sessions() -> dict:
    """Load sessions registry from disk."""
    if not SESSIONS_FILE.exists():
        return {"active": None, "order": [], "sessions": {}}
    with open(SESSIONS_FILE) as f:
        return json.load(f)


def _save_sessions(data: dict):
    """Persist sessions registry to disk."""
    SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SESSIONS_FILE, "w") as f:
        json.dump(data, f, indent=2)


def create_session(session_id: str = None, name: str = None) -> str:
    """
    Create a new session and make it active (top of order).
    Returns the session ID.
    """
    data = _load_sessions()
    sid = session_id or uuid.uuid4().hex[:8]

    data["sessions"][sid] = {
        "id": sid,
        "name": name or f"session-{sid}",
        "created_at": datetime.now().isoformat(),
    }

    # Move to top of order
    if sid in data["order"]:
        data["order"].remove(sid)
    data["order"].insert(0, sid)

    data["active"] = sid
    _save_sessions(data)
    return sid


def get_active_session() -> str | None:
    """Return the currently active session ID."""
    data = _load_sessions()
    active = data.get("active")

    # If no active session but sessions exist, use the top one
    if not active and data["order"]:
        active = data["order"][0]
        data["active"] = active
        _save_sessions(data)

    return active


def set_active_session(session_id: str) -> bool:
    """Switch to a session. Returns False if session doesn't exist."""
    data = _load_sessions()
    if session_id not in data["sessions"]:
        return False

    data["active"] = session_id
    # Move to top
    if session_id in data["order"]:
        data["order"].remove(session_id)
    data["order"].insert(0, session_id)

    _save_sessions(data)
    return True


def list_sessions() -> list[tuple[str, dict]]:
    """Return sessions in order (newest first)."""
    data = _load_sessions()
    active = data.get("active")
    result = []
    for sid in data["order"]:
        if sid in data["sessions"]:
            info = data["sessions"][sid].copy()
            info["is_active"] = (sid == active)
            result.append((sid, info))
    return result


def delete_session(session_id: str) -> bool:
    """Delete a session. Cannot delete if it's the only one."""
    data = _load_sessions()
    if session_id not in data["sessions"]:
        return False
    if len(data["sessions"]) <= 1:
        return False

    del data["sessions"][session_id]
    if session_id in data["order"]:
        data["order"].remove(session_id)

    # If deleted session was active, switch to top
    if data["active"] == session_id:
        data["active"] = data["order"][0] if data["order"] else None

    _save_sessions(data)
    return True