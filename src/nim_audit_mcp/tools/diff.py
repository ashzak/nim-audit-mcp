"""Diff tool for comparing container versions."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class DiffTool(Tool):
    """Compare two NIM container versions and extract diff facts."""

    @property
    def name(self) -> str:
        return "diff_images"

    @property
    def description(self) -> str:
        return "Compare two NIM container versions to identify changes"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="old_image",
                type="string",
                description="Old/source image reference (e.g., nvcr.io/nim/llama3:1.0)",
            ),
            ToolParameter(
                name="new_image",
                type="string",
                description="New/target image reference (e.g., nvcr.io/nim/llama3:1.1)",
            ),
        ]

    def execute(self, old_image: str, new_image: str, **kwargs: Any) -> list[Fact]:
        """Execute diff and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import DiffEngine, NIMImage

            # Load images
            try:
                img1 = NIMImage.from_local(old_image)
            except Exception:
                img1 = NIMImage.from_registry(old_image)

            try:
                img2 = NIMImage.from_local(new_image)
            except Exception:
                img2 = NIMImage.from_registry(new_image)

            # Run diff
            engine = DiffEngine()
            result = engine.diff(img1, img2)

            if not result.success or not result.report:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title="Diff failed",
                    detail=f"Could not diff images: {result.errors}",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            report = result.report

            # Add summary fact
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Diff summary",
                detail=f"{report.total_changes} changes: {report.added_count} added, {report.removed_count} removed, {report.modified_count} modified",
                severity=FactSeverity.INFO,
                data={
                    "total": report.total_changes,
                    "added": report.added_count,
                    "removed": report.removed_count,
                    "modified": report.modified_count,
                },
            ))

            # Add breaking changes as high-severity facts
            for bc in report.breaking_changes:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title=f"Breaking: {bc.title}",
                    detail=bc.description,
                    severity=FactSeverity.HIGH,
                    data={
                        "category": bc.category.value if hasattr(bc.category, 'value') else str(bc.category),
                        "impact": bc.impact,
                        "migration": bc.migration,
                    },
                ))

            # Add significant diff entries
            for entry in report.entries:
                if entry.severity.value in ("warning", "breaking"):
                    severity = FactSeverity.MEDIUM if entry.severity.value == "warning" else FactSeverity.HIGH
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.DIFF,
                        source=self.name,
                        title=f"Changed: {entry.path}",
                        detail=entry.description or f"{entry.old_value} → {entry.new_value}",
                        severity=severity,
                        data={
                            "category": entry.category.value if hasattr(entry.category, 'value') else str(entry.category),
                            "old": entry.old_value,
                            "new": entry.new_value,
                        },
                    ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use diff functionality",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Diff error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts
