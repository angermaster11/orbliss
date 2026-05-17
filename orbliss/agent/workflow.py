"""
LangGraph Multi-Agent Workflow.

Nodes:
- Planner: Classifies input as chat or infra task, breaks tasks into sub_tasks
- ToolSelector: Checks if we have a saved tool for the current sub-task
- CodeGenerator: Writes code if no tool exists
- Executor: Runs the code/tool in Sandbox
- Validator: Checks if execution succeeded
- ToolSaver: Saves successful code to the tool pool

Routing:
  START → planner
  planner → END           (if chat / greeting)
  planner → tool_selector (if infra task with sub_tasks)
  tool_selector → executor       (if tool found)
  tool_selector → code_generator (if no tool)
  code_generator → END      (if needs user input)
  code_generator → executor  (if code generated)
  executor → validator
  validator → tool_saver       (if success)
  validator → code_generator   (if failed, retries < 3)
  validator → tool_saver       (if failed, retries >= 3 — give up)
  tool_saver → tool_selector   (if more sub_tasks remain)
  tool_saver → END             (if all done)
"""

import json
from typing import TypedDict, Annotated, Sequence
import operator
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, START, END

from langchain_openai import ChatOpenAI, AzureChatOpenAI

from orbliss.storage import load_config
from .tools import search_docs, check_state, run_python_code, run_shell_command, search_tool_pool
from orbliss.tools import get_tool, load_tool_code, save_tool, mark_tool_used


# ─── State Definition ───────────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], operator.add]

    # Task management
    sub_tasks: list[str]
    current_task_index: int

    # Execution state for current sub-task
    current_tool_name: str | None
    generated_code: str | None
    execution_result: str | None
    retry_count: int


# ─── LLM Setup ──────────────────────────────────────────────────────

def _get_llm():
    """Create the LLM client from .orbliss/config.json."""
    config = load_config()
    api_url = config.get("openai_api_url", "https://api.openai.com/v1")
    api_key = config.get("openai_api_key")
    model_name = config.get("model", "gpt-4.1-mini")

    if "cognitiveservices.azure.com" in api_url or "openai.azure.com" in api_url:
        azure_endpoint = api_url.split("/openai")[0] if "/openai" in api_url else api_url
        return AzureChatOpenAI(
            azure_deployment=config.get("deployment", model_name),
            azure_endpoint=azure_endpoint,
            api_key=api_key,
            api_version=config.get("api_version", "2024-12-01-preview"),
            temperature=0.2,
        )
    else:
        return ChatOpenAI(
            model=model_name,
            openai_api_key=api_key,
            openai_api_base=api_url,
            temperature=0.2,
        )


# ─── Helper: check success from execution result ────────────────────

def _is_success(result: str) -> bool:
    """Determine if an execution result indicates success."""
    if not result:
        return False
    has_exit_zero = "Exit Code: 0" in result
    # Check that ERROR section is empty (just "ERROR:\n" with nothing after)
    error_section = result.split("ERROR:\n")[-1].strip() if "ERROR:\n" in result else ""
    return has_exit_zero and (not error_section)


# ─── Nodes ─────────────────────────────────────────────────────────

PLANNER_SYSTEM_PROMPT = """\
You are Orbliss, a friendly DevOps & Cloud AI assistant.

CLASSIFICATION RULES — follow these strictly:

1. **Greetings & small talk** (like "hey", "hi", "hello", "how are you", \
"what's up", "good morning", "thanks", "bye", "who are you", "what can you do") \
→ Reply conversationally as Orbliss. Do NOT generate any JSON list.

2. **Knowledge questions** (like "what is EC2?", "explain Docker networking", \
"how does Terraform work?") → Answer the question directly. Do NOT generate any JSON list.

3. **Infrastructure / DevOps tasks** (like "create an EC2 instance", \
"deploy this repo", "setup nginx", "create S3 bucket", "run terraform plan") \
→ Break it into a minimal list of atomic sub-tasks. Return ONLY a JSON list of strings. \
Example: ["Create an EC2 instance with t2.micro in ap-south-1"]

IMPORTANT:
- Keep sub-tasks to 1-3 maximum. Combine related steps.
- Do NOT return JSON for greetings or questions.
- If the user's message is ambiguous, ask for clarification instead of assuming.
"""


