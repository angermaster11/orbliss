"""
LangChain Tool Wrappers.

These are the functions that the Orbliss agents (Code Generator, Executor) 
can call during the LangGraph execution.
"""

from langchain_core.tools import tool

from orbliss.sandbox import run_code, run_shell_command as _run_shell
from orbliss.adapters.registry import get_adapter
from orbliss.tools import search_tools as _search_tools


@tool
def search_docs(adapter_name: str, topic: str) -> str:
    """
    Search for live documentation or code examples using an adapter (e.g. 'aws', 'docker').
    Always use this before writing code if you are unsure about the latest SDK syntax.
    """
    adapter = get_adapter(adapter_name)
    if not adapter:
        # Fallback to pure tavily if adapter not found
        adapter = get_adapter("tavily")
        if not adapter:
            return "Error: No adapter found for search."
            
    res = adapter.get_docs(topic)
    if not res.success:
        return f"Error searching docs: {res.error}"
    return str(res.data)


@tool
def check_state(adapter_name: str, resource_query: str) -> str:
    """
    Check the current state of a resource (e.g., is EC2 instance running, does bucket exist?).
    Format:
    - aws: 'ec2:i-1234' or 's3:bucket-name'
    - terraform: 'aws_instance.web'
    - docker: 'container_name'
    - kubernetes: 'pod/my-pod -n default'
    """
    adapter = get_adapter(adapter_name)
    if not adapter:
        return f"Error: Adapter '{adapter_name}' not found."
        
    res = adapter.check_state(resource_query)
    if not res.success:
        return f"State check failed: {res.error}"
        
    import json
    return json.dumps(res.data, indent=2)


@tool
def run_python_code(code: str) -> str:
    """
    Execute Python code in the secure Orbliss Sandbox environment.
    The sandbox has boto3, paramiko, requests, and docker pre-installed.
    Returns the stdout/stderr or execution error.
    """
    res = run_code(code)
    
    output = f"Exit Code: {res.exit_code}\n"
    if res.stdout:
        output += f"STDOUT:\n{res.stdout}\n"
    if res.stderr:
        output += f"STDERR:\n{res.stderr}\n"
    if res.error:
        output += f"ERROR:\n{res.error}\n"
        
    return output


@tool
def run_shell_command(command: str) -> str:
    """
    Execute a shell command (e.g. terraform apply, kubectl get pods, docker build).
    Returns the stdout/stderr.
    """
    res = _run_shell(command)
    
    output = f"Exit Code: {res.exit_code}\n"
    if res.stdout:
        output += f"STDOUT:\n{res.stdout}\n"
    if res.stderr:
        output += f"STDERR:\n{res.stderr}\n"
    if res.error:
        output += f"ERROR:\n{res.error}\n"
        
    return output


@tool
def search_tool_pool(query: str) -> str:
    """
    Search the Orbliss Tool Pool for previously written scripts that match the query.
    Returns a list of tool names and descriptions.
    """
    results = _search_tools(query)
    if not results:
        return "No matching tools found in the pool."
        
    out = []
    for r in results:
        out.append(f"Tool: {r['name']}\nDescription: {r['description']}\nTags: {', '.join(r.get('tags', []))}\n")
    return "\n".join(out)
