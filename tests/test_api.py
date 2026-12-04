"""Integration tests for FastAPI REST endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_and_provider_status_endpoints(api_client: TestClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert set(body["providers"]) == {"bedrock", "vertex", "openai"}

    status_resp = api_client.get("/api/v1/providers/status")
    assert status_resp.status_code == 200
    providers = status_resp.json()
    assert len(providers) == 3
    assert all(p["circuit_state"] == "closed" for p in providers)


def test_route_endpoint_and_budget_402_error(api_client: TestClient) -> None:
    ok_resp = api_client.post(
        "/api/v1/route",
        json={
            "workflow_id": "wf-api-test",
            "step_name": "Invoice Extraction",
            "prompt": "Extract vendor name, invoice ID, due date, and line items into JSON.",
            "budget_usd": 0.02,
            "routing_policy": "tiered_finops",
        },
    )
    assert ok_resp.status_code == 200
    data = ok_resp.json()
    assert data["tier_executed"] == "fast"
    assert data["cost_usd"] < data["baseline_frontier_cost_usd"]

    # Strict tiny budget should return HTTP 402 Payment Required / Budget Exceeded
    over_budget = api_client.post(
        "/api/v1/route",
        json={
            "workflow_id": "wf-api-budget-fail",
            "step_name": "Policy Synthesis",
            "prompt": "Synthesize multi-jurisdiction GDPR and SOX 404 regulatory controls and remediation plan.",
            "category_hint": "policy_synthesis",
            "budget_usd": 0.0001,
            "budget_mode": "strict",
        },
    )
    assert over_budget.status_code == 402
    assert over_budget.json()["detail"]["error"] == "budget_exceeded"


def test_intake_evaluate_with_429_burst_and_trace_retrieval(api_client: TestClient) -> None:
    resp = api_client.post(
        "/api/v1/intake/evaluate",
        json={
            "use_case_name": "Automated Vendor Compliance Review",
            "business_unit": "Legal & Procurement",
            "prompt": (
                "Ingest third-party vendor SOC2 reports, extract key audit controls, triage risk tier, "
                "synthesize GDPR DPA remediation requirements, and format JSON audit payload."
            ),
            "budget_usd": 0.03,
            "budget_mode": "downgrade",
            "routing_policy": "tiered_finops",
            "inject_429_provider": "bedrock",
            "inject_429_count": 3,
            "monthly_volume": 40_000,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["step_results"]) == 4
    assert body["failover_count"] >= 1
    assert body["cost_savings_pct"] >= 45.0
    assert body["projected_monthly_savings_usd"] > 0

    traces_resp = api_client.get(f"/api/v1/traces?workflow_id={body['workflow_id']}")
    assert traces_resp.status_code == 200
    traces_data = traces_resp.json()
    assert len(traces_data["spans"]) == 4

    reset_resp = api_client.post("/api/v1/providers/reset")
    assert reset_resp.status_code == 200


def test_benchmarks_latest_and_svg_endpoints(api_client: TestClient) -> None:
    bench = api_client.get("/api/v1/benchmarks/latest")
    assert bench.status_code == 200
    data = bench.json()
    assert data["dataset_size"] == 50
    assert len(data["strategies"]) == 5

    svg = api_client.get("/api/v1/benchmarks/chart.svg")
    assert svg.status_code == 200
    assert "image/svg+xml" in svg.headers["content-type"]
    assert "<svg" in svg.text