def planner_node(state: AgentState):
    """Classify user input and either chat or plan infra tasks."""
    llm = _get_llm()

    # Only plan if we don't have sub_tasks yet
    if state.get("sub_tasks"):
        return state

    res = llm.invoke(
        [SystemMessage(content=PLANNER_SYSTEM_PROMPT)] + list(state["messages"])
    )

    content = res.content.strip()

    # Try to extract JSON list (might be wrapped in ```json ... ```)
    json_str = content
    if "```json" in content:
        json_str = content.split("```json")[1].split("```")[0].strip()
    elif "```" in content and content.strip().startswith("```"):
        json_str = content.split("```")[1].split("```")[0].strip()

    # Check if it's a valid JSON list of task strings
    if json_str.startswith("[") and json_str.endswith("]"):
        try:
            tasks = json.loads(json_str)
            if isinstance(tasks, list) and all(isinstance(t, str) for t in tasks):
                return {
                    "sub_tasks": tasks,
                    "current_task_index": 0,
                    "messages": [AIMessage(content=f"Planning complete: {len(tasks)} sub-task(s).")]
                }
        except json.JSONDecodeError:
            pass

    # Not a JSON list → it's a conversational reply
    return {
        "sub_tasks": [],
        "messages": [AIMessage(content=content)]
    }


def tool_selector_node(state: AgentState):
    """Search the tool pool for an existing script for the current sub-task."""
    llm = _get_llm()
    tools = [search_tool_pool]
    llm_with_tools = llm.bind_tools(tools)

    idx = state["current_task_index"]
    task = state["sub_tasks"][idx]

    sys_prompt = (
        f"Your task is: {task}\n"
        "Search the tool pool to see if we already have a script for this. "
        "If you find an EXACT match, output the tool name wrapped in <TOOL_MATCH>name</TOOL_MATCH>. "
        "Otherwise, output <NO_MATCH>."
    )

    res = llm_with_tools.invoke([SystemMessage(content=sys_prompt)])

    match_name = None
    if "<TOOL_MATCH>" in res.content:
        match_name = res.content.split("<TOOL_MATCH>")[1].split("</TOOL_MATCH>")[0].strip()

    return {
        "current_tool_name": match_name,
        "generated_code": None,
        "execution_result": None,
        "retry_count": 0
    }


CODE_GENERATOR_SYSTEM_PROMPT = """\
You are a senior DevOps engineer writing Python code for a specific task.

RULES:
1. Write a standalone Python script that accomplishes the task.
2. Use boto3 for AWS operations. AWS credentials are ALREADY configured via \
   ~/.aws/credentials and environment variables. Do NOT hardcode any credentials.
   Just use `boto3.client(...)` or `boto3.resource(...)` — they auto-detect credentials.
3. Use proper error handling with try/except.
4. Print clear success/failure messages to stdout.
5. Output ONLY the Python code wrapped in ```python ... ```.

CREDENTIAL HANDLING:
- NEVER hardcode AWS access keys, secret keys, or tokens in the code.
- boto3 automatically picks up credentials from environment/config.
- If credentials are missing, the code should print a helpful error, not crash.

ERROR RECOVERY:
- If a previous execution failed, the error is provided below. Fix the issue.
- If the error is about missing credentials or configuration that the user hasn't \
  provided, output EXACTLY:
  <NEEDS_USER_INPUT>Your polite message asking for the required info</NEEDS_USER_INPUT>
"""


def code_generator_node(state: AgentState):
    """Write Python code to solve the current sub-task."""
    llm = _get_llm()

    idx = state["current_task_index"]
    task = state["sub_tasks"][idx]

    tools = [search_docs, check_state]
    llm_with_tools = llm.bind_tools(tools)

    task_prompt = f"TASK: {task}\n"
    prev_error = state.get("execution_result", "")
    if prev_error and "Exit Code: 0" not in prev_error:
        task_prompt += f"\nPREVIOUS ERROR (fix this):\n{prev_error}\n"
    else:
        task_prompt += "\nNo previous errors.\n"

    full_prompt = CODE_GENERATOR_SYSTEM_PROMPT + "\n" + task_prompt

    res = llm_with_tools.invoke(
        [SystemMessage(content=full_prompt)] + list(state["messages"])
    )

    # Handle tool calls (search_docs, check_state)
    if res.tool_calls:
        tool_call = res.tool_calls[0]
        tool_name = tool_call["name"]
        tool_args = tool_call["args"]

        tool_result = ""
        if tool_name == "search_docs":
            tool_result = search_docs.invoke(tool_args)
        elif tool_name == "check_state":
            tool_result = check_state.invoke(tool_args)

        # Re-invoke LLM with the tool result
        from langchain_core.messages import ToolMessage
        new_messages = (
            [SystemMessage(content=full_prompt)]
            + list(state["messages"])
            + [res, ToolMessage(content=str(tool_result), tool_call_id=tool_call["id"])]
        )
        res = llm_with_tools.invoke(new_messages)

    # Check if LLM needs user input
    if "<NEEDS_USER_INPUT>" in res.content:
        msg = res.content.split("<NEEDS_USER_INPUT>")[1]
        if "</NEEDS_USER_INPUT>" in msg:
            msg = msg.split("</NEEDS_USER_INPUT>")[0].strip()
        else:
            msg = msg.split("\n")[0].strip()
        return {
            "generated_code": None,
            "messages": [AIMessage(content=f"⚠️ {msg}")]
        }

    # Extract code from response
    code = ""
    if "```python" in res.content:
        code = res.content.split("```python")[1].split("```")[0].strip()
    elif "```" in res.content:
        code = res.content.split("```")[1].split("```")[0].strip()
    else:
        code = res.content.strip()

    return {"generated_code": code}


