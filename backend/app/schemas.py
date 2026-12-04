"""Pydantic v2 schemas for API requests, responses, telemetry, and benchmarks."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import ModelTier, ProviderName, StepCategory


class WorkflowStepInput(BaseModel):
    step_id: str = Field(..., description="Unique step identifier within the workflow")
    name: str = Field(..., description="Human-readable step name")
    prompt: str = Field(..., min_length=3, description="Prompt text for this workflow step")
    category_hint: StepCategory | None = Field(
        default=None, description="Optional explicit step category hint"
    )
    expected_output_tokens: int = Field(default=320, ge=16, le=8192)
    ground_truth_keywords: list[str] = Field(default_factory=list)


class ClassificationResult(BaseModel):
    category: StepCategory
    complexity_score: float = Field(..., ge=0.0, le=1.0)
    complexity_band: Literal["low", "medium", "high"]
    recommended_tier: ModelTier
    signals: list[str] = Field(default_factory=list)


class FailoverEvent(BaseModel):
    from_provider: ProviderName
    to_provider: ProviderName | None = None
    status_code: int
    reason: str
    backoff_ms: float
    attempt: int
    circuit_opened: bool = False


class RouteRequest(BaseModel):
    workflow_id: str = Field(default="wf-adhoc")
    step_name: str = Field(default="single-step")
    prompt: str = Field(..., min_length=3)
    category_hint: StepCategory | None = None
    routing_policy: Literal[
        "tiered_finops",
        "all_frontier",
        "bedrock_only",
        "vertex_only",
        "openai_only",
    ] = "tiered_finops"
    preferred_provider: ProviderName | None = None
    budget_usd: float = Field(default=0.05, gt=0.0)
    max_tokens: int = Field(default=16_000, ge=100)
    budget_mode: Literal["strict", "downgrade"] = "downgrade"
    inject_429_provider: ProviderName | None = None
    inject_429_count: int = Field(default=0, ge=0, le=10)


class StepExecutionResult(BaseModel):
    step_id: str
    step_name: str
    classification: ClassificationResult
    provider: ProviderName
    model_id: str
    model_display_name: str
    tier_requested: ModelTier
    tier_executed: ModelTier
    downgraded_for_budget: bool = False
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    baseline_frontier_cost_usd: float
    savings_usd: float
    latency_ms: float
    quality_score: float
    output_text: str
    failover_events: list[FailoverEvent] = Field(default_factory=list)
    trace_id: str
    span_id: str
    simulated: bool = True


class IntakeWorkflowRequest(BaseModel):
    use_case_name: str = Field(..., min_length=2, max_length=160)
    business_unit: str = Field(default="Enterprise Operations")
    prompt: str = Field(..., min_length=10, description="Primary enterprise workflow prompt or brief")
    steps: list[WorkflowStepInput] | None = Field(
        default=None,
        description="Optional explicit multi-step breakdown; if omitted, auto-decomposed into enterprise steps",
    )
    budget_usd: float = Field(default=0.025, gt=0.0)
    max_tokens: int = Field(default=20_000, ge=256)
    budget_mode: Literal["strict", "downgrade"] = "downgrade"
    routing_policy: Literal[
        "tiered_finops",
        "all_frontier",
        "bedrock_only",
        "vertex_only",
        "openai_only",
    ] = "tiered_finops"
    inject_429_provider: ProviderName | None = None
    inject_429_count: int = Field(default=0, ge=0, le=10)
    monthly_volume: int = Field(default=50_000, ge=100, le=50_000_000)


class IntakeEvaluationResponse(BaseModel):
    workflow_id: str
    trace_id: str
    use_case_name: str
    business_unit: str
    routing_policy: str
    feasibility_verdict: Literal["APPROVED_FOR_PROD", "APPROVED_WITH_GUARDRAILS", "REVIEW_BUDGET"]
    step_results: list[StepExecutionResult]
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_cost_usd: float
    baseline_frontier_cost_usd: float
    cost_savings_usd: float
    cost_savings_pct: float
    total_latency_ms: float
    baseline_frontier_latency_ms: float
    latency_reduction_pct: float
    avg_quality_score: float
    projected_monthly_cost_usd: float
    projected_monthly_savings_usd: float
    budget_usd: float
    budget_utilization_pct: float
    failover_count: int
    downgrade_count: int
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TraceSpan(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    name: str
    workflow_id: str
    provider: ProviderName
    model_id: str
    route_tier: ModelTier
    category: StepCategory
    complexity_score: float
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    baseline_cost_usd: float
    latency_ms: float
    status: Literal["OK", "ERROR", "FAILOVER_RECOVERED"]
    failover_events: list[FailoverEvent] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    ended_at: datetime


class ProviderHealthStatus(BaseModel):
    provider: ProviderName
    mode: Literal["live", "simulation"]
    circuit_state: Literal["closed", "open", "half_open"]
    recent_failures: int
    total_requests: int
    total_429_errors: int
    models: dict[str, str]
    last_error: str | None = None


class StrategyBenchmarkMetrics(BaseModel):
    strategy: str
    label: str
    tasks_evaluated: int
    steps_evaluated: int
    total_cost_usd: float
    avg_cost_per_task_usd: float
    cost_per_1k_workflows_usd: float
    avg_accuracy: float
    p50_latency_ms: float
    p95_latency_ms: float
    avg_step_latency_ms: float
    fast_tier_share_pct: float
    frontier_tier_share_pct: float
    failover_events: int
    success_rate_pct: float
    pareto_optimal: bool = False


class BurstFailoverSummary(BaseModel):
    injected_provider: ProviderName
    burst_429_injected: int
    tasks_tested: int
    steps_tested: int
    failover_events_triggered: int
    circuit_breaks_triggered: int
    recovered_steps: int
    recovery_rate_pct: float
    fallback_providers_used: dict[str, int]
    p95_latency_during_burst_ms: float


class ParetoBenchmarkReport(BaseModel):
    generated_at: datetime
    dataset_name: str
    dataset_size: int
    total_steps_per_strategy: int
    strategies: list[StrategyBenchmarkMetrics]
    headline_comparison: dict[str, float]
    burst_failover_test: BurstFailoverSummary
    chart_svg_path: str
