"""Advanced environment variable tools."""

from __future__ import annotations

from typing import Any
import uuid

from nim_audit_mcp.tools.base import Tool, ToolParameter
from nim_audit_mcp.facts import Fact, FactCategory, FactSeverity


class EnvLintTool(Tool):
    """Lint environment files against NIM registry and rules."""

    @property
    def name(self) -> str:
        return "env_lint"

    @property
    def description(self) -> str:
        return "Lint a .env file against the NIM environment variable registry and rules"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="env_file",
                type="string",
                description="Path to .env file to lint",
            ),
            ToolParameter(
                name="rules_file",
                type="string",
                description="Path to custom rules YAML file",
                required=False,
                default=None,
            ),
        ]

    def execute(
        self,
        env_file: str,
        rules_file: str | None = None,
        **kwargs: Any,
    ) -> list[Fact]:
        """Execute env linting and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core.env import load_registry, load_rules, lint_env

            # Load env file
            env_vars = self._load_env_file(env_file)

            # Load registry and rules
            reg = load_registry(None)
            rules_doc = load_rules(rules_file)

            # Run lint
            result = lint_env(
                effective=env_vars,
                env_file_vars=env_vars,
                discovered_vars=[],
                reg=reg,
                rules_doc=rules_doc,
            )

            # Summary fact
            status_severity = {
                "PASS": FactSeverity.INFO,
                "WARN": FactSeverity.MEDIUM,
                "FAIL": FactSeverity.HIGH,
            }
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title=f"Env lint: {result.overall}",
                detail=f"Failures: {result.counts.get('fail', 0)}, "
                       f"Warnings: {result.counts.get('warn', 0)}, "
                       f"Info: {result.counts.get('info', 0)}",
                severity=status_severity.get(result.overall, FactSeverity.MEDIUM),
                data={
                    "overall": result.overall,
                    "counts": result.counts,
                    "file": env_file,
                },
            ))

            # Individual findings
            for finding in result.findings:
                severity_map = {
                    "fail": FactSeverity.HIGH,
                    "warn": FactSeverity.MEDIUM,
                    "info": FactSeverity.LOW,
                }
                sev = severity_map.get(finding.severity.value.lower(), FactSeverity.MEDIUM)

                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.LINT,
                    source=self.name,
                    title=f"[{finding.id}] {finding.env or 'general'}",
                    detail=finding.message,
                    severity=sev,
                    data={
                        "finding_id": finding.id,
                        "env_var": finding.env,
                    },
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use env linting",
                severity=FactSeverity.HIGH,
            ))
        except FileNotFoundError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="Env file not found",
                detail=f"Could not find file: {env_file}",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.LINT,
                source=self.name,
                title="Env lint error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts

    def _load_env_file(self, path: str) -> dict[str, str]:
        """Load environment variables from a file."""
        env: dict[str, str] = {}
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip("'\"")
                    if key:
                        env[key] = value
        return env


class EnvDiffTool(Tool):
    """Diff two environment files."""

    @property
    def name(self) -> str:
        return "env_diff"

    @property
    def description(self) -> str:
        return "Compare two .env files and identify changes with risk assessment"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="old_env_file",
                type="string",
                description="Path to old/baseline .env file",
            ),
            ToolParameter(
                name="new_env_file",
                type="string",
                description="Path to new/target .env file",
            ),
        ]

    def execute(
        self,
        old_env_file: str,
        new_env_file: str,
        **kwargs: Any,
    ) -> list[Fact]:
        """Execute env diff and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core.env import load_registry, diff_surfaces, risk_delta
            from nim_audit.models.env import EnvSurface

            # Load files
            old_vars = self._load_env_file(old_env_file)
            new_vars = self._load_env_file(new_env_file)

            # Load registry for risk assessment
            reg = load_registry(None)

            # Build surfaces and diff
            old_surface = EnvSurface(vars=old_vars)
            new_surface = EnvSurface(vars=new_vars)
            env_diff = diff_surfaces(old_surface, new_surface)

            # Calculate risk
            changed_keys = list(env_diff.changed.keys())
            risky = risk_delta(changed_keys, reg)

            # Summary fact
            has_changes = env_diff.added or env_diff.removed or env_diff.changed
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Env diff summary",
                detail=f"Added: {len(env_diff.added)}, Removed: {len(env_diff.removed)}, "
                       f"Changed: {len(env_diff.changed)}, Risky: {risky}",
                severity=FactSeverity.HIGH if risky > 0 else (FactSeverity.MEDIUM if has_changes else FactSeverity.INFO),
                data={
                    "added": len(env_diff.added),
                    "removed": len(env_diff.removed),
                    "changed": len(env_diff.changed),
                    "risky_changed": risky,
                },
            ))

            # Added vars
            for var in env_diff.added:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title=f"Added: {var}",
                    detail=f"New variable added with value: {new_vars.get(var, '')}",
                    severity=FactSeverity.LOW,
                    data={"variable": var, "value": new_vars.get(var)},
                ))

            # Removed vars
            for var in env_diff.removed:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title=f"Removed: {var}",
                    detail=f"Variable removed (was: {old_vars.get(var, '')})",
                    severity=FactSeverity.MEDIUM,
                    data={"variable": var, "old_value": old_vars.get(var)},
                ))

            # Changed vars
            for var, (old_val, new_val) in env_diff.changed.items():
                # Check if this is a risky variable
                is_risky = var in reg.entries if hasattr(reg, 'entries') else False
                entry = reg.entries.get(var) if hasattr(reg, 'entries') else None

                severity = FactSeverity.MEDIUM
                if entry and entry.affects:
                    # Higher severity if it affects performance/memory
                    severity = FactSeverity.HIGH

                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.DIFF,
                    source=self.name,
                    title=f"Changed: {var}",
                    detail=f"{old_val} -> {new_val}",
                    severity=severity,
                    data={
                        "variable": var,
                        "old_value": old_val,
                        "new_value": new_val,
                    },
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use env diff",
                severity=FactSeverity.HIGH,
            ))
        except FileNotFoundError as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Env file not found",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.DIFF,
                source=self.name,
                title="Env diff error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts

    def _load_env_file(self, path: str) -> dict[str, str]:
        """Load environment variables from a file."""
        env: dict[str, str] = {}
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip("'\"")
                    if key:
                        env[key] = value
        return env


