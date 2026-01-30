"""MCP server for NVIDIA NIM container auditing.

This package provides an MCP (Model Context Protocol) server that exposes
nim-audit-agent tools for use with AI assistants like Claude.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from nim_audit_agent.tools import create_default_registry
from nim_audit_agent.facts import FactCollection
from nim_audit_agent.rubric import RiskRubric

__version__ = "0.1.0"


def create_server() -> Server:
    """Create and configure the MCP server."""
    server = Server("nim-audit")
    registry = create_default_registry()
    rubric = RiskRubric()

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        """List all available audit tools."""
        tools = []
        for tool in registry.list_tools():
            defn = tool.get_definition()
            
            # Build JSON schema for parameters
            properties = {}
            required = []
            for param in defn.parameters:
                properties[param.name] = {
                    "type": param.type if param.type != "dict" else "object",
                    "description": param.description,
                }
                if param.default is not None:
                    properties[param.name]["default"] = param.default
                if param.required:
                    required.append(param.name)
            
            tools.append(Tool(
                name=defn.name,
                description=defn.description,
                inputSchema={
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            ))
        
        return tools

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        """Execute an audit tool and return results."""
        tool = registry.get(name)
        if tool is None:
            return [TextContent(
                type="text",
                text=f"Error: Unknown tool '{name}'. Available: {', '.join(t.name for t in registry.list_tools())}",
            )]
        
        try:
            # Execute the tool
            facts = tool.execute(**arguments)
            
            # Assess risk
            collection = FactCollection()
            collection.add_many(facts)
            assessment = rubric.assess(collection)
            
            # Format human-readable summary
            severity_icons = {
                "critical": "🔴", "high": "🟠", "medium": "🟡",
                "low": "🟢", "info": "ℹ️"
            }
            
            lines = [
                f"## {name} Results\n",
                f"**Risk Level:** {assessment.level.value.upper()} (Score: {assessment.score}/100)\n",
                "### Findings\n",
            ]
            
            for fact in facts:
                icon = severity_icons.get(fact.severity.value, "•")
                lines.append(f"{icon} **[{fact.severity.value.upper()}]** {fact.title}")
                lines.append(f"   {fact.detail}\n")
            
            if assessment.recommendations:
                lines.append("### Recommendations\n")
                for i, rec in enumerate(assessment.recommendations, 1):
                    lines.append(f"{i}. {rec}")
            
            # Also include JSON for programmatic use
            result = {
                "tool": name,
                "risk_level": assessment.level.value,
                "risk_score": assessment.score,
                "facts": [
                    {
                        "severity": f.severity.value,
                        "title": f.title,
                        "detail": f.detail,
                        "data": f.data,
                    }
                    for f in facts
                ],
            }
            
            return [
                TextContent(type="text", text="\n".join(lines)),
                TextContent(type="text", text=f"\n<details><summary>JSON</summary>\n\n```json\n{json.dumps(result, indent=2)}\n```\n</details>"),
            ]
            
        except Exception as e:
            return [TextContent(type="text", text=f"Error: {str(e)}")]

    return server


async def run_server():
    """Run the MCP server."""
    server = create_server()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main():
    """Entry point for the MCP server."""
    asyncio.run(run_server())


if __name__ == "__main__":
    main()
