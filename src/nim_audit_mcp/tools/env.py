"""Environment variable analysis tool."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class EnvTool(Tool):
    """Analyze environment variables for a NIM container."""

    @property
    def name(self) -> str:
        return "analyze_env"

    @property
    def description(self) -> str:
        return "Analyze environment variables and their impacts for a NIM image"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="image",
                type="string",
                description="NIM image reference",
            ),
            ToolParameter(
                name="env_vars",
                type="dict",
                description="Environment variables to analyze (name -> value)",
                required=False,
                default=None,
            ),
        ]

    def execute(
        self, image: str, env_vars: dict[str, str] | None = None, **kwargs: Any
    ) -> list[Fact]:
        """Execute environment analysis and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import ConfigAnalyzer, NIMImage

            # Load image
            try:
                nim_image = NIMImage.from_local(image)
            except Exception:
                nim_image = NIMImage.from_registry(image)

            # Run analysis
            analyzer = ConfigAnalyzer()
            result = analyzer.analyze(nim_image, env=env_vars or {})

            if not result.success or not result.report:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title="Environment analysis failed",
                    detail=f"Could not analyze environment: {result.errors}",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            report = result.report

            # Add summary fact
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="Environment analysis complete",
                detail=f"Analyzed {len(report.entries)} environment variables",
                severity=FactSeverity.INFO,
                data={"total_vars": len(report.entries)},
            ))

            # Add facts for each significant env var
            for entry in report.entries:
                impact_level = entry.impact.level.value if entry.impact else "none"
                severity = self._impact_to_severity(impact_level)
                if severity != FactSeverity.INFO:
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.ENVIRONMENT,
                        source=self.name,
                        title=f"Env var: {entry.name}",
                        detail=entry.description or f"Value: {entry.value}",
                        severity=severity,
                        data={
                            "name": entry.name,
                            "value": entry.value,
                            "impact": impact_level,
                            "default": entry.default_value,
                        },
                    ))

            # Add warnings
            for warning in report.warnings:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title="Configuration warning",
                    detail=warning,
                    severity=FactSeverity.MEDIUM,
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use environment analysis",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="Environment analysis error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts

    def _impact_to_severity(self, impact: str) -> FactSeverity:
        """Convert impact level to fact severity."""
        impact_map = {
            "critical": FactSeverity.CRITICAL,
            "high": FactSeverity.HIGH,
            "medium": FactSeverity.MEDIUM,
            "low": FactSeverity.LOW,
            "info": FactSeverity.INFO,
        }
        return impact_map.get(impact.lower(), FactSeverity.INFO)
