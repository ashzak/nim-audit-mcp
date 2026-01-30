"""Deterministic tools for fact extraction."""

from nim_audit_mcp.tools.base import Tool, ToolRegistry, create_default_registry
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

__all__ = [
    "Tool",
    "ToolRegistry",
    "create_default_registry",
    # Core tools
    "DiffTool",
    "CompatTool",
    "EnvTool",
    "LintTool",
    # Fingerprint tools
    "FingerprintTool",
    "FingerprintCompareTool",
    # Cluster tool
    "ClusterTool",
    # Advanced env tools
    "EnvLintTool",
    "EnvDiffTool",
    "EnvDescribeTool",
    "EnvRegistryTool",
]
