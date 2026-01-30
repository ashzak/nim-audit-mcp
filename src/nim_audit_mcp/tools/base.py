"""Base tool protocol and registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

from nim_audit_mcp.facts import Fact


class ToolParameter(BaseModel):
    """Definition of a tool parameter."""

    name: str
    type: str
    description: str
    required: bool = True
    default: Any = None


class ToolDefinition(BaseModel):
    """Definition of a tool for the agent."""

    name: str
    description: str
    parameters: list[ToolParameter]

    def to_prompt_str(self) -> str:
        """Format for LLM prompt."""
        params_str = ", ".join(
            f"{p.name}: {p.type}" + ("" if p.required else f" = {p.default}")
            for p in self.parameters
        )
        return f"{self.name}({params_str}) - {self.description}"


class Tool(ABC):
    """Base class for all tools.

    Tools are deterministic fact extractors. They take inputs,
    perform analysis, and return structured facts.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Tool name for identification."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description."""
        ...

    @property
    @abstractmethod
    def parameters(self) -> list[ToolParameter]:
        """Parameters this tool accepts."""
        ...

    @abstractmethod
    def execute(self, **kwargs: Any) -> list[Fact]:
        """Execute the tool and return facts.

        Args:
            **kwargs: Tool-specific parameters

        Returns:
            List of facts extracted by this tool
        """
        ...

    def get_definition(self) -> ToolDefinition:
        """Get the tool definition for the agent."""
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )


class ToolRegistry:
    """Registry of available tools."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        """List all registered tools."""
        return list(self._tools.values())

    def get_definitions(self) -> list[ToolDefinition]:
        """Get definitions of all tools."""
        return [t.get_definition() for t in self._tools.values()]

    def to_prompt_str(self) -> str:
        """Format all tools for LLM prompt."""
        lines = ["Available tools:"]
        for tool in self._tools.values():
            lines.append(f"  - {tool.get_definition().to_prompt_str()}")
        return "\n".join(lines)


def create_default_registry() -> ToolRegistry:
    """Create a registry with all default tools."""
    from nim_audit_mcp.tools.diff import DiffTool
    from nim_audit_mcp.tools.compat import CompatTool
    from nim_audit_mcp.tools.env import EnvTool
    from nim_audit_mcp.tools.lint import LintTool
    from nim_audit_mcp.tools.fingerprint import FingerprintTool, FingerprintCompareTool
    from nim_audit_mcp.tools.cluster import ClusterTool
    from nim_audit_mcp.tools.env_advanced import (
        EnvLintTool,
        EnvDiffTool,
        EnvDescribeTool,
        EnvRegistryTool,
    )

    registry = ToolRegistry()
    # Core tools
    registry.register(DiffTool())
    registry.register(CompatTool())
    registry.register(EnvTool())
    registry.register(LintTool())
    # Fingerprint tools
    registry.register(FingerprintTool())
    registry.register(FingerprintCompareTool())
    # Cluster tool
    registry.register(ClusterTool())
    # Advanced env tools
    registry.register(EnvLintTool())
    registry.register(EnvDiffTool())
    registry.register(EnvDescribeTool())
    registry.register(EnvRegistryTool())
    return registry
