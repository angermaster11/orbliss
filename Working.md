# Orbliss — System Design & Working Documentation

> **Orbliss** is a CLI-based AI agent that automates DevOps & cloud infrastructure tasks.
> The user types natural language → Orbliss plans, writes code, executes it in a sandbox, and saves the result for reuse.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Directory Structure](#2-directory-structure)
3. [Module Breakdown](#3-module-breakdown)
4. [LangGraph Workflow — The Brain](#4-langgraph-workflow--the-brain)
5. [Data Flow — What Happens When User Types Something](#5-data-flow--what-happens-when-user-types-something)
6. [Configuration & Storage](#6-configuration--storage)
7. [Adapter System](#7-adapter-system)
8. [Tool Pool — Self-Learning](#8-tool-pool--self-learning)
9. [Sandbox — Safe Code Execution](#9-sandbox--safe-code-execution)
10. [Key Design Decisions](#10-key-design-decisions)
11. [How to Extend](#11-how-to-extend)

---

## 1. Architecture Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                         USER (Terminal)                          │
│                     Types: "create an EC2"                       │
└─────────────────────────────┬────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────┐
│                      CLI Layer (main.py)                         │
│  Typer app → parses commands → routes to shell or subcommands   │
└─────────────────────────────┬────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────┐
│                   Interactive Shell (shell.py)                    │
│  REPL loop → built-in commands (help, sessions, new, switch)    │
│  Anything else → sends to AI Agent                              │
└─────────────────────────────┬────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────┐
│                    Agent Layer (agent/)                           │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │            LangGraph Workflow (workflow.py)              │    │
│  │                                                         │    │
│  │  [Planner] → [ToolSelector] → [CodeGenerator]          │    │
│  │                                    │                    │    │
│  │                                    ▼                    │    │
│  │                              [Executor]                 │    │
│  │                                    │                    │    │
│  │                                    ▼                    │    │
│  │                             [Validator]                 │    │
│  │                               /       \                 │    │
│  │                          success     fail               │    │
│  │                             │         │                 │    │
│  │                             ▼         ▼                 │    │
│  │                        [ToolSaver]  retry(max 3)        │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                  │
│  agent.py    → Compiles graph, manages spinner, streams output  │
│  tools.py    → LangChain tool wrappers (search_docs, run_code) │
│  workflow.py → All nodes, edges, routing, system prompts        │
└──────────────────┬──────────────────────┬────────────────────────┘
                   │                      │
         ┌─────────┘                      └──────────┐
         ▼                                           ▼
┌──────────────────┐                     ┌────────────────────────┐
│  Sandbox          │                     │  Adapters               │
│  (sandbox.py)     │                     │  (adapters/)            │
│                   │                     │                         │
│  Isolated venv    │                     │  AWS  → boto3 state     │
│  Runs Python code │                     │  Docker → CLI inspect   │
│  Runs shell cmds  │                     │  K8s → kubectl          │
│  Captures output  │                     │  Terraform → tf state   │
│  Timeout + logging│                     │  Tavily → web search    │
└──────────────────┘                     └────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────────────────────────┐
│                      Storage Layer                               │
│                                                                  │
│  storage.py → Sessions (JSON), Config (JSON)                    │
│  tools.py   → Tool Pool registry + saved scripts                │
│  memory.db  → LangGraph SqliteSaver (conversation memory)       │
└──────────────────────────────────────────────────────────────────┘
```

---

## 2. Directory Structure

```
orbliss/
├── setup.py                    # Package installer, creates `orbliss` CLI command
├── requirements.txt            # Python dependencies
├── README.md                   # Project readme
├── .gitignore                  # Git ignore rules
│
├── orbliss/                    # Main Python package
│   ├── __init__.py             # Package marker
│   ├── main.py                 # CLI entry point (Typer commands)
│   ├── shell.py                # Interactive REPL shell
│   ├── banner.py               # ASCII art banner display
│   ├── aws.py                  # AWS credential setup/logout (CLI layer)
│   ├── sandbox.py              # Isolated code execution environment
│   ├── storage.py              # Config + session management
│   ├── tools.py                # Tool Pool — save/load/search reusable scripts
│   │
│   ├── agent/                  # AI Agent brain
│   │   ├── __init__.py
│   │   ├── agent.py            # Graph compiler, spinner, streaming output
│   │   ├── workflow.py         # LangGraph nodes, edges, system prompts
│   │   └── tools.py            # LangChain @tool wrappers for the agent
│   │
│   └── adapters/               # Live context providers
│       ├── __init__.py         # Base Adapter protocol + AdapterResult
│       ├── registry.py         # Adapter singleton registry
│       ├── aws.py              # AWS state checker (boto3)
│       ├── docker.py           # Docker state checker (CLI)
│       ├── k8s.py              # Kubernetes state checker (kubectl)
│       ├── terraform.py        # Terraform state checker
│       └── tavily.py           # Web search for live docs
│
└── .orbliss/                   # Runtime data (gitignored)
    ├── config.json             # API keys, settings
    ├── sessions.json           # Session registry
    ├── memory.db               # LangGraph conversation memory
    ├── sandbox/                # Isolated Python venv
    │   ├── venv/               # Python virtualenv
    │   ├── workspace/          # Where generated scripts are saved
    │   └── logs/               # Execution logs
    ├── tools/                  # Tool Pool
    │   ├── registry.json       # Tool metadata
    │   └── scripts/            # Saved Python scripts
    ├── sessions/               # (reserved for future use)
    ├── logs/                   # (reserved for future use)
    ├── memory/                 # (reserved for future use)
    └── workflows/              # (reserved for future use)
```

---

## 3. Module Breakdown

### `main.py` — CLI Entry Point
**What it does:** Defines all CLI commands using Typer.

| Command | What it does |
|---------|-------------|
| `orbliss` (no args) | Start interactive shell with active session |
| `orbliss init` | First-time setup — asks for API keys, creates sandbox |
| `orbliss run new` | Create a new session and start shell |
| `orbliss run <id>` | Start shell with a specific session |
| `orbliss sessions` | List all sessions in a table |
| `orbliss aws setup` | Configure AWS credentials (~/.aws/) |
| `orbliss aws logout` | Delete AWS credentials |
| `orbliss tools list` | Show all tools in the pool |
| `orbliss tools delete <name>` | Delete a saved tool |

### `shell.py` — Interactive REPL
**What it does:** The main user interaction loop.

- Shows the banner on start
- Pre-warms LLM in a background thread
- Handles built-in commands: `help`, `sessions`, `new`, `switch <id>`, `status`, `exit`
- Anything else → sends to `stream_agent_response()` in the agent

### `banner.py` — ASCII Art
**What it does:** Displays the Orbliss logo and welcome message using Rich panels.

### `aws.py` — AWS Credential Manager (CLI layer)
**What it does:** Manages `~/.aws/credentials` and `~/.aws/config` files.
- `setup_aws()` — Prompts for access key, secret key, region → writes to ~/.aws/
- `check_aws_status()` — Calls STS `get_caller_identity` to verify connection
- `logout_aws()` — Deletes the credential files

### `storage.py` — Config & Sessions
**What it does:** Manages `.orbliss/config.json` and `.orbliss/sessions.json`.

**Config** stores: project name, API keys (OpenAI/Azure, Tavily), default region.

**Sessions** use a hashmap + ordered array design:
```json
{
  "active": "d10e2d65",
  "order": ["d10e2d65", "abc12345"],
  "sessions": {
    "d10e2d65": { "id": "d10e2d65", "name": "session-d10e2d65", "created_at": "..." },
    "abc12345": { "id": "abc12345", "name": "Default Session", "created_at": "..." }
  }
}
```

### `sandbox.py` — Safe Execution Environment
**What it does:** Runs generated Python/shell code in an isolated virtualenv.

- `create_sandbox()` — Creates a Python venv under `.orbliss/sandbox/venv/` with boto3, paramiko, requests, pyyaml, jinja2 pre-installed
- `run_code(code)` — Writes code to a temp file → runs with sandbox Python → captures stdout/stderr/exit_code → saves log
- `run_shell_command(command)` — Runs shell commands (terraform, kubectl, docker) in the sandbox workspace
- Timeout: 120s default
- Returns `ExecResult` dataclass

### `tools.py` — Tool Pool (Self-Learning)
**What it does:** When the agent successfully generates and runs code, it saves the script as a reusable "tool". Next time a similar task comes, it reuses the saved tool instead of regenerating.

- `save_tool(name, description, code, args, tags)` — Saves code as a .py file + adds metadata to registry.json
- `search_tools(query)` — Keyword search across tool names, descriptions, tags
- `load_tool_code(name)` — Reads the .py file for a saved tool
- `mark_tool_used(name)` — Increments success_count
- `get_tool_descriptions()` — Formats all tools for the LLM prompt

---

## 4. LangGraph Workflow — The Brain

This is the core intelligence. It's a **multi-node state machine** built with LangGraph.

### Workflow Diagram

```
                    ┌─────────┐
                    │  START   │
                    └────┬────┘
                         │
                         ▼
                   ┌───────────┐
                   │  Planner  │
                   └─────┬─────┘
                         │
              ┌──────────┴──────────┐
              │                     │
        Chat/Greeting          Infra Task
              │                     │
              ▼                     ▼
           ┌─────┐         ┌──────────────┐
           │ END │         │ ToolSelector │
           └─────┘         └──────┬───────┘
                                  │
                      ┌───────────┴───────────┐
                      │                       │
                 Tool Found              No Tool
                      │                       │
                      │                       ▼
                      │              ┌──────────────┐
                      │              │CodeGenerator  │
                      │              └──────┬───────┘
                      │                     │
                      │          ┌──────────┴──────────┐
                      │          │                      │
                      │     Needs Input           Has Code
                      │          │                      │
                      │          ▼                      │
                      │       ┌─────┐                   │
                      │       │ END │                   │
                      │       └─────┘                   │
                      │                                 │
                      └────────────┬────────────────────┘
                                   │
                                   ▼
                             ┌──────────┐
                             │ Executor │
                             └────┬─────┘
                                  │
                                  ▼
                            ┌───────────┐
                            │ Validator │
                            └─────┬─────┘
                                  │
                      ┌───────────┴───────────┐
                      │                       │
                   Success              Failed (retry<3)
                      │                       │
                      │                       └──► back to CodeGenerator
                      │
                      ▼
                 ┌───────────┐
                 │ ToolSaver │  (saves code + advances task index)
                 └─────┬─────┘
                       │
              ┌────────┴────────┐
              │                 │
         More Tasks        All Done
              │                 │
              ▼                 ▼
        ToolSelector         ┌─────┐
        (next task)          │ END │
                             └─────┘
```

### Node Details

| Node | File | What it does |
|------|------|-------------|
| **Planner** | `workflow.py` | Classifies input: greeting → chat reply, infra task → JSON list of sub-tasks |
| **ToolSelector** | `workflow.py` | Searches tool pool for existing scripts matching the sub-task |
| **CodeGenerator** | `workflow.py` | Writes Python code using LLM. Can call `search_docs` and `check_state` tools |
| **Executor** | `workflow.py` | Runs code in the sandbox via `sandbox.run_code()` |
| **Validator** | `workflow.py` | Checks if exit code = 0 and no errors in output |
| **ToolSaver** | `workflow.py` | Saves successful code to tool pool, advances to next sub-task |

### State Schema (`AgentState`)

```python
class AgentState(TypedDict):
    messages: list[BaseMessage]       # Full conversation history (LangGraph manages)
    sub_tasks: list[str]              # List of planned sub-tasks
    current_task_index: int           # Which sub-task we're on
    current_tool_name: str | None     # Matched tool from pool (if any)
    generated_code: str | None        # Code written by CodeGenerator
    execution_result: str | None      # Sandbox output
    retry_count: int                  # How many times we've retried this sub-task
```

### System Prompts

**Planner Prompt** (key part):
- Classifies into 3 categories: (1) greetings → reply normally, (2) knowledge questions → answer directly, (3) infra tasks → return JSON list
- This prevents "hey" from triggering EC2 creation

**Code Generator Prompt** (key part):
- NEVER hardcode AWS credentials — boto3 auto-detects from environment
- If credentials are missing, ask the user instead of crashing
- Proper error handling with try/except

---

## 5. Data Flow — What Happens When User Types Something

### Example: User types "hey"

```
1. shell.py → handle_command("hey") → not a built-in command
2. shell.py → stream_agent_response("hey", session_id)
3. agent.py → builds LangGraph graph (singleton)
4. agent.py → streams graph with input messages
5. workflow.py → Planner node:
   - LLM sees "hey" → classifies as greeting
   - Returns: { sub_tasks: [], messages: [AIMessage("Hey! I'm Orbliss...")] }
6. workflow.py → router_after_planner → sub_tasks is empty → END
7. agent.py → prints "Hey! I'm Orbliss..." to terminal
```

### Example: User types "create an EC2 instance"

```
1. shell.py → handle_command("create an EC2 instance") → not built-in
2. shell.py → stream_agent_response("create an EC2 instance", session_id)
3. agent.py → starts spinner → streams graph

4. Planner:
   - LLM classifies as infra task
   - Returns: { sub_tasks: ["Create a t2.micro EC2 instance in ap-south-1"], current_task_index: 0 }

5. ToolSelector:
   - Searches tool pool → no match
   - Returns: { current_tool_name: None }

6. CodeGenerator:
   - LLM writes boto3 Python script
   - Uses auto-detected AWS credentials (no hardcoding!)
   - Returns: { generated_code: "import boto3\n..." }

7. Executor:
   - sandbox.run_code(code) → runs in isolated venv
   - Returns: { execution_result: "Exit Code: 0\nSTDOUT: Instance i-abc123 created\n..." }

8. Validator:
   - Checks "Exit Code: 0" → success!
   - Returns: { retry_count: 0 }

9. ToolSaver:
   - Saves code to .orbliss/tools/scripts/task_0_1234.py
   - Advances: { current_task_index: 1 }

10. router_after_saver → current_task_index (1) >= len(sub_tasks) (1) → END
```

---

## 6. Configuration & Storage

### First-Time Setup (`orbliss init`)

```
1. Creates .orbliss/ directory with subdirs
2. Prompts user for:
   - OpenAI API URL (default: https://api.openai.com/v1, supports Azure)
   - OpenAI API Key
   - Tavily API Key (optional, for web search)
3. Saves to .orbliss/config.json
4. Creates default session
5. Initializes tool pool
6. Creates sandbox venv with DevOps packages
```

### Config File (`.orbliss/config.json`)

```json
{
    "project_name": "orbliss",
    "aws_connected": false,
    "default_region": "ap-south-1",
    "openai_api_url": "https://api.openai.com/v1",
    "openai_api_key": "sk-...",
    "tavily_api_key": "tvly-..."
}
```

### Conversation Memory

LangGraph's `SqliteSaver` stores all conversation history in `.orbliss/memory.db`.
Each session maps to a `thread_id` in the checkpointer — full conversation isolation.

---

## 7. Adapter System

Adapters give the agent **live context** — they can check the real state of cloud resources or search documentation.

### Protocol

```python
class Adapter(Protocol):
    name: str
    def get_capabilities(self) -> list[str]
    def check_state(self, resource_query: str) -> AdapterResult
    def get_docs(self, topic: str) -> AdapterResult
```

### Available Adapters

| Adapter | check_state | get_docs |
|---------|------------|----------|
| **AWS** | `ec2:i-1234` → instance state, IP | Delegates to Tavily: "AWS boto3 {topic}" |
| **Docker** | `container_name` → running/stopped/exit_code | Delegates to Tavily: "Docker {topic}" |
| **K8s** | `pod/my-pod -n default` → pod status | Delegates to Tavily: "Kubernetes {topic}" |
| **Terraform** | `aws_instance.web` → tf state show | Delegates to Tavily: "Terraform {topic}" |
| **Tavily** | N/A (search only) | Searches web for live docs & code examples |

### How the Agent Uses Adapters

The `CodeGenerator` node can call these LangChain tools:
- `search_docs(adapter_name, topic)` → calls `adapter.get_docs(topic)`
- `check_state(adapter_name, resource_query)` → calls `adapter.check_state(query)`

---

## 8. Tool Pool — Self-Learning

The tool pool makes Orbliss **smarter over time**.

### How it works:

```
First time: "create EC2"
  → CodeGenerator writes code
  → Executor runs it → SUCCESS
  → ToolSaver saves it as task_0_1234.py

Second time: "create EC2"
  → Planner creates sub-task
  → ToolSelector finds task_0_1234 in pool → MATCH!
  → Executor runs saved tool directly (no LLM call needed)
  → Faster execution, no LLM cost
```

### Registry Structure

```json
// .orbliss/tools/registry.json
{
  "task_0_1234": {
    "name": "task_0_1234",
    "description": "Create a t2.micro EC2 instance",
    "args": [],
    "tags": ["auto-generated"],
    "script": "scripts/task_0_1234.py",
    "success_count": 3,
    "last_used": "2026-05-18T01:30:00",
    "created_at": "2026-05-17T22:00:00",
    "created_by": "agent"
  }
}
```

---

## 9. Sandbox — Safe Code Execution

The sandbox is an **isolated Python virtual environment** where all agent-generated code runs.

### Why a Sandbox?

- Generated code might have bugs — sandbox prevents damage to the host system
- Separate dependency management — sandbox has boto3, paramiko, etc.
- Logging — every execution is logged with stdout/stderr/exit code
- Timeout — prevents infinite loops (120s default)

### Execution Flow

```
1. Agent generates Python code
2. sandbox.run_code(code):
   a. Writes code to .orbliss/sandbox/workspace/task_{id}.py
   b. Runs: .orbliss/sandbox/venv/bin/python task_{id}.py
   c. Captures stdout, stderr, exit_code
   d. Saves log to .orbliss/sandbox/logs/task_{id}.log
   e. Returns ExecResult dataclass
```

---

## 10. Key Design Decisions

| Decision | Why |
|----------|-----|
| **LangGraph over raw LangChain** | State machine with checkpointing gives us persistent memory, retry logic, and multi-step workflows |
| **SqliteSaver for memory** | Simple, file-based, no external DB needed. Each session = a thread_id |
| **Sandbox venv** | Isolates agent code from host. Agent can install packages without affecting the user's system |
| **Tool Pool** | Avoids re-generating the same code. Saves LLM costs. Gets faster over time |
| **Adapter Protocol** | Pluggable system — add new cloud providers by implementing the protocol |
| **Typer + Rich** | Beautiful CLI output with tables, panels, spinners. Typer handles arg parsing |

---

## 11. How to Extend

### Add a New Adapter (e.g., GCP)

1. Create `orbliss/adapters/gcp.py`:
```python
from . import Adapter, AdapterResult

class GCPAdapter(Adapter):
    @property
    def name(self) -> str:
        return "gcp"

    def get_capabilities(self) -> list[str]:
        return ["check_gce_instance", "check_gcs_bucket"]

    def check_state(self, resource_query: str) -> AdapterResult:
        # Use google-cloud-compute SDK
        ...

    def get_docs(self, topic: str) -> AdapterResult:
        from .tavily import TavilyAdapter
        return TavilyAdapter().get_docs(f"Google Cloud GCP {topic}")
```

2. Register in `orbliss/adapters/registry.py`:
```python
from .gcp import GCPAdapter
_adapters["gcp"] = GCPAdapter()
```

### Add a New CLI Command

Add to `main.py`:
```python
@app.command()
def deploy(repo_url: str):
    """Deploy a git repository."""
    from orbliss.shell import start_shell
    # Pre-fill the agent with the deploy command
    ...
```

### Modify the AI Behavior

- **Planner prompt** → `workflow.py` → `PLANNER_SYSTEM_PROMPT`
- **Code generation prompt** → `workflow.py` → `CODE_GENERATOR_SYSTEM_PROMPT`
- **Max retries** → `workflow.py` → `router_after_validator` (currently 3)
- **LLM model** → `.orbliss/config.json` → `"model"` field

---

## Summary of Cleanup Done

### Files Deleted
| File | Reason |
|------|--------|
| `.test/` directory | Dead test files with hardcoded API tokens — security risk |
| `.env` | Hardcoded AWS credentials (AKIA...) — not used by any code, security risk |
| `orbliss/agent/llm.py` | Dead code — old OpenAI client replaced by LangGraph workflow |
| `__pycache__/` dirs | Build artifacts, not needed in repo |

### Files Fixed
| File | What was fixed |
|------|---------------|
| `agent/workflow.py` | **Planner prompt** — "hey" no longer triggers EC2 creation. **Validator logic** — boolean operator precedence bug fixed. **Code generator** — no longer hardcodes AWS credentials. Added `_is_success()` helper |
| `agent/agent.py` | **Spinner bug** — `first` variable was never set to `False`, spinner never cleaned up properly. Renamed to `first_output` with correct lifecycle. Simplified execution result display |
