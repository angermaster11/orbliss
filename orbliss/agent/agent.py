"""
Orbliss Agent — LangGraph + SqliteSaver for persistent session memory.

Each session = a thread_id in the checkpointer's SQLite DB.
Streaming uses LangChain AzureChatOpenAI with stream_mode="messages"
so tokens arrive in real-time while the checkpointer persists state.
"""

import sys
import threading
import itertools
import time
import sqlite3

from langchain_openai import ChatOpenAI, AzureChatOpenAI
from langchain_core.messages import AIMessageChunk

from langgraph.graph import StateGraph, MessagesState, START, END
from langgraph.checkpoint.sqlite import SqliteSaver

from rich.console import Console

from ..storage import load_config, BASE_PATH

console = Console()

# ─── Spinner ─────────────────────────────────────────────────────────
_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
_CLEAR = "\033[2K\r"  # ANSI: erase entire line + carriage return

# Lock prevents spinner and response from writing to stdout simultaneously
_write_lock = threading.Lock()


def _spinner(stop: threading.Event):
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


# ─── Singleton: LLM + compiled graph ────────────────────────────────
_graph = None
_db_conn = None


def _build_graph():
    """Build LangGraph StateGraph with SqliteSaver checkpointer."""
    global _graph, _db_conn

    if _graph is not None:
        return _graph

    config = load_config()
    if not config:
        raise RuntimeError("Orbliss not initialised. Run 'orbliss init' first.")

    api_url = config.get("openai_api_url", "https://api.openai.com/v1")
    api_key = config.get("openai_api_key")
    model_name = config.get("model", "gpt-4.1-mini")

    # ── Build LLM ──
    if "cognitiveservices.azure.com" in api_url or "openai.azure.com" in api_url:
        azure_endpoint = (
            api_url.split("/openai")[0] if "/openai" in api_url else api_url
        )
        llm = AzureChatOpenAI(
            azure_deployment=config.get("deployment", model_name),
            azure_endpoint=azure_endpoint,
            api_key=api_key,
            api_version=config.get("api_version", "2024-12-01-preview"),
            streaming=True,
            max_completion_tokens=1024,
        )
    else:
        llm = ChatOpenAI(
            model=model_name,
            openai_api_key=api_key,
            openai_api_base=api_url,
            streaming=True,
            temperature=0.4,
            max_tokens=1024,
        )

    # ── Graph node ──
    def call_llm(state: MessagesState):
        return {"messages": [llm.invoke(state["messages"])]}

    builder = StateGraph(MessagesState)
    builder.add_node("llm", call_llm)
    builder.add_edge(START, "llm")
    builder.add_edge("llm", END)

    # ── SqliteSaver — persistent memory ──
    db_path = str(BASE_PATH / "memory.db")
    _db_conn = sqlite3.connect(db_path, check_same_thread=False)
    checkpointer = SqliteSaver(_db_conn)

    _graph = builder.compile(checkpointer=checkpointer)
    return _graph


def warmup():
    """Pre-build graph + LLM at shell start."""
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
    first = True

    try:
        for msg, metadata in graph.stream(
            {"messages": input_messages},
            config=lg_config,
            stream_mode="messages",
        ):
            # Only process AI response tokens
            if not isinstance(msg, AIMessageChunk):
                continue
            if not msg.content:
                continue

            if first:
                # Stop spinner and WAIT for it to finish before writing
                stop.set()
                t.join(timeout=1)  # ensure spinner thread is dead
                # Clear any leftover spinner text
                with _write_lock:
                    sys.stdout.write(_CLEAR)
                    sys.stdout.flush()
                first = False

            with _write_lock:
                sys.stdout.write(msg.content)
                sys.stdout.flush()
            buf.append(msg.content)

        if first:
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
