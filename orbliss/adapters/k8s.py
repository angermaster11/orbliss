"""
Kubernetes Adapter.

Checks cluster state (pods, deployments, namespaces) using kubectl in sandbox.
"""

from . import Adapter, AdapterResult
from orbliss.sandbox import run_shell_command


class K8sAdapter(Adapter):
    
    @property
    def name(self) -> str:
        return "kubernetes"
        
    def get_capabilities(self) -> list[str]:
        return [
            "check_cluster_connection",
            "list_pods",
            "check_resource_state"
        ]
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """
        Check state of a k8s resource (e.g. 'pod/my-pod -n default').
        """
        if not resource_query:
            # Check cluster connection
            res = run_shell_command("kubectl cluster-info")
            if not res.success:
                return AdapterResult(False, "", "Kubernetes cluster not accessible. Is KUBECONFIG set?")
            return AdapterResult(True, {"connected": True})
            
        res = run_shell_command(f"kubectl get {resource_query} -o json")
        if not res.success:
            return AdapterResult(False, "", f"Resource {resource_query} not found or error: {res.stderr}")
            
        import json
        try:
            data = json.loads(res.stdout)
            # Depending on resource type, status format varies
            status = data.get("status", {})
            return AdapterResult(True, status)
        except Exception as e:
            return AdapterResult(False, "", f"Failed to parse kubectl output: {e}")
            
    def get_docs(self, topic: str) -> AdapterResult:
        """
        K8s docs. Delegates to Tavily.
        """
        from .tavily import TavilyAdapter
        tavily = TavilyAdapter()
        return tavily.get_docs(f"Kubernetes kubectl YAML {topic} example")
