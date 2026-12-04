"""FastAPI application for the Multi-Provider FinOps Model Router & Intake Sandbox."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from app import __version__
from app.config import resolve_repo_root, settings
from app.eval.benchmark import FeasibilityBenchmarkRunner, render_pareto_svg
from app.eval.dataset_gen import ensure_dataset
from app.providers.base import ProviderError
from app.providers.registry import ProviderRegistry
from app.router.budget import BudgetExceededError
from app.router.circuit_breaker import CircuitBreakerRegistry
from app.router.classifier import ComplexityClassifier
from app.router.finops_router import FinOpsModelRouter
from app.schemas import (
    IntakeEvaluationResponse,
    IntakeWorkflowRequest,
    ParetoBenchmarkReport,
    ProviderHealthStatus,
    RouteRequest,
    StepExecutionResult,
)
from app.telemetry.tracer import TelemetryCollector


class AppState:
    def __init__(self) -> None:
        self.registry = ProviderRegistry()
        self.telemetry = TelemetryCollector()
        self.classifier = ComplexityClassifier()
        self.circuit_breakers = CircuitBreakerRegistry()
        self.router = FinOpsModelRouter(
            registry=self.registry,
            telemetry=self.telemetry,
            classifier=self.classifier,
            circuit_breakers=self.circuit_breakers,
        )
        self.benchmark_runner = FeasibilityBenchmarkRunner()
        self.latest_report: ParetoBenchmarkReport | None = None


state = AppState()


def _load_cached_report() -> ParetoBenchmarkReport | None:
    report_file = resolve_repo_root() / "reports" / "pareto_report.json"
    if report_file.exists():
        data = json.loads(report_file.read_text(encoding="utf-8"))
        return ParetoBenchmarkReport.model_validate(data)
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dataset()
    cached = _load_cached_report()
    if cached is not None:
        state.latest_report = cached
    yield


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "Multi-Provider FinOps Model Router (AWS Bedrock, Google Vertex AI, OpenAI/vLLM) "
        "with tiered complexity routing, hard USD/token budget caps, 429 circuit-breaker "
        "failover, OpenTelemetry tracing, and 50-task Pareto benchmarking."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "simulation_mode": settings.simulation_mode,
        "langfuse_enabled": state.telemetry.langfuse_enabled,
        "providers": [p.provider_name.value for p in state.registry.all_providers()],
    }


@app.post("/api/v1/route", response_model=StepExecutionResult)
async def route_step(request: RouteRequest) -> StepExecutionResult:
    try:
        return await state.router.route_single(request)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "budget_exceeded",
                "message": str(exc),
                "spent_usd": exc.spent_usd,
                "budget_usd": exc.budget_usd,
                "spent_tokens": exc.spent_tokens,
                "max_tokens": exc.max_tokens,
            },
        ) from exc
    except ProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "all_providers_failed",
                "provider": exc.provider.value,
                "status_code": exc.status_code,
                "message": exc.message,
            },
        ) from exc


@app.post("/api/v1/intake/evaluate", response_model=IntakeEvaluationResponse)
async def evaluate_intake(request: IntakeWorkflowRequest) -> IntakeEvaluationResponse:
    try:
        return await state.router.evaluate_intake(request)
    except BudgetExceededError as exc:
        raise HTTPException(
            status_code=402,
            detail={
                "error": "budget_exceeded",
                "message": str(exc),
                "spent_usd": exc.spent_usd,
                "budget_usd": exc.budget_usd,
                "spent_tokens": exc.spent_tokens,
                "max_tokens": exc.max_tokens,
            },
        ) from exc
    except ProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "all_providers_failed",
                "provider": exc.provider.value,
                "status_code": exc.status_code,
                "message": exc.message,
            },
        ) from exc


@app.get("/api/v1/benchmarks/latest", response_model=ParetoBenchmarkReport)
async def get_latest_benchmark(refresh: bool = Query(default=False)) -> ParetoBenchmarkReport:
    if not refresh:
        if state.latest_report is not None:
            return state.latest_report
        cached = _load_cached_report()
        if cached is not None:
            state.latest_report = cached
            return cached

    report = await state.benchmark_runner.run(save_artifacts=True)
    state.latest_report = report
    return report


@app.get("/api/v1/benchmarks/chart.svg")
async def get_benchmark_chart_svg() -> Response:
    report = await get_latest_benchmark(refresh=False)
    svg = render_pareto_svg(report)
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/api/v1/traces")
async def get_traces(
    limit: int = Query(default=40, ge=1, le=200),
    workflow_id: str | None = Query(default=None),
) -> dict[str, Any]:
    spans = state.telemetry.list_spans(limit=limit, workflow_id=workflow_id)
    return {
        "summary": state.telemetry.summary_stats(),
        "spans": [s.model_dump(mode="json") for s in spans],
    }


@app.get("/api/v1/providers/status", response_model=list[ProviderHealthStatus])
async def get_providers_status() -> list[ProviderHealthStatus]:
    return state.router.get_provider_statuses()


@app.post("/api/v1/providers/reset")
async def reset_providers() -> dict[str, str]:
    state.registry.clear_faults()
    state.circuit_breakers.reset()
    return {"status": "reset", "message": "Cleared injected faults and closed all circuit breakers"}
