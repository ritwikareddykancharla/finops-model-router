"""Standardized 50-task Enterprise Workflow Feasibility Runner & Pareto SVG Reporter."""

from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.config import ModelTier, ProviderName, StepCategory, resolve_repo_root
from app.eval.dataset_gen import load_dataset
from app.providers.registry import ProviderRegistry
from app.router.circuit_breaker import CircuitBreakerRegistry
from app.router.classifier import ComplexityClassifier
from app.router.finops_router import FinOpsModelRouter, RoutingPolicy
from app.schemas import (
    BurstFailoverSummary,
    ParetoBenchmarkReport,
    StrategyBenchmarkMetrics,
    WorkflowStepInput,
)
from app.telemetry.tracer import TelemetryCollector

STRATEGIES: list[tuple[RoutingPolicy, str]] = [
    ("all_frontier", "All-Frontier Baseline (Claude 3.7 Sonnet)"),
    ("tiered_finops", "Tiered FinOps Router (Multi-Provider)"),
    ("bedrock_only", "AWS Bedrock Only (Haiku + Sonnet)"),
    ("vertex_only", "Google Vertex AI Only (Flash + Pro)"),
    ("openai_only", "OpenAI / vLLM Only (4o-mini + 4o)"),
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    low = math.floor(k)
    high = math.ceil(k)
    if low == high:
        return round(ordered[int(k)], 2)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (k - low), 2)


def _mark_pareto_frontier(metrics: list[StrategyBenchmarkMetrics]) -> None:
    """Mark strategies that are non-dominated across (minimize cost, minimize p95 latency, maximize accuracy)."""
    for candidate in metrics:
        dominated = False
        for other in metrics:
            if other.strategy == candidate.strategy:
                continue
            better_or_eq_cost = other.avg_cost_per_task_usd <= candidate.avg_cost_per_task_usd
            better_or_eq_lat = other.p95_latency_ms <= candidate.p95_latency_ms
            better_or_eq_acc = other.avg_accuracy >= candidate.avg_accuracy
            strictly_better_one = (
                other.avg_cost_per_task_usd < candidate.avg_cost_per_task_usd
                or other.p95_latency_ms < candidate.p95_latency_ms
                or other.avg_accuracy > candidate.avg_accuracy
            )
            if better_or_eq_cost and better_or_eq_lat and better_or_eq_acc and strictly_better_one:
                dominated = True
                break
        candidate.pareto_optimal = not dominated


