"""CLI entrypoint for running the 50-task Enterprise Workflow Feasibility Benchmark."""

from __future__ import annotations

import asyncio

from app.eval.benchmark import FeasibilityBenchmarkRunner


async def _main() -> None:
    runner = FeasibilityBenchmarkRunner()
    report = await runner.run(save_artifacts=True)

    print("=" * 92)
    print(f"FinOps Multi-Provider Benchmark — {report.dataset_name}")
    print(f"Tasks: {report.dataset_size} | Steps/Strategy: {report.total_steps_per_strategy}")
    print("=" * 92)
    header = (
        f"{'Strategy':<38} | {'$/1k WF':>8} | {'Accuracy':>8} | "
        f"{'p50 ms':>8} | {'p95 ms':>8} | {'Fast %':>7} | {'Pareto':>6}"
    )
    print(header)
    print("-" * 92)
    for s in report.strategies:
        pareto_flag = "YES" if s.pareto_optimal else "no"
        print(
            f"{s.label:<38} | ${s.cost_per_1k_workflows_usd:>7.2f} | "
            f"{s.avg_accuracy * 100:>7.2f}% | {s.p50_latency_ms:>8.1f} | "
            f"{s.p95_latency_ms:>8.1f} | {s.fast_tier_share_pct:>6.1f}% | {pareto_flag:>6}"
        )
    print("-" * 92)
    h = report.headline_comparison
    print(
        f"Headline Tiered FinOps vs All-Frontier: "
        f"Cost Reduction = {h['cost_reduction_pct']:.2f}% | "
        f"p95 Latency Reduction = {h['p95_latency_reduction_pct']:.2f}% | "
        f"Accuracy Delta = {h['accuracy_delta_pct']:+.2f} pp"
    )
    b = report.burst_failover_test
    print(
        f"429 Burst Failover ({b.injected_provider.value}): "
        f"Recovered {b.recovered_steps}/{b.steps_tested} steps ({b.recovery_rate_pct:.1f}%) | "
        f"Circuit Trips = {b.circuit_breaks_triggered} | "
        f"Failover Events = {b.failover_events_triggered} | "
        f"Fallbacks = {b.fallback_providers_used}"
    )
    print("Artifacts written: reports/pareto_report.json, reports/pareto_chart.svg")


if __name__ == "__main__":
    asyncio.run(_main())
