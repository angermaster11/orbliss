"""
Tavily Search Adapter.

Used by the Orbliss agent to fetch live documentation, code snippets,
and recent StackOverflow/GitHub issues to write accurate code.
"""

import requests
from typing import Any

from orbliss.storage import load_config
from . import Adapter, AdapterResult


class TavilyAdapter(Adapter):
    
    @property
    def name(self) -> str:
        return "tavily"
        
    def get_capabilities(self) -> list[str]:
        return [
            "search_live_docs",
            "search_code_examples",
            "search_recent_errors"
        ]
        
    def check_state(self, resource_query: str) -> AdapterResult:
        """Tavily cannot check local/cloud state."""
        return AdapterResult(
            success=False,
            data="",
            error="Tavily adapter is for searching docs, not checking state."
        )
        
    def get_docs(self, topic: str) -> AdapterResult:
        """
        Search Tavily for developer docs/code for the given topic.
        """
        config = load_config()
        if not config:
            return AdapterResult(success=False, data="", error="Config missing")
            
        api_key = config.get("tavily_api_key")
        if not api_key:
            return AdapterResult(
                success=False, 
                data="", 
                error="Tavily API key not found. Please add 'tavily_api_key' to .orbliss/config.json"
            )

        try:
            response = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": api_key,
                    "query": topic,
                    "search_depth": "advanced",
                    "include_answer": True,
                    "max_results": 3
                },
                timeout=15
            )
            response.raise_for_status()
            data = response.json()
            
            # Combine the AI answer with top results
            answer = data.get("answer", "")
            results = data.get("results", [])
            
            combined = f"## AI Summary\n{answer}\n\n## Top Results\n"
            for r in results:
                combined += f"- {r.get('title')}: {r.get('content')}\n"
                
            return AdapterResult(success=True, data=combined)
            
        except requests.RequestException as e:
            return AdapterResult(success=False, data="", error=str(e))
