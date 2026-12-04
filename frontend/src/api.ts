import type {
  IntakeEvaluationResponse,
  IntakeWorkflowRequest,
  ParetoBenchmarkReport,
  ProviderHealthStatus,
  TracesPayload,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export const FALLBACK_BENCHMARK_REPORT: ParetoBenchmarkReport = {
  generated_at: "2026-12-04T18:08:47.102792Z",
  dataset_name: "Enterprise Multi-Step Agent Workflow Feasibility Suite v1.0",
  dataset_size: 50,
  total_steps_per_strategy: 184,
  strategies: [
    {
      strategy: "all_frontier",
      label: "All-Frontier Baseline (Claude 3.7 Sonnet)",
      tasks_evaluated: 50,
      steps_evaluated: 184,
      total_cost_usd: 0.838284,
      avg_cost_per_task_usd: 0.016766,
      cost_per_1k_workflows_usd: 16.77,
      avg_accuracy: 0.9609,
      p50_latency_ms: 5277.18,
      p95_latency_ms: 6736.06,
      avg_step_latency_ms: 1457.11,
      fast_tier_share_pct: 0.0,
      frontier_tier_share_pct: 100.0,
      failover_events: 0,
      success_rate_pct: 100.0,
      pareto_optimal: true,
    },
    {
      strategy: "tiered_finops",
      label: "Tiered FinOps Router (Multi-Provider)",
      tasks_evaluated: 50,
      steps_evaluated: 184,
      total_cost_usd: 0.403687,
      avg_cost_per_task_usd: 0.008074,
      cost_per_1k_workflows_usd: 8.07,
      avg_accuracy: 0.9463,
      p50_latency_ms: 2493.47,
      p95_latency_ms: 3119.2,
      avg_step_latency_ms: 680.36,
      fast_tier_share_pct: 72.83,
      frontier_tier_share_pct: 27.17,
      failover_events: 0,
      success_rate_pct: 100.0,
      pareto_optimal: true,
    },
    {
      strategy: "bedrock_only",
      label: "AWS Bedrock Only (Haiku + Sonnet)",
      tasks_evaluated: 50,
      steps_evaluated: 184,
      total_cost_usd: 0.504642,
      avg_cost_per_task_usd: 0.010093,
      cost_per_1k_workflows_usd: 10.09,
      avg_accuracy: 0.9487,
      p50_latency_ms: 2740.85,
      p95_latency_ms: 3332.57,
      avg_step_latency_ms: 738.53,
      fast_tier_share_pct: 72.83,
      frontier_tier_share_pct: 27.17,
      failover_events: 0,
      success_rate_pct: 100.0,
      pareto_optimal: true,
    },
    {
      strategy: "vertex_only",
      label: "Google Vertex AI Only (Flash + Pro)",
      tasks_evaluated: 50,
      steps_evaluated: 184,
      total_cost_usd: 0.276864,
      avg_cost_per_task_usd: 0.005537,
      cost_per_1k_workflows_usd: 5.54,
      avg_accuracy: 0.9428,
      p50_latency_ms: 2289.6,
      p95_latency_ms: 2858.03,
      avg_step_latency_ms: 613.42,
      fast_tier_share_pct: 72.83,
      frontier_tier_share_pct: 27.17,
      failover_events: 0,
      success_rate_pct: 100.0,
      pareto_optimal: true,
    },
    {
      strategy: "openai_only",
      label: "OpenAI / vLLM Only (4o-mini + 4o)",
      tasks_evaluated: 50,
      steps_evaluated: 184,
      total_cost_usd: 0.275473,
      avg_cost_per_task_usd: 0.005509,
      cost_per_1k_workflows_usd: 5.51,
      avg_accuracy: 0.9344,
      p50_latency_ms: 2270.63,
      p95_latency_ms: 2752.22,
      avg_step_latency_ms: 607.69,
      fast_tier_share_pct: 72.83,
      frontier_tier_share_pct: 27.17,
      failover_events: 0,
      success_rate_pct: 100.0,
      pareto_optimal: true,
    },
  ],
  headline_comparison: {
    cost_reduction_pct: 51.84,
    p95_latency_reduction_pct: 53.69,
    accuracy_delta_pct: -1.46,
    tiered_avg_accuracy_pct: 94.63,
    baseline_avg_accuracy_pct: 96.09,
    tiered_cost_per_1k_usd: 8.07,
    baseline_cost_per_1k_usd: 16.77,
    failover_recovery_pct: 100.0,
  },
  burst_failover_test: {
    injected_provider: "bedrock",
    burst_429_injected: 12,
    tasks_tested: 20,
    steps_tested: 74,
    failover_events_triggered: 21,
    circuit_breaks_triggered: 1,
    recovered_steps: 74,
    recovery_rate_pct: 100.0,
    fallback_providers_used: { vertex: 20 },
    p95_latency_during_burst_ms: 2593.52,
  },
  chart_svg_path: "reports/pareto_chart.svg",
};

export const FALLBACK_PROVIDERS: ProviderHealthStatus[] = [
  {
    provider: "bedrock",
    mode: "simulation",
    circuit_state: "closed",
    recent_failures: 0,
    total_requests: 0,
    total_429_errors: 0,
    models: {
      fast: "anthropic.claude-3-5-haiku-20241022-v1:0",
      frontier: "anthropic.claude-3-7-sonnet-20250219-v1:0",
    },
    last_error: null,
  },
  {
    provider: "vertex",
    mode: "simulation",
    circuit_state: "closed",
    recent_failures: 0,
    total_requests: 0,
    total_429_errors: 0,
    models: {
      fast: "gemini-2.5-flash",
      frontier: "gemini-2.5-pro",
    },
    last_error: null,
  },
  {
    provider: "openai",
    mode: "simulation",
    circuit_state: "closed",
    recent_failures: 0,
    total_requests: 0,
    total_429_errors: 0,
    models: {
      fast: "gpt-4o-mini",
      frontier: "gpt-4o",
    },
    last_error: null,
  },
];

export async function fetchLatestBenchmark(refresh = false): Promise<{
  data: ParetoBenchmarkReport;
  live: boolean;
}> {
  try {
    const resp = await fetch(`${API_BASE}/api/v1/benchmarks/latest?refresh=${refresh}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return { data: (await resp.json()) as ParetoBenchmarkReport, live: true };
  } catch {
    return { data: FALLBACK_BENCHMARK_REPORT, live: false };
  }
}

export async function fetchProviderStatus(): Promise<{
  data: ProviderHealthStatus[];
  live: boolean;
}> {
  try {
    const resp = await fetch(`${API_BASE}/api/v1/providers/status`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return { data: (await resp.json()) as ProviderHealthStatus[], live: true };
  } catch {
    return { data: FALLBACK_PROVIDERS, live: false };
  }
}

export async function fetchTraces(limit = 30): Promise<TracesPayload> {
  try {
    const resp = await fetch(`${API_BASE}/api/v1/traces?limit=${limit}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return (await resp.json()) as TracesPayload;
  } catch {
    return {
      summary: {
        total_spans: 0,
        total_cost_usd: 0,
        total_baseline_cost_usd: 0,
        total_savings_usd: 0,
        failover_recovered_spans: 0,
        langfuse_enabled: false,
      },
      spans: [],
    };
  }
}

export async function resetProviders(): Promise<void> {
  await fetch(`${API_BASE}/api/v1/providers/reset`, { method: "POST" });
}

export async function evaluateIntakeWorkflow(
  payload: IntakeWorkflowRequest
): Promise<IntakeEvaluationResponse> {
  const resp = await fetch(`${API_BASE}/api/v1/intake/evaluate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    let detailMessage = `Request failed with HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      if (errBody?.detail?.message) {
        detailMessage = errBody.detail.message;
      } else if (typeof errBody?.detail === "string") {
        detailMessage = errBody.detail;
      }
    } catch {
      // ignore json parse errors
    }
    throw new Error(detailMessage);
  }
  return (await resp.json()) as IntakeEvaluationResponse;
}
