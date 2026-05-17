"""
Adapter Registry.

Instantiates and manages all active adapters.
"""

from .tavily import TavilyAdapter
from .aws import AWSAdapter
from .terraform import TerraformAdapter
from .docker import DockerAdapter
from .k8s import K8sAdapter

# Instantiate singletons
_adapters = {
    "tavily": TavilyAdapter(),
    "aws": AWSAdapter(),
    "terraform": TerraformAdapter(),
    "docker": DockerAdapter(),
    "kubernetes": K8sAdapter()
}

def get_adapter(name: str):
    """Get an adapter by name."""
    return _adapters.get(name.lower())

def list_adapters() -> list[str]:
    """Get list of available adapter names."""
    return list(_adapters.keys())

def get_adapter_descriptions() -> str:
    """Format adapter capabilities for the LLM prompt."""
    lines = ["Available Adapters (for live docs and state checking):"]
    for name, adapter in _adapters.items():
        caps = ", ".join(adapter.get_capabilities())
        lines.append(f"  • {name}: {caps}")
    return "\n".join(lines)
