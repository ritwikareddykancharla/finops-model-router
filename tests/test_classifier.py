"""Tests for the workflow step ComplexityClassifier and intake auto-decomposer."""

from __future__ import annotations

from app.config import ModelTier, StepCategory
from app.router.classifier import ComplexityClassifier, decompose_intake_prompt


def test_simple_categories_route_to_fast_tier() -> None:
    clf = ComplexityClassifier()

    extract = clf.classify("Extract invoice number, vendor name, line items, and tax total from this PDF.")
    assert extract.category == StepCategory.EXTRACTION
    assert extract.recommended_tier == ModelTier.FAST
    assert extract.complexity_score < clf.frontier_threshold

    fmt = clf.classify("Format the extracted metadata into normalized JSON schema v2.1 and CSV.")
    assert fmt.category == StepCategory.FORMATTING
    assert fmt.recommended_tier == ModelTier.FAST

    triage = clf.classify("Classify incoming support ticket intent, sentiment, and SLA priority.")
    assert triage.category == StepCategory.INTENT_TRIAGE
    assert triage.recommended_tier == ModelTier.FAST


def test_complex_categories_route_to_frontier_tier() -> None:
    clf = ComplexityClassifier()

    reasoning = clf.classify(
        "Perform a multi-step root cause investigation and sensitivity analysis comparing "
        "counterfactual trade-offs across liquidity stress scenarios."
    )
    assert reasoning.category == StepCategory.MULTI_STEP_REASONING
    assert reasoning.recommended_tier == ModelTier.FRONTIER
    assert reasoning.complexity_score >= clf.frontier_threshold

    policy = clf.classify(
        "Synthesize a multi-jurisdiction GDPR and SOX 404 regulatory compliance remediation plan "
        "justifying contract clause exceptions and governance controls."
    )
    assert policy.category == StepCategory.POLICY_SYNTHESIS
    assert policy.recommended_tier == ModelTier.FRONTIER
    assert policy.complexity_band == "high"


def test_explicit_category_hint_and_reasoning_boost() -> None:
    clf = ComplexityClassifier()
    res = clf.classify(
        "Step 1. Cross-reference conflicting regulatory clauses. "
        "Step 2. Justify board-level waiver mitigation. "
        "Step 3. Cite multi-jurisdiction exceptions.",
        category_hint=StepCategory.INTENT_TRIAGE,
    )
    assert res.category == StepCategory.INTENT_TRIAGE
    assert res.complexity_score >= clf.frontier_threshold
    assert res.recommended_tier == ModelTier.FRONTIER


def test_decompose_intake_prompt_produces_mixed_tiers() -> None:
    steps = decompose_intake_prompt(
        "SOX Access Review Copilot",
        "Automate quarterly SOX 404 user access compliance reviews across ERP and cloud IAM.",
    )
    assert len(steps) == 4
    clf = ComplexityClassifier()
    tiers = [clf.classify(s.prompt, category_hint=s.category_hint).recommended_tier for s in steps]
    assert tiers.count(ModelTier.FAST) == 3
    assert tiers.count(ModelTier.FRONTIER) == 1
