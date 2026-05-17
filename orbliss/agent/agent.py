"""
Orbliss Agent — LangGraph + SqliteSaver for persistent session memory.

Each session = a thread_id in the checkpointer's SQLite DB.
Streaming uses LangGraph stream_mode="updates" to show progress
while the checkpointer persists state across conversations.
"""

import sys
import threading
import itertools
import time
import sqlite3

from langchain_core.messages import AIMessage

from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.checkpoint.sqlite import SqliteSaver

from rich.console import Console

from ..storage import load_config, BASE_PATH
from .workflow import build_workflow, AgentState

console = Console()

# ─── Spinner ─────────────────────────────────────────────────────────
_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
_CLEAR = "\033[2K\r"  # ANSI: erase entire line + carriage return

# Lock prevents spinner and response from writing to stdout simultaneously
_write_lock = threading.Lock()


def _spinner(stop: threading.Event):
    """Animated spinner while agent is thinking."""
    for f in itertools.cycle(_FRAMES):
        if stop.is_set():
            break
        with _write_lock:
            sys.stdout.write(f"\r  {f} Orbliss thinking...")
            sys.stdout.flush()
        time.sleep(0.08)
    # Final cleanup — clear the spinner line
    with _write_lock:
        sys.stdout.write(_CLEAR)
        sys.stdout.flush()


# ─── Singleton: compiled graph ──────────────────────────────────────
_graph = None
_db_conn = None


def _build_graph():
    """Build LangGraph StateGraph with SqliteSaver checkpointer."""
    global _graph, _db_conn

    if _graph is not None:
        return _graph

    # SqliteSaver — persistent memory across sessions
    db_path = str(BASE_PATH / "memory.db")
    _db_conn = sqlite3.connect(db_path, check_same_thread=False)
    checkpointer = SqliteSaver(_db_conn)

    builder = build_workflow()
    _graph = builder.compile(checkpointer=checkpointer)
    return _graph


def warmup():
    """Pre-build graph at shell start (runs in background thread)."""
    try:
        _build_graph()
    except Exception:
        pass


# ─── System prompt ──────────────────────────────────────────────────
_SYS = (
    "You are Orbliss, a DevOps & Cloud AI assistant. "
    "Be concise. Include commands when useful."
)


# ─── Public API ─────────────────────────────────────────────────────
def stream_agent_response(user_input: str, session_id: str) -> str:
    """
    Stream LLM response for the given session.
    LangGraph checkpointer handles full conversation memory.
    """
    graph = _build_graph()

    # LangGraph config — thread_id = session_id for memory isolation
    lg_config = {"configurable": {"thread_id": session_id}}

    # Check if this session has prior messages (new session needs system prompt)
    state = graph.get_state(lg_config)
    has_history = bool(state and state.values and state.values.get("messages"))

    # Build input messages
    input_messages = []
    if not has_history:
        input_messages.append(("system", _SYS))
    input_messages.append(("human", user_input))

    # Start spinner
    stop = threading.Event()
    t = threading.Thread(target=_spinner, args=(stop,), daemon=True)
    t.start()

    buf = []
    first_output = True
    current_node = ""

    try:
        # Initial input to kick off the workflow
        initial_state = {
            "messages": input_messages,
        }

        # Clear sub_tasks for a new command if previous tasks are done
        if has_history:
            current_state = graph.get_state(lg_config).values
            tasks = current_state.get("sub_tasks", [])
            idx = current_state.get("current_task_index", 0)

            if not tasks or idx >= len(tasks):
                initial_state["sub_tasks"] = []
                initial_state["current_task_index"] = 0

        for event in graph.stream(
            initial_state,
            config=lg_config,
            stream_mode="updates",
        ):
            for node_name, state_updates in event.items():
                # Stop spinner on first output
                if first_output:
                    stop.set()
                    t.join(timeout=1)
                    first_output = False

                # Clear spinner line
                with _write_lock:
                    sys.stdout.write(_CLEAR)
                    sys.stdout.flush()

                # Get current state for progress context
                current_state = graph.get_state(lg_config).values
                idx = current_state.get("current_task_index", 0)
                sub_tasks = current_state.get("sub_tasks", [])
                task_desc = sub_tasks[idx] if idx < len(sub_tasks) else ""

                # Show progress labels on node transitions
                if node_name != current_node:
                    current_node = node_name

                    if node_name == "planner":
                        console.print("[dim cyan]  🧠 Planning task...[/dim cyan]")
                    elif node_name == "tool_selector":
                        console.print(f"[dim yellow]  🔍 Searching tools for sub-task {idx + 1}: {task_desc}[/dim yellow]")
                    elif node_name == "code_generator":
                        console.print(f"[dim magenta]  🤖 Generating code for sub-task {idx + 1}...[/dim magenta]")
                    elif node_name == "executor":
                        console.print("[dim blue]  ⚡ Running in sandbox...[/dim blue]")
                    elif node_name == "tool_saver":
                        console.print("[dim green]  💾 Saving successful tool...[/dim green]")

                # Print generated code
                if node_name == "code_generator" and "generated_code" in state_updates:
                    code = state_updates.get("generated_code", "")
                    if code:
                        console.print("\n[dim magenta]    ╭── Generated Code ──[/dim magenta]")
                        for line in code.split("\n"):
                            console.print(f"[dim magenta]    │[/dim magenta] {line}")
                        console.print("[dim magenta]    ╰────────────────────[/dim magenta]\n")

                # Print execution result
                if node_name == "executor" and "execution_result" in state_updates:
                    res = state_updates.get("execution_result", "")
                    if "Exit Code: 0" in res:
                        console.print("\n[dim green]    ╭── Execution Success ──[/dim green]")
                        for line in res.split("\n"):
                            if line.strip():
                                console.print(f"[dim green]    │[/dim green] {line}")
                        console.print("[dim green]    ╰───────────────────────[/dim green]\n")
                    else:
                        console.print("\n[dim red]    ╭── Execution Failed ──[/dim red]")
                        for line in res.split("\n")[-15:]:
                            console.print(f"[dim red]    │[/dim red] {line}")
                        console.print("[dim red]    ╰──────────────────────[/dim red]\n")

                # Print AI messages (chat responses, plan summaries, etc.)
                if "messages" in state_updates:
                    messages = state_updates["messages"]
                    if messages:
                        msg = messages[-1]
                        if isinstance(msg, AIMessage) and msg.content:
                            with _write_lock:
                                sys.stdout.write(_CLEAR)
                                console.print(f"[cyan]{msg.content}[/cyan]")
                                buf.append(msg.content)

        # If spinner is still running (no output was produced), stop it
        if first_output:
            stop.set()
            t.join(timeout=1)
            with _write_lock:
                sys.stdout.write(_CLEAR)
                sys.stdout.flush()

        print()
        return "".join(buf)

    except KeyboardInterrupt:
        stop.set()
        print()
        console.print("[yellow]Interrupted.[/yellow]")
        return ""

    except Exception as e:
        stop.set()
        t.join(timeout=0.3)
        print()
        console.print(f"[bold red]LLM Error:[/bold red] {e}")
        return ""
