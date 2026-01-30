"""Behavioral fingerprinting tool."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class FingerprintTool(Tool):
    """Generate behavioral fingerprint for a NIM container."""

    @property
    def name(self) -> str:
        return "fingerprint"

    @property
    def description(self) -> str:
        return "Generate a behavioral fingerprint by running standard prompts against a NIM endpoint"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="image",
                type="string",
                description="NIM image reference",
            ),
            ToolParameter(
                name="endpoint",
                type="string",
                description="NIM endpoint URL (e.g., http://localhost:8000)",
            ),
        ]

    def execute(
        self, image: str, endpoint: str, **kwargs: Any
    ) -> list[Fact]:
        """Execute fingerprinting and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import NIMImage, BehavioralFingerprinter

            # Load image
            try:
                nim_image = NIMImage.from_local(image)
            except Exception:
                nim_image = NIMImage.from_registry(image)

            # Generate fingerprint
            fingerprinter = BehavioralFingerprinter()
            result = fingerprinter.generate(nim_image, endpoint=endpoint)

            if not result.success or not result.fingerprint:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.CONFIG,
                    source=self.name,
                    title="Fingerprint generation failed",
                    detail=f"Could not generate fingerprint: {result.errors}",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            fp = result.fingerprint

            # Summary fact
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.CONFIG,
                source=self.name,
                title="Behavioral fingerprint generated",
                detail=f"Generated fingerprint with {len(fp.responses)} responses",
                severity=FactSeverity.INFO,
                data={
                    "fingerprint_id": fp.fingerprint_id,
                    "response_count": len(fp.responses),
                    "avg_latency_ms": fp.avg_latency_ms,
                    "total_tokens_in": fp.total_tokens_in,
                    "total_tokens_out": fp.total_tokens_out,
                },
            ))

            # Latency analysis
            if fp.avg_latency_ms > 5000:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.CONFIG,
                    source=self.name,
                    title="High average latency",
                    detail=f"Average latency is {fp.avg_latency_ms:.1f}ms",
                    severity=FactSeverity.MEDIUM,
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.CONFIG,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use fingerprinting",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.CONFIG,
                source=self.name,
                title="Fingerprint error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts


class FingerprintCompareTool(Tool):
    """Compare two behavioral fingerprints."""

    @property
    def name(self) -> str:
        return "fingerprint_compare"

    @property
    def description(self) -> str:
        return "Compare two behavioral fingerprints to detect behavioral changes"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="source_file",
                type="string",
                description="Path to source fingerprint JSON file",
            ),
            ToolParameter(
                name="target_file",
                type="string",
                description="Path to target fingerprint JSON file",
            ),
            ToolParameter(
                name="tolerance",
                type="number",
                description="Similarity tolerance (0.0-1.0)",
                required=False,
                default=0.05,
            ),
        ]

    def execute(
        self,
        source_file: str,
        target_file: str,
        tolerance: float = 0.05,
        **kwargs: Any,
    ) -> list[Fact]:
        """Execute fingerprint comparison and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import BehavioralFingerprinter

            fingerprinter = BehavioralFingerprinter()

            # Load fingerprints
            source_fp = fingerprinter.load_fingerprint(source_file)
            target_fp = fingerprinter.load_fingerprint(target_file)

            # Compare
            comparison = fingerprinter.compare(source_fp, target_fp, tolerance=tolerance)

            # Summary fact
            severity = FactSeverity.INFO if comparison.is_similar else FactSeverity.HIGH
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Fingerprint comparison",
                detail=f"Similarity: {comparison.similarity_score:.1%}, "
                       f"Identical: {comparison.identical_responses}, "
                       f"Different: {comparison.different_responses}",
                severity=severity,
                data={
                    "source": source_fp.image_reference,
                    "target": target_fp.image_reference,
                    "similarity_score": comparison.similarity_score,
                    "identical_responses": comparison.identical_responses,
                    "different_responses": comparison.different_responses,
                    "is_similar": comparison.is_similar,
                    "latency_change_percent": comparison.latency_change_percent,
                },
            ))

            # Behavioral drift warning
            if not comparison.is_similar:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title="Behavioral drift detected",
                    detail=f"{comparison.different_responses} responses differ between versions",
                    severity=FactSeverity.HIGH,
                ))

            # Latency change
            if abs(comparison.latency_change_percent) > 25:
                severity = FactSeverity.MEDIUM if comparison.latency_change_percent > 0 else FactSeverity.LOW
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title="Significant latency change",
                    detail=f"Latency changed by {comparison.latency_change_percent:+.1f}%",
                    severity=severity,
                ))

            # Individual differences
            for diff in comparison.response_diffs[:5]:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title=f"Response diff: {diff.get('prompt_id', 'unknown')}",
                    detail=f"Source: {str(diff.get('source', ''))[:50]}... "
                           f"Target: {str(diff.get('target', ''))[:50]}...",
                    severity=FactSeverity.MEDIUM,
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use fingerprint comparison",
                severity=FactSeverity.HIGH,
            ))
        except FileNotFoundError as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Fingerprint file not found",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Fingerprint comparison error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts
