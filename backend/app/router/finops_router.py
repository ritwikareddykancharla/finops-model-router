"""Tiered FinOps Model Router with budget enforcement, circuit breakers, and 429 failover."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Literal

from app.config import (
    DEFAULT_TIER_PROVIDER_ORDER,
    MODEL_CATALOG,
    ModelTier,
    ProviderName,
    settings,
)
from app.providers.base import ProviderError, ProviderRequest, ProviderResponse, RateLimitError
from app.providers.registry import ProviderRegistry
from app.router.budget import WorkflowBudgetTracker
from app.router.circuit_breaker import CircuitBreakerRegistry, compute_backoff_ms
from app.router.classifier import ComplexityClassifier, decompose_intake_prompt
from app.schemas import (
    FailoverEvent,
    IntakeEvaluationResponse,
    IntakeWorkflowRequest,
    ProviderHealthStatus,
    RouteRequest,
    StepExecutionResult,
    WorkflowStepInput,
)
from app.telemetry.tracer import TelemetryCollector, generate_span_id, generate_trace_id

RoutingPolicy = Literal[
    "tiered_finops",
    "all_frontier",
    "bedrock_only",
    "vertex_only",
    "openai_only",
]


class FinOpsModelRouter:
    """Core multi-provider router balancing cost, accuracy, p95 latency, and 429 resilience."""

    def __init__(
        self,
        registry: ProviderRegistry | None = None,
        telemetry: TelemetryCollector | None = None,
        classifier: ComplexityClassifier | None = None,
        circuit_breakers: CircuitBreakerRegistry | None = None,
    ) -> None:
        self.registry = registry or ProviderRegistry()
        self.telemetry = telemetry or TelemetryCollector()
        self.classifier = classifier or ComplexityClassifier()
        self.circuit_breakers = circuit_breakers or CircuitBreakerRegistry()

    def _resolve_provider_candidates(
        self,
        tier: ModelTier,
        policy: RoutingPolicy,
        preferred_provider: ProviderName | None = None,
    ) -> list[ProviderName]:
        if policy == "bedrock_only":
            return [ProviderName.BEDROCK]
        if policy == "vertex_only":
            return [ProviderName.VERTEX]
        if policy == "openai_only":
            return [ProviderName.OPENAI]

        base_order = list(DEFAULT_TIER_PROVIDER_ORDER[tier])
        if preferred_provider and preferred_provider in base_order:
            base_order.remove(preferred_provider)
            base_order.insert(0, preferred_provider)
        return base_order

    async def execute_step(
        self,
        step: WorkflowStepInput,
        *,
        workflow_id: str,
        trace_id: str | None = None,
        routing_policy: RoutingPolicy = "tiered_finops",
        preferred_provider: ProviderName | None = None,
        budget_tracker: WorkflowBudgetTracker | None = None,
        record_telemetry: bool = True,
    ) -> StepExecutionResult:
        effective_trace_id = trace_id or generate_trace_id()
        span_id = generate_span_id()
        started_at = datetime.now(timezone.utc)

        classification = self.classifier.classify(step.prompt, category_hint=step.category_hint)

        # Policy determines requested tier
        if routing_policy == "all_frontier":
            requested_tier = ModelTier.FRONTIER
        else:
            requested_tier = classification.recommended_tier

        candidates = self._resolve_provider_candidates(
            requested_tier, routing_policy, preferred_provider=preferred_provider
        )

        # Budget enforcement (strict raise or graceful downgrade)
        downgraded = False
        effective_tier = requested_tier
        if budget_tracker is not None:
            decision = budget_tracker.evaluate_step(
                prompt=step.prompt,
                expected_output_tokens=step.expected_output_tokens,
                requested_tier=requested_tier,
                primary_provider=candidates[0],
                cheapest_fast_provider=(
                    candidates[0]
                    if routing_policy in {"bedrock_only", "vertex_only", "openai_only"}
                    else ProviderName.VERTEX
                ),
            )
            effective_tier = decision.allowed_tier
            downgraded = decision.downgraded
            if downgraded:
                candidates = self._resolve_provider_candidates(
                    effective_tier, routing_policy, preferred_provider=preferred_provider
                )

        provider_request = ProviderRequest(
            prompt=step.prompt,
            tier=effective_tier,
            category=classification.category,
            complexity_band=classification.complexity_band,
            expected_output_tokens=step.expected_output_tokens,
            workflow_id=workflow_id,
            step_id=step.step_id,
            ground_truth_keywords=step.ground_truth_keywords,
        )

        response, failover_events, failover_overhead_ms = await self._invoke_with_failover(
            provider_request, candidates
        )

        total_latency_ms = round(response.latency_ms + failover_overhead_ms, 2)
        total_tokens = response.prompt_tokens + response.completion_tokens

        # Baseline frontier comparison (AWS Bedrock Claude 3.7 Sonnet frontier anchor)
        baseline_spec = MODEL_CATALOG[(ProviderName.BEDROCK, ModelTier.FRONTIER)]
        baseline_cost_usd = round(
            baseline_spec.estimate_cost_usd(response.prompt_tokens, response.completion_tokens), 8
        )
        savings_usd = round(max(0.0, baseline_cost_usd - response.cost_usd), 8)

        if budget_tracker is not None:
            budget_tracker.commit(response.cost_usd, total_tokens)

        ended_at = datetime.now(timezone.utc)
        if record_telemetry:
            span = self.telemetry.record_span(
                trace_id=effective_trace_id,
                span_id=span_id,
                name=step.name,
                workflow_id=workflow_id,
                provider=response.provider,
                model_id=response.model_id,
                route_tier=effective_tier,
                category=classification.category,
                complexity_score=classification.complexity_score,
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
                cost_usd=response.cost_usd,
                baseline_cost_usd=baseline_cost_usd,
                latency_ms=total_latency_ms,
                failover_events=failover_events,
                attributes={
                    "finops.routing_policy": routing_policy,
                    "finops.downgraded_for_budget": downgraded,
                    "finops.quality_score": response.quality_score,
                },
                started_at=started_at,
                ended_at=ended_at,
            )
            if self.telemetry.langfuse_enabled:
                await self.telemetry.export_to_langfuse_if_configured(span)

        return StepExecutionResult(
            step_id=step.step_id,
            step_name=step.name,
            classification=classification,
            provider=response.provider,
            model_id=response.model_id,
            model_display_name=response.model_display_name,
            tier_requested=requested_tier,
            tier_executed=effective_tier,
            downgraded_for_budget=downgraded,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            total_tokens=total_tokens,
            cost_usd=response.cost_usd,
            baseline_frontier_cost_usd=baseline_cost_usd,
            savings_usd=savings_usd,
            latency_ms=total_latency_ms,
            quality_score=response.quality_score,
            output_text=response.output_text,
            failover_events=failover_events,
            trace_id=effective_trace_id,
            span_id=span_id,
            simulated=response.simulated,
        )

    async def _invoke_with_failover(
        self,
        request: ProviderRequest,
        candidates: list[ProviderName],
    ) -> tuple[ProviderResponse, list[FailoverEvent], float]:
        failover_events: list[FailoverEvent] = []
        accumulated_backoff_ms = 0.0
        last_error: Exception | None = None

        # Order candidates: healthy circuits first, open circuits skipped unless all open
        healthy = [p for p in candidates if self.circuit_breakers.can_attempt(p)]

        if healthy:
            primary_healthy = healthy[0]
            primary_idx = candidates.index(primary_healthy)
            # Only emit a fast-fail circuit-open event for higher-priority providers bypassed ahead of healthy[0]
            for skipped in candidates[:primary_idx]:
                failover_events.append(
                    FailoverEvent(
                        from_provider=skipped,
                        to_provider=primary_healthy,
                        status_code=503,
                        reason=f"Circuit breaker OPEN on {skipped.value}; fast-failing to {primary_healthy.value}",
                        backoff_ms=0.0,
                        attempt=0,
                        circuit_opened=True,
                    )
                )

        ordered_to_try = healthy if healthy else candidates

        for idx, provider_name in enumerate(ordered_to_try):
            provider = self.registry.get(provider_name)
            next_provider = ordered_to_try[idx + 1] if idx + 1 < len(ordered_to_try) else None

            for attempt in range(1, settings.max_retries_per_provider + 1):
                try:
                    resp = await provider.invoke(request)
                    self.circuit_breakers.record_success(provider_name)
                    return resp, failover_events, accumulated_backoff_ms
                except RateLimitError as exc:
                    last_error = exc
                    tripped = self.circuit_breakers.record_failure(provider_name)
                    backoff_ms = compute_backoff_ms(attempt)
                    accumulated_backoff_ms += backoff_ms

                    will_failover = tripped or attempt >= settings.max_retries_per_provider
                    failover_events.append(
                        FailoverEvent(
                            from_provider=provider_name,
                            to_provider=next_provider if will_failover else provider_name,
                            status_code=exc.status_code,
                            reason=exc.message,
                            backoff_ms=backoff_ms,
                            attempt=attempt,
                            circuit_opened=tripped,
                        )
                    )
                    if settings.simulation_sleep:
                        await asyncio.sleep(min(backoff_ms / 1000.0, 0.05))
                    if will_failover:
                        break
                except ProviderError as exc:
                    last_error = exc
                    tripped = self.circuit_breakers.record_failure(provider_name)
                    backoff_ms = compute_backoff_ms(attempt)
                    accumulated_backoff_ms += backoff_ms
                    failover_events.append(
                        FailoverEvent(
                            from_provider=provider_name,
                            to_provider=next_provider,
                            status_code=exc.status_code,
                            reason=exc.message,
                            backoff_ms=backoff_ms,
                            attempt=attempt,
                            circuit_opened=tripped,
                        )
                    )
                    break

        assert last_error is not None
        raise last_error

    async def route_single(self, req: RouteRequest) -> StepExecutionResult:
        if req.inject_429_provider and req.inject_429_count > 0:
            self.registry.inject_429_burst(req.inject_429_provider, req.inject_429_count)

        tracker = WorkflowBudgetTracker(
            budget_usd=req.budget_usd,
            max_tokens=req.max_tokens,
            mode=req.budget_mode,
        )
        step = WorkflowStepInput(
            step_id="step-1",
            name=req.step_name,
            prompt=req.prompt,
            category_hint=req.category_hint,
        )
        return await self.execute_step(
            step,
            workflow_id=req.workflow_id,
            routing_policy=req.routing_policy,
            preferred_provider=req.preferred_provider,
            budget_tracker=tracker,
        )

    async def evaluate_intake(self, req: IntakeWorkflowRequest) -> IntakeEvaluationResponse:
        if req.inject_429_provider and req.inject_429_count > 0:
            self.registry.inject_429_burst(req.inject_429_provider, req.inject_429_count)

        workflow_id = f"intake-{generate_span_id()[:8]}"
        trace_id = generate_trace_id()
        steps = req.steps or decompose_intake_prompt(req.use_case_name, req.prompt)

        tracker = WorkflowBudgetTracker(
            budget_usd=req.budget_usd,
            max_tokens=req.max_tokens,
            mode=req.budget_mode,
        )

        step_results: list[StepExecutionResult] = []
        for step in steps:
            result = await self.execute_step(
                step,
                workflow_id=workflow_id,
                trace_id=trace_id,
                routing_policy=req.routing_policy,
                budget_tracker=tracker,
            )
            step_results.append(result)

        total_prompt = sum(s.prompt_tokens for s in step_results)
        total_completion = sum(s.completion_tokens for s in step_results)
        total_tokens = total_prompt + total_completion
        total_cost = round(sum(s.cost_usd for s in step_results), 8)
        baseline_cost = round(sum(s.baseline_frontier_cost_usd for s in step_results), 8)
        savings_usd = round(max(0.0, baseline_cost - total_cost), 8)
        savings_pct = round((savings_usd / baseline_cost) * 100.0, 2) if baseline_cost > 0 else 0.0

        total_latency = round(sum(s.latency_ms for s in step_results), 2)
        frontier_spec = MODEL_CATALOG[(ProviderName.BEDROCK, ModelTier.FRONTIER)]
        baseline_latency = round(
            sum(
                frontier_spec.p50_latency_ms + (s.completion_tokens / 100.0) * 48.0
                for s in step_results
            ),
            2,
        )
        latency_reduction_pct = (
            round(((baseline_latency - total_latency) / baseline_latency) * 100.0, 2)
            if baseline_latency > 0
            else 0.0
        )

        avg_quality = round(
            sum(s.quality_score for s in step_results) / max(1, len(step_results)), 4
        )
        failover_count = sum(len(s.failover_events) for s in step_results)
        downgrade_count = sum(1 for s in step_results if s.downgraded_for_budget)

        budget_util_pct = round((total_cost / req.budget_usd) * 100.0, 2) if req.budget_usd > 0 else 0.0
        projected_monthly_cost = round(total_cost * req.monthly_volume, 2)
        projected_monthly_savings = round(savings_usd * req.monthly_volume, 2)

        if budget_util_pct <= 85.0 and avg_quality >= 0.90 and downgrade_count == 0:
            verdict = "APPROVED_FOR_PROD"
        elif budget_util_pct <= 100.0 and avg_quality >= 0.85:
            verdict = "APPROVED_WITH_GUARDRAILS"
        else:
            verdict = "REVIEW_BUDGET"

        return IntakeEvaluationResponse(
            workflow_id=workflow_id,
            trace_id=trace_id,
            use_case_name=req.use_case_name,
            business_unit=req.business_unit,
            routing_policy=req.routing_policy,
            feasibility_verdict=verdict,  # type: ignore[arg-type]
            step_results=step_results,
            total_prompt_tokens=total_prompt,
            total_completion_tokens=total_completion,
            total_tokens=total_tokens,
            total_cost_usd=total_cost,
            baseline_frontier_cost_usd=baseline_cost,
            cost_savings_usd=savings_usd,
            cost_savings_pct=savings_pct,
            total_latency_ms=total_latency,
            baseline_frontier_latency_ms=baseline_latency,
            latency_reduction_pct=latency_reduction_pct,
            avg_quality_score=avg_quality,
            projected_monthly_cost_usd=projected_monthly_cost,
            projected_monthly_savings_usd=projected_monthly_savings,
            budget_usd=req.budget_usd,
            budget_utilization_pct=budget_util_pct,
            failover_count=failover_count,
            downgrade_count=downgrade_count,
        )

    def get_provider_statuses(self) -> list[ProviderHealthStatus]:
        statuses: list[ProviderHealthStatus] = []
        for provider in self.registry.all_providers():
            circuit = self.circuit_breakers.get_state(provider.provider_name)
            statuses.append(
                ProviderHealthStatus(
                    provider=provider.provider_name,
                    mode="live" if provider.is_live_configured else "simulation",
                    circuit_state=circuit.state,
                    recent_failures=circuit.consecutive_failures,
                    total_requests=provider.total_requests,
                    total_429_errors=provider.total_429_errors,
                    models=self.registry.model_summary(provider.provider_name),
                    last_error=provider.last_error,
                )
            )
        return statuses
