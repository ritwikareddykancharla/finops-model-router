"""Tests for the 50-task Enterprise Feasibility Benchmark & Pareto SVG Reporter."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.eval.benchmark import FeasibilityBenchmarkRunner
from app.eval.dataset_gen import load_dataset


def test_dataset_has_50_realistic_enterprise_tasks() -> None:
    dataset = load_dataset()
    assert dataset["task_count"] == 50
    assert len(dataset["tasks"]) == 50
    assert dataset["total_steps"] >= 150
    domains = {t["domain"] for t in dataset["tasks"]}
    assert len(domains) == 10


@pytest.mark.asyncio
async def test_50_task_pareto_benchmark_and_regression_gates(tmp_path: Path) -> None:
    runner = FeasibilityBenchmarkRunner(reports_dir=tmp_path)
    report = await runner.run(save_artifacts=True)

    assert report.dataset_size == 50
    assert len(report.strategies) == 5

    # Verify JSON and SVG artifacts were written
    json_artifact = tmp_path / "pareto_report.json"
    svg_artifact = tmp_path / "pareto_chart.svg"
    assert json_artifact.exists()
    assert svg_artifact.exists()
    svg_content = svg_artifact.read_text(encoding="utf-8")
    assert "<svg" in svg_content
    assert "Tiered FinOps" in svg_content

    # Quantitative FinOps regression gates
    headline = report.headline_comparison
    assert headline["cost_reduction_pct"] >= 50.0
    assert headline["p95_latency_reduction_pct"] >= 35.0
    assert headline["accuracy_delta_pct"] >= -2.5
    assert headline["failover_recovery_pct"] == 100.0

    # Tiered FinOps strategy must be Pareto-optimal
    tiered = next(s for s in report.strategies if s.strategy == "tiered_finops")
    assert tiered.pareto_optimal is True
    assert report.burst_failover_test.circuit_breaks_triggered >= 1
    assert report.burst_failover_test.recovery_rate_pct == 100.0
