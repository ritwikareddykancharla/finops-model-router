"""Enterprise workflow step complexity classifier & intake auto-decomposer."""

from __future__ import annotations

import re

from app.config import ModelTier, StepCategory, settings
from app.schemas import ClassificationResult, WorkflowStepInput

_CATEGORY_BASE_COMPLEXITY: dict[StepCategory, float] = {
    StepCategory.FORMATTING: 0.16,
    StepCategory.EXTRACTION: 0.24,
    StepCategory.INTENT_TRIAGE: 0.34,
    StepCategory.MULTI_STEP_REASONING: 0.78,
    StepCategory.POLICY_SYNTHESIS: 0.84,
}

_CATEGORY_KEYWORDS: dict[StepCategory, tuple[str, ...]] = {
    StepCategory.EXTRACTION: (
        "extract",
        "parse",
        "entity",
        "entities",
        "fields",
        "invoice",
        "line items",
        "regex",
        "ner",
        "table",
        "ocr",
        "key-value",
        "metadata",
    ),
    StepCategory.FORMATTING: (
        "format",
        "json",
        "yaml",
        "csv",
        "markdown",
        "normalize",
        "schema",
        "serialize",
        "template",
        "clean up",
        "standardize",
        "redact",
    ),
    StepCategory.INTENT_TRIAGE: (
        "classify",
        "triage",
        "categorize",
        "route ticket",
        "intent",
        "sentiment",
        "priority",
        "severity",
        "label",
        "bucket",
        "tag",
        "detect language",
    ),
    StepCategory.MULTI_STEP_REASONING: (
        "root cause",
        "trade-off",
        "tradeoff",
        "multi-step",
        "reconcile",
        "compare scenarios",
        "counterfactual",
        "financial model",
        "sensitivity analysis",
        "deduce",
        "prove",
        "architecture decision",
        "dependency graph",
        "forecast",
        "anomaly investigation",
    ),
    StepCategory.POLICY_SYNTHESIS: (
        "policy",
        "compliance",
        "regulation",
        "regulatory",
        "gdpr",
        "hipaa",
        "sox",
        "soc2",
        "pci-dss",
        "legal",
        "contract clause",
        "governance",
        "audit finding",
        "remediation plan",
        "risk assessment",
        "synthesiz",
        "executive memo",
    ),
}

_HIGH_REASONING_MARKERS = (
    "step-by-step",
    "justify",
    "cite",
    "cross-reference",
    "conflict",
    "exception",
    "waiver",
    "mitigation",
    "board-level",
    "regulatory",
    "multi-jurisdiction",
    "ambiguous",
    "conflicting",
    "counterargument",
)


