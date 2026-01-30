"""Policy linting tool."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class LintTool(Tool):
    """Lint a NIM container against policy rules."""

    @property
    def name(self) -> str:
        return "lint_config"

    @property
    def description(self) -> str:
        return "Lint a NIM image configuration against policy rules"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="image",
                type="string",
                description="NIM image reference",
            ),
            ToolParameter(
                name="policy",
                type="string",
                description="Policy file path or built-in policy name",
                required=False,
                default="default",
            ),
        ]

    def execute(
        self, image: str, policy: str = "default", **kwargs: Any
    ) -> list[Fact]:
        """Execute linting and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core import PolicyLinter, NIMImage

            # Load image
            try:
                nim_image = NIMImage.from_local(image)
            except Exception:
                nim_image = NIMImage.from_registry(image)

            # Run linting
            linter = PolicyLinter()

            # Load policy if it's a file path, otherwise use built-in rules
            policy_obj = None
            if policy != "default" and policy:
                try:
                    policy_obj = linter.load_policy(policy)
                except Exception:
                    pass  # Fall back to built-in rules

            result = linter.lint(nim_image, policy=policy_obj, include_builtin=True)

            if not result.success:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.LINT,
                    source=self.name,
                    title="Linting failed",
                    detail=f"Could not lint image: {result.errors}",
                    severity=FactSeverity.HIGH,
                ))
                return facts

            # Summary fact
            total_rules = len(result.policy.enabled_rules)
            error_count = result.error_count
            warning_count = result.warning_count
            passed_count = total_rules - len(result.violations)

            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="Lint summary",
                detail=f"Policy: {result.policy.name}. Passed: {passed_count}, Errors: {error_count}, Warnings: {warning_count}",
                severity=FactSeverity.INFO if error_count == 0 else FactSeverity.HIGH,
                data={
                    "policy": result.policy.name,
                    "passed": passed_count,
                    "errors": error_count,
                    "warnings": warning_count,
                },
            ))

            # Add facts for each violation
            for violation in result.violations:
                severity = self._rule_severity_to_fact(violation.rule.severity.value)
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.LINT,
                    source=self.name,
                    title=f"Violation: {violation.rule.id}",
                    detail=violation.message,
                    severity=severity,
                    data={
                        "rule_id": violation.rule.id,
                        "rule_name": violation.rule.name,
                        "location": violation.location,
                        "expected": violation.expected_value,
                        "actual": violation.actual_value,
                        "remediation": violation.rule.remediation,
                    },
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use policy linting",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="Lint error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts

    def _rule_severity_to_fact(self, severity: str) -> FactSeverity:
        """Convert rule severity to fact severity."""
        severity_map = {
            "error": FactSeverity.CRITICAL,
            "critical": FactSeverity.CRITICAL,
            "high": FactSeverity.HIGH,
            "warning": FactSeverity.MEDIUM,
            "medium": FactSeverity.MEDIUM,
            "info": FactSeverity.LOW,
            "low": FactSeverity.LOW,
        }
        return severity_map.get(severity.lower(), FactSeverity.MEDIUM)