class EnvDescribeTool(Tool):
    """Describe a NIM environment variable."""

    @property
    def name(self) -> str:
        return "env_describe"

    @property
    def description(self) -> str:
        return "Get detailed information about a NIM environment variable including impacts and interactions"

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="variable",
                type="string",
                description="Environment variable name (e.g., NIM_MAX_BATCH_SIZE)",
            ),
        ]

    def execute(self, variable: str, **kwargs: Any) -> list[Fact]:
        """Execute env describe and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core.env import load_registry, interactions_for

            reg = load_registry(None)
            entry = reg.entries.get(variable)

            if not entry:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title=f"Unknown variable: {variable}",
                    detail="Variable not found in NIM registry. It may be valid but undocumented.",
                    severity=FactSeverity.LOW,
                ))
                return facts

            # Main description fact
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title=f"{variable}",
                detail=f"Type: {entry.type or 'unknown'}, Default: {entry.default or 'none'}, "
                       f"Scope: {entry.scope or 'unknown'}",
                severity=FactSeverity.INFO,
                data={
                    "name": variable,
                    "type": entry.type,
                    "default": entry.default,
                    "scope": entry.scope,
                    "confidence": entry.confidence,
                    "precedence": entry.precedence,
                },
            ))

            # Affects
            if entry.affects:
                affects_str = ", ".join(
                    f"{a.metric.value}:{a.impact.value}" for a in entry.affects
                )
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title=f"{variable} affects",
                    detail=affects_str,
                    severity=FactSeverity.MEDIUM,
                ))

            # Failure modes
            if entry.failure_modes:
                for fm in entry.failure_modes:
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.ENVIRONMENT,
                        source=self.name,
                        title=f"{variable} failure mode",
                        detail=fm,
                        severity=FactSeverity.HIGH,
                    ))

            # Interactions
            interactions = interactions_for(variable, reg)
            for interaction in interactions:
                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title=f"{variable} interacts with {interaction['with']}",
                    detail=f"({interaction['type']}) {interaction['description']}",
                    severity=FactSeverity.MEDIUM,
                ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use env describe",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="Env describe error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts


class EnvRegistryTool(Tool):
    """List all known NIM environment variables."""

    @property
    def name(self) -> str:
        return "env_registry"

    @property
    def description(self) -> str:
        return "List all known NIM environment variables from the registry"

    @property
    def parameters(self) -> list[ToolParameter]:
        return []

    def execute(self, **kwargs: Any) -> list[Fact]:
        """Execute env registry list and return facts."""
        facts: list[Fact] = []

        try:
            from nim_audit.core.env import load_registry

            reg = load_registry(None)

            # Summary fact
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="NIM Environment Registry",
                detail=f"{len(reg.entries)} known environment variables",
                severity=FactSeverity.INFO,
                data={"count": len(reg.entries)},
            ))

            # Group by scope or type
            for name, entry in sorted(reg.entries.items()):
                affects_str = ", ".join(
                    f"{a.metric.value}:{a.impact.value}" for a in entry.affects
                ) if entry.affects else ""

                facts.append(Fact(
                    id=str(uuid.uuid4()),
                    category=FactCategory.ENVIRONMENT,
                    source=self.name,
                    title=name,
                    detail=f"Type: {entry.type or '-'}, Default: {entry.default or '-'}, "
                           f"Affects: {affects_str or '-'}",
                    severity=FactSeverity.INFO,
                    data={
                        "name": name,
                        "type": entry.type,
                        "default": entry.default,
                        "confidence": entry.confidence,
                    },
                ))

            # Warnings from registry
            if reg.warnings:
                for warning in reg.warnings:
                    facts.append(Fact(
                        id=str(uuid.uuid4()),
                        category=FactCategory.ENVIRONMENT,
                        source=self.name,
                        title="Registry warning",
                        detail=warning,
                        severity=FactSeverity.LOW,
                    ))

        except ImportError:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="nim-audit not available",
                detail="Install nim-audit to use env registry",
                severity=FactSeverity.HIGH,
            ))
        except Exception as e:
            facts.append(Fact(
                id=str(uuid.uuid4()),
                category=FactCategory.ENVIRONMENT,
                source=self.name,
                title="Env registry error",
                detail=str(e),
                severity=FactSeverity.HIGH,
            ))

        return facts
