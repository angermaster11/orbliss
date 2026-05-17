"""
Terraform Adapter.

Checks Terraform state and executes Terraform commands using
the Orbliss sandbox shell.
"""

import json
from pathlib import Path

from . import Adapter, AdapterResult
from orbliss.sandbox import run_shell_command


class TerraformAdapter(Adapter):
    
    @property
    def name(self) -> str:
        return "terraform"
        
    def get_capabilities(self) -> list[str]:
        return [
            "terraform_init",
            "terraform_plan",
            "terraform_apply",
            "check_tf_state"
        ]
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """
        Check the state of a specific terraform resource by name.
        Uses `terraform state show <resource>`.
        """
        if not resource_query:
            # Check if terraform is installed
            res = run_shell_command("terraform --version")
            if not res.success:
                return AdapterResult(False, "", "Terraform not found in sandbox environment.")
            return AdapterResult(True, {"version": res.stdout.strip().split("\n")[0]})
            
        res = run_shell_command(f"terraform state show {resource_query}")
        if not res.success:
            return AdapterResult(False, "", f"Resource {resource_query} not found in state or terraform error: {res.stderr}")
            
        return AdapterResult(True, {"state_show": res.stdout.strip()})
        
    def get_docs(self, topic: str) -> AdapterResult:
        """
        Terraform registry docs. Delegates to Tavily.
        """
        from .tavily import TavilyAdapter
        tavily = TavilyAdapter()
        return tavily.get_docs(f"Terraform {topic} registry documentation example HCL")
