"""Fact representation for agent reasoning."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class FactCategory(str, Enum):
    """Categories of facts extracted from containers."""

    MANIFEST = "manifest"
    LABELS = "labels"
    ENVIRONMENT = "environment"
    LAYERS = "layers"
    CONFIG = "config"
    COMPATIBILITY = "compatibility"
    DIFF = "diff"
    LINT = "lint"


class FactSeverity(str, Enum):
    """Severity level of a fact for risk assessment."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Fact(BaseModel):
    """A single fact extracted by a tool.

    Facts are structured pieces of information that the agent
    reasons over. They come from deterministic tool calls.
    """

    model_config = {"frozen": True}

    id: str = Field(description="Unique fact identifier")
    category: FactCategory = Field(description="Category of this fact")
    source: str = Field(description="Tool that produced this fact")
    title: str = Field(description="Short description of the fact")
    detail: str = Field(description="Detailed explanation")
    severity: FactSeverity = Field(default=FactSeverity.INFO)
    data: dict[str, Any] = Field(default_factory=dict, description="Structured data")
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    def to_prompt_str(self) -> str:
        """Format fact for inclusion in LLM prompt."""
        lines = [
            f"[{self.severity.value.upper()}] {self.title}",
            f"  Category: {self.category.value}",
            f"  Detail: {self.detail}",
        ]
        if self.data:
            lines.append(f"  Data: {self.data}")
        return "\n".join(lines)


class FactCollection(BaseModel):
    """Collection of facts from multiple tool calls."""

    model_config = {"frozen": False}

    facts: list[Fact] = Field(default_factory=list)
    query: str = Field(default="", description="Original user query")
    tools_called: list[str] = Field(default_factory=list)

    def add(self, fact: Fact) -> None:
        """Add a fact to the collection."""
        self.facts.append(fact)

    def add_many(self, facts: list[Fact]) -> None:
        """Add multiple facts."""
        self.facts.extend(facts)

    def by_category(self, category: FactCategory) -> list[Fact]:
        """Get facts by category."""
        return [f for f in self.facts if f.category == category]

    def by_severity(self, min_severity: FactSeverity) -> list[Fact]:
        """Get facts at or above a severity level."""
        severity_order = [
            FactSeverity.INFO,
            FactSeverity.LOW,
            FactSeverity.MEDIUM,
            FactSeverity.HIGH,
            FactSeverity.CRITICAL,
        ]
        min_idx = severity_order.index(min_severity)
        return [f for f in self.facts if severity_order.index(f.severity) >= min_idx]

    def to_prompt_str(self) -> str:
        """Format all facts for inclusion in LLM prompt."""
        if not self.facts:
            return "No facts collected."

        lines = [f"=== FACTS ({len(self.facts)} total) ===\n"]
        for fact in self.facts:
            lines.append(fact.to_prompt_str())
            lines.append("")
        return "\n".join(lines)

    @property
    def highest_severity(self) -> FactSeverity:
        """Get the highest severity among all facts."""
        if not self.facts:
            return FactSeverity.INFO

        severity_order = [
            FactSeverity.INFO,
            FactSeverity.LOW,
            FactSeverity.MEDIUM,
            FactSeverity.HIGH,
            FactSeverity.CRITICAL,
        ]
        max_idx = max(severity_order.index(f.severity) for f in self.facts)
        return severity_order[max_idx]

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.facts if f.severity == FactSeverity.CRITICAL)

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.facts if f.severity == FactSeverity.HIGH)

    @property
    def medium_count(self) -> int:
        return sum(1 for f in self.facts if f.severity == FactSeverity.MEDIUM)
