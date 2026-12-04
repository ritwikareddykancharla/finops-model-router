"""Tests for 429/529 burst failover, circuit breaker tripping, and 100% recovery."""

from __future__ import annotations

import pytest

from app.config import ProviderName, StepCategory
from app.router.finops_router import FinOpsModelRouter
from app.schemas import WorkflowStepInput


@pytest.mark.asyncio
async def test_429_burst_trips_bedrock_circuit_and_recovers_100_percent(
    fresh_router: FinOpsModelRouter,
) -> None:
    # Inject a burst of 6 HTTP 429 errors on AWS Bedrock (primary frontier provider)
    fresh_router.registry.inject_429_burst(ProviderName.BEDROCK, count=6, status_code=429)

    recovered = 0
    total_steps = 8
    fallback_providers = set()

    for idx in range(total_steps):
        step = WorkflowStepInput(
            step_id=f"s-burst-{idx}",
            name=f"Policy Synthesis Step {idx}",
            prompt=(
                f"Task {idx}: Synthesize regulatory compliance controls, cross-reference SOX exceptions, "
                "and justify board-level risk mitigation trade-offs."
            ),
            category_hint=StepCategory.POLICY_SYNTHESIS,
            expected_output_tokens=320,
        )
        res = await fresh_router.execute_step(
            step,
            workflow_id=f"wf-burst-{idx}",
            routing_policy="tiered_finops",
        )
        recovered += 1
        fallback_providers.add(res.provider)
        assert len(res.failover_events) >= 1

    # 100% recovery across all burst steps
    assert recovered == total_steps
    assert ProviderName.VERTEX in fallback_providers
    # Bedrock circuit breaker must have opened after hitting failure_threshold=2
    bedrock_circuit = fresh_router.circuit_breakers.get_state(ProviderName.BEDROCK)
    assert bedrock_circuit.state == "open"
    assert bedrock_circuit.total_trips >= 1


@pytest.mark.asyncio
async def test_cascading_429_burst_across_two_providers_falls_back_to_third(
    fresh_router: FinOpsModelRouter,
) -> None:
    # Inject 429 bursts on BOTH Vertex (primary fast) and OpenAI (secondary fast)
    fresh_router.registry.inject_429_burst(ProviderName.VERTEX, count=3, status_code=429)
    fresh_router.registry.inject_429_burst(ProviderName.OPENAI, count=3, status_code=529)

    step = WorkflowStepInput(
        step_id="s-triple-failover",
        name="Extraction Triple Failover",
        prompt="Extract structured invoice fields and line items into key-value JSON.",
        category_hint=StepCategory.EXTRACTION,
    )
    res = await fresh_router.execute_step(
        step,
        workflow_id="wf-triple-failover",
        routing_policy="tiered_finops",
    )
    assert res.provider == ProviderName.BEDROCK
    assert len(res.failover_events) >= 2
    status_codes = {ev.status_code for ev in res.failover_events}
    assert 429 in status_codes
    assert 529 in status_codes

    # Telemetry should tag this span as FAILOVER_RECOVERED
    spans = fresh_router.telemetry.list_spans(limit=5, workflow_id="wf-triple-failover")
    assert len(spans) == 1
    assert spans[0].status == "FAILOVER_RECOVERED"
