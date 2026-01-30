"""GPU compatibility tool."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class CompatTool(Tool):
    """Check GPU compatibility for a NIM image."""

    @property
    def name(self) -> str:
        return "gpu_compat"

    @property
    def description(self) -> str:
        return "Check if a GPU is compatible with a NIM image"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="image",
                type="string",
                description="NIM image reference",
            ),
            ToolParameter(
                name="gpu",
                type="string",
                description="GPU model (e.g., A100, A10, H100, L4, T4)",
            ),
            ToolParameter(
                name="driver_version",
                type="string",
                description="NVIDIA driver version",
                required=False,
                default=None,
            ),
        ]

    def execute(
        self, image: str, gpu: str, driver_version: str | None = None, **kwargs: Any
    ) -> list[Fact]:
        """Execute compatibility check and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import CompatChecker, NIMImage

            # Load image
            try:
                nim_image = NIMImage.from_local(image)
            except Exception:
                nim_image = NIMImage.from_registry(image)

            # Run compat check
            checker = CompatChecker()
            result = checker.check(nim_image, gpu=gpu, driver_version=driver_version)

            if not result.success or not result.report:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="Compatibility check failed",
                    detail=f"Could not check compatibility: {result.errors}",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            report = result.report

            # Overall compatibility
            if report.compatible:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title=f"GPU {gpu} is compatible",
                    detail=f"All compatibility checks passed for {gpu}",
                    severity=FactSeverity.INFO,
                    data={"gpu": gpu, "compatible": True},
                ))
            else:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title=f"GPU {gpu} is NOT compatible",
                    detail=f"Compatibility issues found for {gpu}",
                    severity=FactSeverity.CRITICAL,
                    data={"gpu": gpu, "compatible": False},
                ))

            # Specific checks
            if not report.compute_compatible:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="Compute capability insufficient",
                    detail=f"GPU compute capability does not meet requirements",
                    severity=FactSeverity.CRITICAL,
                ))

            if not report.memory_compatible:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="GPU memory insufficient",
                    detail=f"GPU does not have enough memory for this model",
                    severity=FactSeverity.CRITICAL,
                ))

            if not report.driver_compatible:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="Driver version incompatible",
                    detail=f"NVIDIA driver version does not meet requirements",
                    severity=FactSeverity.HIGH,
                ))

            # Warnings
            for warning in report.warnings:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="Compatibility warning",
                    detail=warning,
                    severity=FactSeverity.MEDIUM,
                ))

            # Recommendations
            for rec in report.recommendations:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.COMPATIBILITY,
                    source=self.name,
                    title="Recommendation",
                    detail=rec,
                    severity=FactSeverity.LOW,
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.COMPATIBILITY,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use compatibility checking",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.COMPATIBILITY,
                source=self.name,
                title="Compatibility check error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts
