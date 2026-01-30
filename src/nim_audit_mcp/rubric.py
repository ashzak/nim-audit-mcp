"""Risk assessment rubric for agent decisions."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from nim_audit_mcp.facts import Fact, FactCollection, FactSeverity, FactCategory


class RiskLevel(str, Enum):
    """Overall risk level for an operation."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskFactor(BaseModel):
    """A single risk factor with scoring."""

    model_config = {"frozen": True}

    name: str
    description: str
    score: int = Field(ge=0, le=100)
    category: str


class RiskAssessment(BaseModel):
    """Complete risk assessment from the rubric."""

    model_config = {"frozen": True}

    level: RiskLevel
    score: int = Field(ge=0, le=100)
    factors: list[RiskFactor]
    summary: str
    recommendations: list[str]

    def to_prompt_str(self) -> str:
        """Format for LLM prompt."""
        lines = [
            f"=== RISK ASSESSMENT ===",
            f"Level: {self.level.value.upper()}",
            f"Score: {self.score}/100",
            f"Summary: {self.summary}",
            "",
            "Risk Factors:",
        ]
        for f in self.factors:
            lines.append(f"  - {f.name} (+{f.score}): {f.description}")
        lines.append("")
        lines.append("Recommendations:")
        for r in self.recommendations:
            lines.append(f"  - {r}")
        return "\n".join(lines)


class RiskRubric:
    """Rubric for scoring risk from collected facts."""

    def assess(self, facts: FactCollection) -> RiskAssessment:
        """Assess overall risk from facts."""
        factors: list[RiskFactor] = []
        total_score = 0

        # Score based on fact severities
        for fact in facts.facts:
            factor = self._fact_to_factor(fact)
            if factor:
                factors.append(factor)
                total_score += factor.score

        # Cap at 100
        total_score = min(total_score, 100)

        # Determine level
        level = self._score_to_level(total_score)

        # Generate recommendations
        recommendations = self._generate_recommendations(facts, factors, level)

        # Summary
        summary = self._generate_summary(facts, level, total_score)

        return RiskAssessment(
            level=level,
            score=total_score,
            factors=factors,
            summary=summary,
            recommendations=recommendations,
        )

    def _fact_to_factor(self, fact: Fact) -> RiskFactor | None:
        """Convert a fact to a risk factor."""
        base_scores = {
            FactSeverity.INFO: 0,
            FactSeverity.LOW: 2,
            FactSeverity.MEDIUM: 8,
            FactSeverity.HIGH: 15,
            FactSeverity.CRITICAL: 25,
        }

        score = base_scores.get(fact.severity, 0)
        if score == 0:
            return None

        # Category multipliers
        category_multipliers = {
            FactCategory.COMPATIBILITY: 1.5,
            FactCategory.DIFF: 1.2,
            FactCategory.LINT: 1.0,
            FactCategory.ENVIRONMENT: 0.8,
            FactCategory.CONFIG: 0.8,
        }
        multiplier = category_multipliers.get(fact.category, 1.0)
        score = int(score * multiplier)

        return RiskFactor(
            name=fact.title,
            description=fact.detail,
            score=score,
            category=fact.category.value,
        )

    def _score_to_level(self, score: int) -> RiskLevel:
        """Convert numeric score to risk level."""
        if score >= 60:
            return RiskLevel.CRITICAL
        elif score >= 40:
            return RiskLevel.HIGH
        elif score >= 20:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _generate_summary(
        self, facts: FactCollection, level: RiskLevel, score: int
    ) -> str:
        """Generate a human-readable summary."""
        severity_counts = {
            "critical": facts.critical_count,
            "high": facts.high_count,
            "medium": facts.medium_count,
        }

        parts = []
        if severity_counts["critical"]:
            parts.append(f"{severity_counts['critical']} critical")
        if severity_counts["high"]:
            parts.append(f"{severity_counts['high']} high")
        if severity_counts["medium"]:
            parts.append(f"{severity_counts['medium']} medium")

        if not parts:
            return f"Low risk (score: {score}/100). No significant issues detected."

        issues_str = ", ".join(parts)
        return f"{level.value.upper()} risk (score: {score}/100). Issues: {issues_str}."

    def _generate_recommendations(
        self,
        facts: FactCollection,
        factors: list[RiskFactor],
        level: RiskLevel,
    ) -> list[str]:
        """Generate actionable recommendations."""
        recommendations: list[str] = []

        if level == RiskLevel.CRITICAL:
            recommendations.append("DO NOT deploy without addressing critical issues")
            recommendations.append("Review all breaking changes with the team")
        elif level == RiskLevel.HIGH:
            recommendations.append("Canary deploy to a single node first")
            recommendations.append("Monitor closely for 24-48 hours")
        elif level == RiskLevel.MEDIUM:
            recommendations.append("Consider staged rollout")
            recommendations.append("Review changed configurations")
        else:
            recommendations.append("Safe to deploy with standard monitoring")

        # Fact-specific recommendations
        for fact in facts.facts:
            if fact.category == FactCategory.COMPATIBILITY:
                if fact.severity in (FactSeverity.HIGH, FactSeverity.CRITICAL):
                    recommendations.append(f"Fix compatibility: {fact.title}")

            if "memory" in fact.title.lower():
                recommendations.append("Monitor GPU memory during deployment")

            if "batch" in fact.title.lower():
                recommendations.append("Set explicit batch size to maintain behavior")

            if "default" in fact.detail.lower() and fact.category == FactCategory.DIFF:
                recommendations.append("Pin env vars to preserve previous defaults")

        # Deduplicate and cap
        seen = set()
        unique = []
        for r in recommendations:
            if r not in seen:
                seen.add(r)
                unique.append(r)
        return unique[:7]