class ComplexityClassifier:
    """Scores workflow steps to route simple tasks to fast models and complex reasoning to frontier."""

    def __init__(self, frontier_threshold: float | None = None) -> None:
        self.frontier_threshold = (
            frontier_threshold
            if frontier_threshold is not None
            else settings.complexity_frontier_threshold
        )

    def classify(
        self,
        prompt: str,
        category_hint: StepCategory | None = None,
    ) -> ClassificationResult:
        lowered = prompt.lower()
        signals: list[str] = []

        if category_hint is not None:
            category = category_hint
            signals.append(f"explicit_category:{category.value}")
        else:
            category, matched = self._infer_category(lowered)
            signals.extend(matched)

        score = _CATEGORY_BASE_COMPLEXITY[category]

        # Structural & reasoning complexity modifiers
        word_count = len(prompt.split())
        if word_count > 120:
            score += 0.10
            signals.append("long_context_prompt")
        elif word_count > 60:
            score += 0.05
            signals.append("medium_context_prompt")

        reasoning_hits = [m for m in _HIGH_REASONING_MARKERS if m in lowered]
        if reasoning_hits:
            boost = min(0.18, 0.06 * len(reasoning_hits))
            score += boost
            signals.append(f"reasoning_markers:{','.join(reasoning_hits[:3])}")

        # Numbered multi-part instructions boost complexity
        numbered_steps = len(re.findall(r"(?:^|\s)(?:\d+\.|step\s+\d+)", lowered))
        if numbered_steps >= 3:
            score += 0.09
            signals.append(f"multi_part_instructions:{numbered_steps}")

        # Pure formatting/extraction constraint guard keeps truly mechanical tasks on fast tier
        if category in {StepCategory.FORMATTING, StepCategory.EXTRACTION} and not reasoning_hits:
            score = min(score, 0.48)
            signals.append("structured_fast_path")

        score = round(max(0.05, min(0.99, score)), 4)

        if score < 0.42:
            band = "low"
        elif score < self.frontier_threshold:
            band = "medium"
        else:
            band = "high"

        recommended_tier = (
            ModelTier.FRONTIER if score >= self.frontier_threshold else ModelTier.FAST
        )

        return ClassificationResult(
            category=category,
            complexity_score=score,
            complexity_band=band,  # type: ignore[arg-type]
            recommended_tier=recommended_tier,
            signals=signals or ["baseline_heuristic"],
        )

    def _infer_category(self, lowered: str) -> tuple[StepCategory, list[str]]:
        scores: dict[StepCategory, tuple[int, list[str]]] = {}
        for cat, keywords in _CATEGORY_KEYWORDS.items():
            hits = [kw for kw in keywords if kw in lowered]
            # Weight complex categories slightly higher on tie so safety/compliance isn't under-routed
            weight = 2 if cat in {StepCategory.POLICY_SYNTHESIS, StepCategory.MULTI_STEP_REASONING} else 1
            scores[cat] = (len(hits) * weight, hits)

        best_cat = max(scores.keys(), key=lambda c: scores[c][0])
        best_score, best_hits = scores[best_cat]
        if best_score == 0:
            # Default fallback: longer prompts with questions lean multi-step, short ones triage
            if len(lowered.split()) >= 45 or "?" in lowered:
                return StepCategory.MULTI_STEP_REASONING, ["fallback:analytical_prompt"]
            return StepCategory.INTENT_TRIAGE, ["fallback:general_triage"]
        return best_cat, [f"matched:{best_cat.value}({','.join(best_hits[:3])})"]


def decompose_intake_prompt(use_case_name: str, prompt: str) -> list[WorkflowStepInput]:
    """Auto-decompose a single enterprise intake brief into a realistic 4-step workflow."""
    lowered = prompt.lower()
    is_policy_heavy = any(
        kw in lowered
        for kw in ("policy", "compliance", "sox", "hipaa", "gdpr", "regulatory", "legal", "audit", "contract")
    )
    core_category = (
        StepCategory.POLICY_SYNTHESIS if is_policy_heavy else StepCategory.MULTI_STEP_REASONING
    )
    core_step_name = (
        "Policy & Regulatory Synthesis" if is_policy_heavy else "Multi-Step Risk & Reasoning Analysis"
    )

    return [
        WorkflowStepInput(
            step_id="step-1-extract",
            name="Entity & Metadata Extraction",
            prompt=(
                f"Extract structured entities, stakeholder identifiers, monetary amounts, SLA dates, "
                f"and system references for '{use_case_name}' from the following intake brief: {prompt}"
            ),
            category_hint=StepCategory.EXTRACTION,
            expected_output_tokens=220,
            ground_truth_keywords=["entities", "stakeholders", "sla", "metadata"],
        ),
        WorkflowStepInput(
            step_id="step-2-triage",
            name="Intent & Risk Tier Triage",
            prompt=(
                f"Classify business intent, operational priority, data sensitivity tier, and owning queue "
                f"for '{use_case_name}': {prompt}"
            ),
            category_hint=StepCategory.INTENT_TRIAGE,
            expected_output_tokens=180,
            ground_truth_keywords=["priority", "sensitivity", "routing", "queue"],
        ),
        WorkflowStepInput(
            step_id="step-3-reasoning",
            name=core_step_name,
            prompt=(
                f"Perform cross-referenced multi-step analysis, justify control trade-offs, evaluate "
                f"policy exceptions and regulatory risk mitigations for '{use_case_name}': {prompt}"
            ),
            category_hint=core_category,
            expected_output_tokens=480,
            ground_truth_keywords=["controls", "mitigation", "compliance", "recommendation"],
        ),
        WorkflowStepInput(
            step_id="step-4-format",
            name="Audit JSON & Executive Payload Formatting",
            prompt=(
                f"Format the approved intake summary, control checklist, and FinOps cost envelope "
                f"for '{use_case_name}' into strict normalized JSON schema v2.1."
            ),
            category_hint=StepCategory.FORMATTING,
            expected_output_tokens=200,
            ground_truth_keywords=["schema", "json", "audit_trail", "cost_envelope"],
        ),
    ]
