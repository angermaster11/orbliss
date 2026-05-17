"""
Tool Pool — Self-growing registry of reusable tools.

When the agent successfully generates code for a task, it saves it here
as a reusable tool. Next time a similar task comes, the tool is reused.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass

from rich.console import Console

console = Console()

BASE_PATH = Path.cwd() / ".orbliss"
TOOLS_DIR = BASE_PATH / "tools"
SCRIPTS_DIR = TOOLS_DIR / "scripts"
REGISTRY_FILE = TOOLS_DIR / "registry.json"


# ─── Data structures ────────────────────────────────────────────────

@dataclass
class Tool:
    name: str
    description: str
    args: list[str]
    tags: list[str]
    script: str            # relative path to script
    success_count: int = 0
    last_used: str = ""
    created_at: str = ""
    created_by: str = "agent"


# ─── Registry I/O ───────────────────────────────────────────────────

def _ensure_dirs():
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)


def _load_registry() -> dict:
    if not REGISTRY_FILE.exists():
        return {}
    with open(REGISTRY_FILE) as f:
        return json.load(f)


def _save_registry(data: dict):
    _ensure_dirs()
    with open(REGISTRY_FILE, "w") as f:
        json.dump(data, f, indent=2)


# ─── Public API ─────────────────────────────────────────────────────

def init_tool_pool():
    """Create tool pool directories (called during orbliss init)."""
    _ensure_dirs()
    if not REGISTRY_FILE.exists():
        _save_registry({})
    console.print("[dim]  Tool pool initialized.[/dim]")


def save_tool(
    name: str,
    description: str,
    code: str,
    args: list[str] = None,
    tags: list[str] = None,
) -> str:
    """
    Save a successful code snippet as a reusable tool.
    Returns the tool name.
    """
    _ensure_dirs()
    registry = _load_registry()

    # Sanitize name
    safe_name = name.lower().replace(" ", "_").replace("-", "_")

    # If tool with same name exists, version it
    if safe_name in registry:
        safe_name = f"{safe_name}_{uuid.uuid4().hex[:4]}"

    # Save script
    script_path = SCRIPTS_DIR / f"{safe_name}.py"
    script_path.write_text(code, encoding="utf-8")

    # Update registry
    now = datetime.now().isoformat()
    registry[safe_name] = {
        "name": safe_name,
        "description": description,
        "args": args or [],
        "tags": tags or [],
        "script": f"scripts/{safe_name}.py",
        "success_count": 1,
        "last_used": now,
        "created_at": now,
        "created_by": "agent",
    }

    _save_registry(registry)
    return safe_name


def get_tool(name: str) -> dict | None:
    """Get a tool by exact name."""
    registry = _load_registry()
    return registry.get(name)


def load_tool_code(name: str) -> str | None:
    """Load the Python code for a tool."""
    tool = get_tool(name)
    if not tool:
        return None

    script_path = TOOLS_DIR / tool["script"]
    if not script_path.exists():
        return None

    return script_path.read_text(encoding="utf-8")


def mark_tool_used(name: str):
    """Increment success count and update last_used."""
    registry = _load_registry()
    if name in registry:
        registry[name]["success_count"] += 1
        registry[name]["last_used"] = datetime.now().isoformat()
        _save_registry(registry)


def list_tools() -> list[dict]:
    """Return all tools, sorted by success_count (most used first)."""
    registry = _load_registry()
    tools = list(registry.values())
    tools.sort(key=lambda t: t.get("success_count", 0), reverse=True)
    return tools


def search_tools(query: str) -> list[dict]:
    """
    Simple keyword search across tool names, descriptions, and tags.
    Returns matching tools ranked by relevance.
    """
    registry = _load_registry()
    query_lower = query.lower()
    query_words = set(query_lower.split())

    results = []
    for tool in registry.values():
        score = 0
        searchable = (
            f"{tool['name']} {tool['description']} {' '.join(tool.get('tags', []))}"
        ).lower()

        # Exact name match
        if query_lower in tool["name"]:
            score += 10

        # Word matches
        for word in query_words:
            if word in searchable:
                score += 2

        # Tag matches
        for tag in tool.get("tags", []):
            if tag.lower() in query_words:
                score += 5

        if score > 0:
            results.append({**tool, "_score": score})

    results.sort(key=lambda t: t["_score"], reverse=True)
    return results


def get_tool_descriptions() -> str:
    """
    Return a formatted string of all available tools for the LLM prompt.
    Used by the Tool Selector agent.
    """
    tools = list_tools()
    if not tools:
        return "No tools available in the pool yet."

    lines = ["Available tools in the pool:"]
    for t in tools:
        args_str = ", ".join(t.get("args", [])) if t.get("args") else "none"
        tags_str = ", ".join(t.get("tags", [])) if t.get("tags") else ""
        lines.append(
            f"  • {t['name']}: {t['description']} "
            f"[args: {args_str}] [tags: {tags_str}] "
            f"[used: {t.get('success_count', 0)}x]"
        )

    return "\n".join(lines)


def delete_tool(name: str) -> bool:
    """Delete a tool from the pool."""
    registry = _load_registry()
    if name not in registry:
        return False

    # Delete script file
    tool = registry[name]
    script_path = TOOLS_DIR / tool["script"]
    if script_path.exists():
        script_path.unlink()

    del registry[name]
    _save_registry(registry)
    return True
