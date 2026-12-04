"""Shared pytest fixtures for FinOps router, provider registry, and FastAPI test client."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app, state
from app.providers.registry import ProviderRegistry
from app.router.circuit_breaker import CircuitBreakerRegistry
from app.router.classifier import ComplexityClassifier
from app.router.finops_router import FinOpsModelRouter
from app.telemetry.tracer import TelemetryCollector


@pytest.fixture()
def fresh_router() -> FinOpsModelRouter:
    return FinOpsModelRouter(
        registry=ProviderRegistry(),
        telemetry=TelemetryCollector(max_spans=200),
        classifier=ComplexityClassifier(),
        circuit_breakers=CircuitBreakerRegistry(failure_threshold=2, recovery_seconds=30.0),
    )


@pytest.fixture()
def api_client() -> TestClient:
    state.registry.clear_faults()
    state.circuit_breakers.reset()
    state.telemetry.clear()
    with TestClient(app) as client:
        yield client