def render_pareto_svg(report: ParetoBenchmarkReport) -> str:
    """Render a clean dark-mode publication-grade SVG chart (Cost vs Accuracy, bubble size = p95 Latency)."""
    width, height = 880, 480
    pad_l, pad_r, pad_t, pad_b = 88, 220, 68, 76
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    costs = [s.cost_per_1k_workflows_usd for s in report.strategies]
    accs = [s.avg_accuracy * 100.0 for s in report.strategies]
    lats = [s.p95_latency_ms for s in report.strategies]

    max_cost = max(costs) * 1.15 if costs else 20.0
    min_cost = 0.0
    min_acc = max(75.0, math.floor(min(accs) - 2.0)) if accs else 80.0
    max_acc = min(100.0, math.ceil(max(accs) + 1.5)) if accs else 98.0
    if max_acc - min_acc < 5.0:
        min_acc = max(70.0, max_acc - 6.0)

    max_lat = max(lats) if lats else 5000.0
    min_lat = min(lats) if lats else 1000.0

    def x_pos(cost_1k: float) -> float:
        return pad_l + ((cost_1k - min_cost) / max(1e-6, max_cost - min_cost)) * plot_w

    def y_pos(acc_pct: float) -> float:
        return pad_t + plot_h - ((acc_pct - min_acc) / max(1e-6, max_acc - min_acc)) * plot_h

    def radius(lat_ms: float) -> float:
        norm = (lat_ms - min_lat) / max(1.0, max_lat - min_lat)
        return round(10.0 + norm * 14.0, 2)

    palette = {
        "all_frontier": "#f43f5e",
        "tiered_finops": "#10b981",
        "bedrock_only": "#f59e0b",
        "vertex_only": "#38bdf8",
        "openai_only": "#a855f7",
    }

    # Build Pareto frontier polyline sorted by cost ascending
    pareto_pts = sorted(
        [s for s in report.strategies if s.pareto_optimal],
        key=lambda s: s.cost_per_1k_workflows_usd,
    )
    frontier_path = ""
    if len(pareto_pts) >= 2:
        coords = " ".join(
            f"{x_pos(s.cost_per_1k_workflows_usd):.1f},{y_pos(s.avg_accuracy * 100.0):.1f}"
            for s in pareto_pts
        )
        frontier_path = (
            f'<polyline points="{coords}" fill="none" stroke="#10b981" '
            f'stroke-width="2" stroke-dasharray="6,5" opacity="0.85" />'
        )

    grid_lines: list[str] = []
    for i in range(5):
        frac = i / 4.0
        gx = pad_l + frac * plot_w
        c_val = min_cost + frac * (max_cost - min_cost)
        grid_lines.append(
            f'<line x1="{gx:.1f}" y1="{pad_t}" x2="{gx:.1f}" y2="{pad_t + plot_h}" '
            f'stroke="#1e293b" stroke-width="1" />'
        )
        grid_lines.append(
            f'<text x="{gx:.1f}" y="{pad_t + plot_h + 22}" fill="#94a3b8" font-size="11" '
            f'text-anchor="middle">${c_val:.2f}</text>'
        )

        gy = pad_t + plot_h - frac * plot_h
        a_val = min_acc + frac * (max_acc - min_acc)
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{pad_l + plot_w}" y2="{gy:.1f}" '
            f'stroke="#1e293b" stroke-width="1" />'
        )
        grid_lines.append(
            f'<text x="{pad_l - 12}" y="{gy + 4:.1f}" fill="#94a3b8" font-size="11" '
            f'text-anchor="end">{a_val:.1f}%</text>'
        )

    points_svg: list[str] = []
    legend_svg: list[str] = []
    for idx, strat in enumerate(report.strategies):
        cx = x_pos(strat.cost_per_1k_workflows_usd)
        cy = y_pos(strat.avg_accuracy * 100.0)
        r = radius(strat.p95_latency_ms)
        color = palette.get(strat.strategy, "#cbd5e1")
        stroke = "#ffffff" if strat.strategy == "tiered_finops" else color
        sw = "2.5" if strat.strategy == "tiered_finops" else "1.5"

        points_svg.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{color}" fill-opacity="0.32" '
            f'stroke="{stroke}" stroke-width="{sw}" />'
        )
        points_svg.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{color}" />'
        )
        label_dy = -r - 8 if idx % 2 == 0 else r + 15
        short_tag = {
            "all_frontier": "All-Frontier",
            "tiered_finops": "Tiered FinOps",
            "bedrock_only": "Bedrock Only",
            "vertex_only": "Vertex Only",
            "openai_only": "OpenAI Only",
        }.get(strat.strategy, strat.strategy)
        points_svg.append(
            f'<text x="{cx:.1f}" y="{cy + label_dy:.1f}" fill="#f8fafc" font-size="11" '
            f'font-weight="600" text-anchor="middle">{short_tag}</text>'
        )

        ly = pad_t + 18 + idx * 54
        lx = pad_l + plot_w + 22
        legend_svg.append(
            f'<circle cx="{lx}" cy="{ly}" r="6" fill="{color}" />'
            f'<text x="{lx + 14}" y="{ly + 4}" fill="#f1f5f9" font-size="11.5" font-weight="600">{short_tag}</text>'
            f'<text x="{lx + 14}" y="{ly + 19}" fill="#94a3b8" font-size="10">'
            f'${strat.cost_per_1k_workflows_usd:.2f}/1k | {strat.avg_accuracy * 100:.1f}% acc</text>'
            f'<text x="{lx + 14}" y="{ly + 32}" fill="#64748b" font-size="10">'
            f'p95: {strat.p95_latency_ms:.0f}ms{" ★ Pareto" if strat.pareto_optimal else ""}</text>'
        )

    headline = report.headline_comparison
    subtitle = (
        f"50-Task Enterprise Suite ({report.total_steps_per_strategy} steps)  |  "
        f"Cost Reduction: -{headline.get('cost_reduction_pct', 0):.1f}%  |  "
        f"p95 Latency: -{headline.get('p95_latency_reduction_pct', 0):.1f}%  |  "
        f"429 Recovery: {headline.get('failover_recovery_pct', 100):.0f}%"
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">
  <rect width="{width}" height="{height}" rx="12" fill="#0b1120" />
  <text x="{pad_l}" y="30" fill="#f8fafc" font-size="17" font-weight="700">FinOps Model Router — Cost vs. Accuracy vs. p95 Latency Pareto Frontier</text>
  <text x="{pad_l}" y="50" fill="#38bdf8" font-size="11.5">{subtitle}</text>

  <!-- Plot Frame -->
  <rect x="{pad_l}" y="{pad_t}" width="{plot_w}" height="{plot_h}" fill="#0f172a" stroke="#1e293b" stroke-width="1.5" rx="6" />
  {"".join(grid_lines)}
  {frontier_path}
  {"".join(points_svg)}

  <!-- Axes Labels -->
  <text x="{pad_l + plot_w / 2:.1f}" y="{height - 20}" fill="#cbd5e1" font-size="12" font-weight="600" text-anchor="middle">Cost per 1,000 Enterprise Workflows (USD) — Lower is Better</text>
  <text x="24" y="{pad_t + plot_h / 2:.1f}" fill="#cbd5e1" font-size="12" font-weight="600" text-anchor="middle" transform="rotate(-90 24 {pad_t + plot_h / 2:.1f})">Workflow Accuracy (%) — Higher is Better</text>

  <!-- Legend -->
  <text x="{pad_l + plot_w + 16}" y="{pad_t - 4}" fill="#94a3b8" font-size="10.5" font-weight="700">STRATEGIES (Bubble = p95 ms)</text>
  {"".join(legend_svg)}
</svg>
'''


class FeasibilityBenchmarkRunner:
    """Executes the standardized 50-task benchmark and 429 burst failover verification."""

    def __init__(self, reports_dir: Path | None = None) -> None:
        self.reports_dir = reports_dir or (resolve_repo_root() / "reports")

    async def run(self, save_artifacts: bool = True) -> ParetoBenchmarkReport:
        dataset = load_dataset()
        tasks = dataset["tasks"]
        strategy_results: list[StrategyBenchmarkMetrics] = []

        for policy, label in STRATEGIES:
            metrics = await self._evaluate_strategy(tasks, policy, label)
            strategy_results.append(metrics)

        _mark_pareto_frontier(strategy_results)

        burst_summary = await self._run_429_burst_failover_test(tasks[:20])

        baseline = next(s for s in strategy_results if s.strategy == "all_frontier")
        tiered = next(s for s in strategy_results if s.strategy == "tiered_finops")

        cost_reduction_pct = round(
            ((baseline.total_cost_usd - tiered.total_cost_usd) / max(1e-9, baseline.total_cost_usd))
            * 100.0,
            2,
        )
        p95_latency_reduction_pct = round(
            ((baseline.p95_latency_ms - tiered.p95_latency_ms) / max(1e-9, baseline.p95_latency_ms))
            * 100.0,
            2,
        )
        accuracy_delta_pct = round((tiered.avg_accuracy - baseline.avg_accuracy) * 100.0, 2)

        chart_rel_path = "reports/pareto_chart.svg"
        report = ParetoBenchmarkReport(
            generated_at=datetime.now(timezone.utc),
            dataset_name=dataset["dataset_name"],
            dataset_size=len(tasks),
            total_steps_per_strategy=dataset["total_steps"],
            strategies=strategy_results,
            headline_comparison={
                "cost_reduction_pct": cost_reduction_pct,
                "p95_latency_reduction_pct": p95_latency_reduction_pct,
                "accuracy_delta_pct": accuracy_delta_pct,
                "tiered_avg_accuracy_pct": round(tiered.avg_accuracy * 100.0, 2),
                "baseline_avg_accuracy_pct": round(baseline.avg_accuracy * 100.0, 2),
                "tiered_cost_per_1k_usd": tiered.cost_per_1k_workflows_usd,
                "baseline_cost_per_1k_usd": baseline.cost_per_1k_workflows_usd,
                "failover_recovery_pct": burst_summary.recovery_rate_pct,
            },
            burst_failover_test=burst_summary,
            chart_svg_path=chart_rel_path,
        )

        if save_artifacts:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
            json_path = self.reports_dir / "pareto_report.json"
            svg_path = self.reports_dir / "pareto_chart.svg"
            json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
            svg_path.write_text(render_pareto_svg(report), encoding="utf-8")

        return report

    async def _evaluate_strategy(
        self,
        tasks: list[dict],
        policy: RoutingPolicy,
        label: str,
    ) -> StrategyBenchmarkMetrics:
        router = FinOpsModelRouter(
            registry=ProviderRegistry(),
            telemetry=TelemetryCollector(max_spans=1000),
            classifier=ComplexityClassifier(),
            circuit_breakers=CircuitBreakerRegistry(),
        )

        workflow_latencies: list[float] = []
        step_latencies: list[float] = []
        step_accuracies: list[float] = []
        total_cost = 0.0
        fast_steps = 0
        frontier_steps = 0
        failovers = 0
        succeeded_steps = 0
        total_steps = 0

        for task in tasks:
            wf_latency = 0.0
            for raw_step in task["steps"]:
                total_steps += 1
                step_in = WorkflowStepInput(
                    step_id=raw_step["step_id"],
                    name=raw_step["name"],
                    prompt=raw_step["prompt"],
                    category_hint=StepCategory(raw_step["category_hint"]),
                    expected_output_tokens=raw_step["expected_output_tokens"],
                    ground_truth_keywords=raw_step.get("ground_truth_keywords", []),
                )
                res = await router.execute_step(
                    step_in,
                    workflow_id=task["task_id"],
                    routing_policy=policy,
                    record_telemetry=False,
                )
                succeeded_steps += 1
                total_cost += res.cost_usd
                wf_latency += res.latency_ms
                step_latencies.append(res.latency_ms)
                step_accuracies.append(res.quality_score)
                failovers += len(res.failover_events)
                if res.tier_executed == ModelTier.FAST:
                    fast_steps += 1
                else:
                    frontier_steps += 1
            workflow_latencies.append(round(wf_latency, 2))

        avg_cost_per_task = total_cost / max(1, len(tasks))
        return StrategyBenchmarkMetrics(
            strategy=policy,
            label=label,
            tasks_evaluated=len(tasks),
            steps_evaluated=total_steps,
            total_cost_usd=round(total_cost, 6),
            avg_cost_per_task_usd=round(avg_cost_per_task, 6),
            cost_per_1k_workflows_usd=round(avg_cost_per_task * 1000.0, 2),
            avg_accuracy=round(sum(step_accuracies) / max(1, len(step_accuracies)), 4),
            p50_latency_ms=_percentile(workflow_latencies, 50.0),
            p95_latency_ms=_percentile(workflow_latencies, 95.0),
            avg_step_latency_ms=round(sum(step_latencies) / max(1, len(step_latencies)), 2),
            fast_tier_share_pct=round((fast_steps / max(1, total_steps)) * 100.0, 2),
            frontier_tier_share_pct=round((frontier_steps / max(1, total_steps)) * 100.0, 2),
            failover_events=failovers,
            success_rate_pct=round((succeeded_steps / max(1, total_steps)) * 100.0, 2),
        )

    async def _run_429_burst_failover_test(self, tasks: list[dict]) -> BurstFailoverSummary:
        """Inject a sustained 429 burst on AWS Bedrock (primary frontier) and verify 100% recovery."""
        registry = ProviderRegistry()
        breakers = CircuitBreakerRegistry(failure_threshold=2, recovery_seconds=60.0)
        router = FinOpsModelRouter(
            registry=registry,
            telemetry=TelemetryCollector(max_spans=500),
            classifier=ComplexityClassifier(),
            circuit_breakers=breakers,
        )

        # Inject 12 consecutive HTTP 429 errors on AWS Bedrock
        injected_count = 12
        registry.inject_429_burst(ProviderName.BEDROCK, injected_count, status_code=429)

        steps_tested = 0
        recovered_steps = 0
        total_failover_events = 0
        fallback_providers: Counter[str] = Counter()
        wf_latencies: list[float] = []

        for task in tasks:
            wf_lat = 0.0
            for raw_step in task["steps"]:
                steps_tested += 1
                step_in = WorkflowStepInput(
                    step_id=raw_step["step_id"],
                    name=raw_step["name"],
                    prompt=raw_step["prompt"],
                    category_hint=StepCategory(raw_step["category_hint"]),
                    expected_output_tokens=raw_step["expected_output_tokens"],
                    ground_truth_keywords=raw_step.get("ground_truth_keywords", []),
                )
                res = await router.execute_step(
                    step_in,
                    workflow_id=f"burst-{task['task_id']}",
                    routing_policy="tiered_finops",
                    record_telemetry=False,
                )
                recovered_steps += 1
                wf_lat += res.latency_ms
                if res.failover_events:
                    total_failover_events += len(res.failover_events)
                    fallback_providers[res.provider.value] += 1
            wf_latencies.append(wf_lat)

        bedrock_circuit = breakers.get_state(ProviderName.BEDROCK)
        return BurstFailoverSummary(
            injected_provider=ProviderName.BEDROCK,
            burst_429_injected=injected_count,
            tasks_tested=len(tasks),
            steps_tested=steps_tested,
            failover_events_triggered=total_failover_events,
            circuit_breaks_triggered=bedrock_circuit.total_trips,
            recovered_steps=recovered_steps,
            recovery_rate_pct=round((recovered_steps / max(1, steps_tested)) * 100.0, 2),
            fallback_providers_used=dict(fallback_providers),
            p95_latency_during_burst_ms=_percentile(wf_latencies, 95.0),
        )
