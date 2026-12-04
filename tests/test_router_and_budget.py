"""Tests for Tiered FinOps routing savings, budget cap enforcement, and telemetry."""

from __future__ import annotations

import pytest

from app.config import ModelTier, ProviderName, StepCategory
from app.router.budget import BudgetExceededError, WorkflowBudgetTracker
from app.router.finops_router import FinOpsModelRouter
from app.schemas import IntakeWorkflowRequest, WorkflowStepInput


@pytest.mark.asyncio
async def test_tiered_finops_achieves_substantial_cost_and_latency_savings(
    fresh_router: FinOpsModelRouter,
) -> None:
    req_tiered = IntakeWorkflowRequest(
        use_case_name="AP Invoice Triage & Compliance",
        business_unit="Finance Ops",
        prompt=(
            "Extract invoice line items, classify vendor risk priority, reconcile SOX policy "
            "exceptions for price variances, and format an ERP-ready JSON payload."
        ),
        budget_usd=0.05,
        routing_policy="tiered_finops",
    )
    tiered_res = await fresh_router.evaluate_intake(req_tiered)

    req_frontier = req_tiered.model_copy(update={"routing_policy": "all_frontier"})
    frontier_res = await fresh_router.evaluate_intake(req_frontier)

    assert tiered_res.total_cost_usd < frontier_res.total_cost_usd
    assert tiered_res.cost_savings_pct >= 45.0
    assert tiered_res.total_latency_ms < frontier_res.total_latency_ms
    assert tiered_res.avg_quality_score >= 0.90

    # Verify telemetry spans were recorded
    spans = fresh_router.telemetry.list_spans(limit=20, workflow_id=tiered_res.workflow_id)
    assert len(spans) == len(tiered_res.step_results)
    assert all(s.attributes["finops.routing_policy"] == "tiered_finops" for s in spans)


@pytest.mark.asyncio
async def test_strict_usd_budget_raises_budget_exceeded_error(
    fresh_router: FinOpsModelRouter,
) -> None:
    step = WorkflowStepInput(
        step_id="s-policy",
        name="Regulatory Policy Synthesis",
        prompt=(
            "Synthesize cross-border GDPR and HIPAA compliance controls with detailed legal "
            "exception justifications and multi-step mitigation analysis."
        ),
        category_hint=StepCategory.POLICY_SYNTHESIS,
        expected_output_tokens=600,
    )
    # Deliberately tight budget that cannot afford frontier Sonnet ($0.0005)
    tracker = WorkflowBudgetTracker(budget_usd=0.0005, max_tokens=10_000, mode="strict")
    with pytest.raises(BudgetExceededError) as exc_info:
        await fresh_router.execute_step(
            step,
            workflow_id="wf-strict-fail",
            routing_policy="tiered_finops",
            budget_tracker=tracker,
        )
    assert exc_info.value.budget_usd == 0.0005


@pytest.mark.asyncio
async def test_downgrade_budget_mode_steps_down_frontier_to_fast(
    fresh_router: FinOpsModelRouter,
) -> None:
    step = WorkflowStepInput(
        step_id="s-downgrade",
        name="Policy Synthesis Under Tight Budget",
        prompt=(
            "Synthesize SOC2 Type II access governance controls and remediation recommendations "
            "with regulatory justification."
        ),
        category_hint=StepCategory.POLICY_SYNTHESIS,
        expected_output_tokens=450,
    )
    # Too tight for Bedrock Sonnet (~$0.0075), ample for Vertex Flash (~$0.0003)
    tracker = WorkflowBudgetTracker(budget_usd=0.0015, max_tokens=10_000, mode="downgrade")
    res = await fresh_router.execute_step(
        step,
        workflow_id="wf-downgrade",
        routing_policy="tiered_finops",
        budget_tracker=tracker,
    )
    assert res.tier_requested == ModelTier.FRONTIER
    assert res.tier_executed == ModelTier.FAST
    assert res.downgraded_for_budget is True
    assert res.cost_usd <= 0.0015


@pytest.mark.asyncio
async def test_token_cap_enforcement_raises_budget_exceeded(
    fresh_router: FinOpsModelRouter,
) -> None:
    step = WorkflowStepInput(
        step_id="s-tokens",
        name="Entity Extraction",
        prompt="Extract vendor entities and line items from this purchase order document.",
        category_hint=StepCategory.EXTRACTION,
        expected_output_tokens=400,
    )
    tracker = WorkflowBudgetTracker(budget_usd=1.0, max_tokens=200, mode="downgrade")
    with pytest.raises(BudgetExceededError):
        await fresh_router.execute_step(
            step,
            workflow_id="wf-token-cap",
            routing_policy="tiered_finops",
            budget_tracker=tracker,
        )


@pytest.mark.asyncio
async def test_single_provider_policy_pins_provider(fresh_router: FinOpsModelRouter) -> None:
    step = WorkflowStepInput(
        step_id="s-vertex",
        name="Vertex Pinned Step",
        prompt="Extract structured account fields from the quarterly statement.",
        category_hint=StepCategory.EXTRACTION,
    )
    res = await fresh_router.execute_step(
        step,
        workflow_id="wf-vertex-only",
        routing_policy="vertex_only",
    )
    assert res.provider == ProviderName.VERTEX
    assert res.tier_executed == ModelTier.FAST