def executor_node(state: AgentState):
    """Run the tool or generated code in the sandbox."""
    if state.get("current_tool_name"):
        code = load_tool_code(state["current_tool_name"])
        if code:
            mark_tool_used(state["current_tool_name"])
        else:
            return {
                "execution_result": "Exit Code: 1\nSTDOUT:\n\nSTDERR:\n\nERROR:\nTool code not found on disk."
            }
    else:
        code = state.get("generated_code")

    if not code:
        return {
            "execution_result": "Exit Code: 1\nSTDOUT:\n\nSTDERR:\n\nERROR:\nNo code to execute."
        }

    from orbliss.sandbox import run_code
    res = run_code(code)

    output = (
        f"Exit Code: {res.exit_code}\n"
        f"STDOUT:\n{res.stdout}\n"
        f"STDERR:\n{res.stderr}\n"
        f"ERROR:\n{res.error}"
    )
    return {"execution_result": output}


def validator_node(state: AgentState):
    """Check if the execution was successful."""
    result = state.get("execution_result", "")
    success = _is_success(result)

    if success:
        return {"retry_count": state.get("retry_count", 0)}
    else:
        return {"retry_count": state.get("retry_count", 0) + 1}


def tool_saver_node(state: AgentState):
    """Save successful generated code to the tool pool & advance to next task."""
    result = state.get("execution_result", "")
    success = _is_success(result)

    if success and state.get("generated_code") and not state.get("current_tool_name"):
        idx = state["current_task_index"]
        task = state["sub_tasks"][idx]

        save_tool(
            name=f"task_{idx}_{hash(task) % 10000}",
            description=task,
            code=state["generated_code"],
            tags=["auto-generated"]
        )

    # Advance to next sub-task
    return {"current_task_index": state["current_task_index"] + 1}


# ─── Edges & Routing ───────────────────────────────────────────────

def router_after_planner(state: AgentState):
    """Chat response → END, infra tasks → tool_selector."""
    if not state.get("sub_tasks"):
        return END
    return "tool_selector"


def router_after_selector(state: AgentState):
    """Existing tool → executor, no tool → code_generator."""
    if state.get("current_tool_name"):
        return "executor"
    return "code_generator"


def router_after_generator(state: AgentState):
    """No code (needs input) → END, has code → executor."""
    if not state.get("generated_code"):
        return END
    return "executor"


def router_after_validator(state: AgentState):
    """Success → tool_saver, failed with retries left → code_generator, max retries → tool_saver."""
    result = state.get("execution_result", "")
    success = _is_success(result)

    if success:
        return "tool_saver"

    if state.get("retry_count", 0) >= 3:
        return "tool_saver"  # Give up, move to next task

    return "code_generator"


def router_after_saver(state: AgentState):
    """More tasks → tool_selector, all done → END."""
    if state["current_task_index"] >= len(state["sub_tasks"]):
        return END
    return "tool_selector"


# ─── Build Graph ───────────────────────────────────────────────────

def build_workflow():
    """Construct the LangGraph StateGraph with all nodes and edges."""
    builder = StateGraph(AgentState)

    builder.add_node("planner", planner_node)
    builder.add_node("tool_selector", tool_selector_node)
    builder.add_node("code_generator", code_generator_node)
    builder.add_node("executor", executor_node)
    builder.add_node("validator", validator_node)
    builder.add_node("tool_saver", tool_saver_node)

    builder.add_edge(START, "planner")

    builder.add_conditional_edges(
        "planner",
        router_after_planner,
        {END: END, "tool_selector": "tool_selector"}
    )

    builder.add_conditional_edges(
        "tool_selector",
        router_after_selector,
        {"executor": "executor", "code_generator": "code_generator"}
    )

    builder.add_conditional_edges(
        "code_generator",
        router_after_generator,
        {END: END, "executor": "executor"}
    )

    builder.add_edge("executor", "validator")

    builder.add_conditional_edges(
        "validator",
        router_after_validator,
        {"tool_saver": "tool_saver", "code_generator": "code_generator"}
    )

    builder.add_conditional_edges(
        "tool_saver",
        router_after_saver,
        {END: END, "tool_selector": "tool_selector"}
    )

    return builder
