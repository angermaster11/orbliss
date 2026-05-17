"""
Docker Adapter.

Checks Docker state (containers, images, networks) using sandbox CLI.
"""

from . import Adapter, AdapterResult
from orbliss.sandbox import run_shell_command


class DockerAdapter(Adapter):
    
    @property
    def name(self) -> str:
        return "docker"
        
    def get_capabilities(self) -> list[str]:
        return [
            "check_docker_daemon",
            "list_containers",
            "check_container_state"
        ]
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """
        Check state of docker daemon or a specific container.
        resource_query can be empty (daemon check) or container name/id.
        """
        if not resource_query:
            # Check daemon
            res = run_shell_command("docker info")
            if not res.success:
                return AdapterResult(False, "", "Docker daemon not running or not accessible.")
            return AdapterResult(True, {"daemon_running": True})
            
        # Check specific container
        res = run_shell_command(f"docker inspect {resource_query}")
        if not res.success:
            return AdapterResult(False, "", f"Container {resource_query} not found.")
            
        import json
        try:
            data = json.loads(res.stdout)
            state = data[0].get("State", {})
            return AdapterResult(True, {
                "status": state.get("Status"),
                "running": state.get("Running"),
                "exit_code": state.get("ExitCode")
            })
        except Exception as e:
            return AdapterResult(False, "", f"Failed to parse docker inspect output: {e}")
            
    def get_docs(self, topic: str) -> AdapterResult:
        """
        Docker docs. Delegates to Tavily.
        """
        from .tavily import TavilyAdapter
        tavily = TavilyAdapter()
        return tavily.get_docs(f"Docker CLI dockerfile compose {topic} tutorial example")
