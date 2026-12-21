"""Tool contract shared by all agent tools.

Every tool has a name, a description and a JSON args schema (shown to the planner),
and is called with the agent state plus keyword args. Calls are counted in state.usage
and logged in state.trace by the agent loop, not by the tool.
"""
from typing import Any, Callable

from src.agent.state import AgentState


class Tool:
    def __init__(self, name: str, description: str, args_schema: dict,
                 fn: Callable[..., dict]):
        self.name, self.description, self.args_schema, self.fn = name, description, args_schema, fn

    def __call__(self, state: AgentState, **args: Any) -> dict:
        return self.fn(state, **args)

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "args": self.args_schema}


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    REGISTRY[tool.name] = tool
    return tool
