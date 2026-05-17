"""
Sandbox — Isolated Python execution environment for Orbliss agent.

Created once during `orbliss init`, reused for all code execution.
The agent writes code → runs it here → captures output.
"""

import subprocess
import uuid
import time
import os
from pathlib import Path
from dataclasses import dataclass, field

from rich.console import Console

console = Console()

BASE_PATH = Path.cwd() / ".orbliss"
SANDBOX_DIR = BASE_PATH / "sandbox"
VENV_DIR = SANDBOX_DIR / "venv"
WORKSPACE_DIR = SANDBOX_DIR / "workspace"
LOGS_DIR = SANDBOX_DIR / "logs"

# Python binary inside the sandbox venv
SANDBOX_PYTHON = VENV_DIR / "bin" / "python"

# Packages pre-installed in the sandbox
SANDBOX_PACKAGES = [
    "boto3",          # AWS SDK
    "paramiko",       # SSH
    "requests",       # HTTP
    "pyyaml",         # YAML parsing
    "jinja2",         # Templating
]

DEFAULT_TIMEOUT = 120  # seconds


# ─── Execution result ───────────────────────────────────────────────

@dataclass
class ExecResult:
    """Result of running code in the sandbox."""
    success: bool
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    script_path: str = ""
    duration: float = 0.0
    error: str = ""


# ─── Sandbox lifecycle ──────────────────────────────────────────────

def sandbox_exists() -> bool:
    """Check if sandbox venv is already created."""
    return SANDBOX_PYTHON.exists()


def create_sandbox() -> bool:
    """
    Create the sandbox Python venv + install DevOps packages.
    Called once during `orbliss init`.
    """
    console.print("\n[bold cyan]Creating sandbox environment...[/bold cyan]")

    # Create dirs
    for d in [SANDBOX_DIR, WORKSPACE_DIR, LOGS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    if sandbox_exists():
        console.print("[dim]  Sandbox already exists, skipping.[/dim]")
        return True

    # Find best Python for the venv
    python_bin = _find_python()
    if not python_bin:
        console.print("[bold red]  ✗ No Python 3.10+ found![/bold red]")
        return False

    console.print(f"[dim]  Using: {python_bin}[/dim]")

    # Create venv
    console.print("[dim]  Creating virtualenv...[/dim]")
    result = subprocess.run(
        [python_bin, "-m", "venv", str(VENV_DIR)],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        console.print(f"[bold red]  ✗ Venv creation failed:[/bold red] {result.stderr}")
        return False

    # Install packages
    console.print("[dim]  Installing DevOps packages...[/dim]")
    pip_bin = str(VENV_DIR / "bin" / "pip")
    result = subprocess.run(
        [pip_bin, "install", "--quiet"] + SANDBOX_PACKAGES,
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        console.print(f"[yellow]  ⚠ Some packages failed:[/yellow] {result.stderr[:200]}")
        # Non-fatal — continue anyway

    console.print("[bold green]  ✓ Sandbox ready[/bold green]")
    return True


def _find_python() -> str | None:
    """Find the best Python binary (prefer 3.10+)."""
    candidates = ["python3.10", "python3.11", "python3.12", "python3"]
    for name in candidates:
        try:
            result = subprocess.run(
                [name, "--version"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return name
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return None


# ─── Code execution ────────────────────────────────────────────────

def run_code(
    code: str,
    timeout: int = DEFAULT_TIMEOUT,
    env_vars: dict = None,
) -> ExecResult:
    """
    Run Python code in the sandbox.
    Writes code to a temp file → runs with sandbox Python → captures output.
    """
    if not sandbox_exists():
        return ExecResult(
            success=False,
            error="Sandbox not initialized. Run 'orbliss init' first.",
        )

    # Write code to workspace
    task_id = uuid.uuid4().hex[:8]
    script_path = WORKSPACE_DIR / f"task_{task_id}.py"
    script_path.write_text(code, encoding="utf-8")

    # Build environment
    env = os.environ.copy()
    if env_vars:
        env.update(env_vars)

    # Execute
    start = time.monotonic()
    try:
        result = subprocess.run(
            [str(SANDBOX_PYTHON), str(script_path)],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(WORKSPACE_DIR),
            env=env,
        )

        duration = time.monotonic() - start

        # Save log
        log_path = LOGS_DIR / f"task_{task_id}.log"
        log_path.write_text(
            f"--- STDOUT ---\n{result.stdout}\n"
            f"--- STDERR ---\n{result.stderr}\n"
            f"--- EXIT: {result.returncode} | TIME: {duration:.2f}s ---\n",
            encoding="utf-8",
        )

        return ExecResult(
            success=(result.returncode == 0),
            stdout=result.stdout[-4000:],  # cap output size
            stderr=result.stderr[-2000:],
            exit_code=result.returncode,
            script_path=str(script_path),
            duration=duration,
        )

    except subprocess.TimeoutExpired:
        duration = time.monotonic() - start
        return ExecResult(
            success=False,
            error=f"Execution timed out after {timeout}s",
            script_path=str(script_path),
            duration=duration,
        )

    except Exception as e:
        duration = time.monotonic() - start
        return ExecResult(
            success=False,
            error=str(e),
            script_path=str(script_path),
            duration=duration,
        )


def run_shell_command(
    command: str,
    timeout: int = DEFAULT_TIMEOUT,
) -> ExecResult:
    """
    Run a shell command (not Python) in the sandbox workspace.
    For terraform, kubectl, docker CLI commands.
    """
    start = time.monotonic()
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(WORKSPACE_DIR),
        )
        duration = time.monotonic() - start

        return ExecResult(
            success=(result.returncode == 0),
            stdout=result.stdout[-4000:],
            stderr=result.stderr[-2000:],
            exit_code=result.returncode,
            duration=duration,
        )

    except subprocess.TimeoutExpired:
        return ExecResult(
            success=False,
            error=f"Command timed out after {timeout}s",
            duration=time.monotonic() - start,
        )

    except Exception as e:
        return ExecResult(
            success=False,
            error=str(e),
            duration=time.monotonic() - start,
        )
