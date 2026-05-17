"""
Base classes for Orbliss Adapters.

Adapters provide live context and state-checking capabilities
to the LLM agents (e.g. AWS resource state, Terraform docs).
"""

from typing import Protocol, runtime_checkable
from dataclasses import dataclass


@dataclass
class AdapterResult:
    success: bool
    data: str | dict | list
    error: str = ""


@runtime_checkable
class Adapter(Protocol):
    """Protocol for all Orbliss adapters."""
    
    @property
    def name(self) -> str:
        """Name of the adapter (e.g. 'aws', 'terraform')"""
        ...
        
    def get_capabilities(self) -> list[str]:
        """Return a list of capabilities this adapter provides."""
        ...
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """Check the current state of a resource (e.g. is EC2 running?)."""
        ...
        
    def get_docs(self, topic: str) -> AdapterResult:
        """Fetch live documentation or code examples for a topic."""
        ...
