import type {
  ClassificationResult,
  FailoverEvent,
  IntakeEvaluationResponse,
  IntakeWorkflowRequest,
  ModelTier,
  ParetoBenchmarkReport,
  ProviderHealthStatus,
  ProviderName,
  RoutingPolicy,
  StepExecutionResult,
  TraceSpan,
  TracesPayload,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export const FALLBACK_BENCHMARK_REPORT: ParetoBenchmarkReport = {
  generated_at: "2026-12-04T18:14:28.013381Z",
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

interface ModelCatalogSpec {
  provider: ProviderName;
  tier: ModelTier;
  model_id: string;
  display_name: string;
  input_per_1m: number;
  output_per_1m: number;
  p50_latency_ms: number;
  accuracy: Record<"low" | "medium" | "high", number>;
}

const DEMO_MODELS: Record<ProviderName, Record<ModelTier, ModelCatalogSpec>> = {
  bedrock: {
    frontier: {
      provider: "bedrock",
      tier: "frontier",
      model_id: "anthropic.claude-3-7-sonnet-20250219-v1:0",
      display_name: "Claude 3.7 Sonnet (Bedrock)",
      input_per_1m: 3.0,
      output_per_1m: 15.0,
      p50_latency_ms: 1260,
      accuracy: { low: 0.97, medium: 0.95, high: 0.94 },
    },
    fast: {
      provider: "bedrock",
      tier: "fast",
      model_id: "anthropic.claude-3-5-haiku-20241022-v1:0",
      display_name: "Claude 3.5 Haiku (Bedrock)",
      input_per_1m: 0.8,
      output_per_1m: 4.0,
      p50_latency_ms: 390,
      accuracy: { low: 0.95, medium: 0.89, high: 0.74 },
    },
  },
  vertex: {
    frontier: {
      provider: "vertex",
      tier: "frontier",
      model_id: "gemini-2.5-pro",
      display_name: "Gemini 2.5 Pro (Vertex AI)",
      input_per_1m: 2.5,
      output_per_1m: 10.0,
      p50_latency_ms: 1140,
      accuracy: { low: 0.96, medium: 0.94, high: 0.93 },
    },
    fast: {
      provider: "vertex",
      tier: "fast",
      model_id: "gemini-2.5-flash",
      display_name: "Gemini 2.5 Flash (Vertex AI)",
      input_per_1m: 0.15,
      output_per_1m: 0.6,
      p50_latency_ms: 285,
      accuracy: { low: 0.95, medium: 0.9, high: 0.75 },
    },
  },
  openai: {
    frontier: {
      provider: "openai",
      tier: "frontier",
      model_id: "gpt-4o",
      display_name: "GPT-4o (OpenAI / vLLM)",
      input_per_1m: 2.5,
      output_per_1m: 10.0,
      p50_latency_ms: 1090,
      accuracy: { low: 0.96, medium: 0.93, high: 0.92 },
    },
    fast: {
      provider: "openai",
      tier: "fast",
      model_id: "gpt-4o-mini",
      display_name: "GPT-4o-mini (OpenAI / vLLM)",
      input_per_1m: 0.15,
      output_per_1m: 0.6,
      p50_latency_ms: 310,
      accuracy: { low: 0.94, medium: 0.88, high: 0.72 },
    },
  },
};

export const FALLBACK_PROVIDERS: ProviderHealthStatus[] = [
  {
    provider: "bedrock",
    mode: "simulation",
    circuit_state: "closed",
    recent_failures: 0,
    total_requests: 1,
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
    total_requests: 3,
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

// Client-side Live Demo Simulation state (used automatically on static hosting like GitHub Pages)
let demoModeDetected = false;
let demoWorkflowCounter = 1;

const demoProviders: ProviderHealthStatus[] = FALLBACK_PROVIDERS.map((p) => ({
  ...p,
  models: { ...p.models },
}));

const INITIAL_DEMO_SPANS: TraceSpan[] = [
  {
    trace_id: "tr-demo-sox404-001",
    span_id: "sp-demo-0001",
    name: "Entity & Metadata Extraction",
    workflow_id: "wf-demo-0001",
    provider: "vertex",
    model_id: "gemini-2.5-flash",
    route_tier: "fast",
    category: "extraction",
    complexity_score: 0.24,
    prompt_tokens: 342,
    completion_tokens: 220,
    cost_usd: 0.000183,
    baseline_cost_usd: 0.004326,
    latency_ms: 278,
    status: "OK",
    failover_events: [],
    started_at: "2026-12-04T18:15:01.000Z",
    ended_at: "2026-12-04T18:15:01.278Z",
  },
  {
    trace_id: "tr-demo-sox404-001",
    span_id: "sp-demo-0002",
    name: "Intent & Risk Tier Triage",
    workflow_id: "wf-demo-0001",
    provider: "vertex",
    model_id: "gemini-2.5-flash",
    route_tier: "fast",
    category: "intent_triage",
    complexity_score: 0.36,
    prompt_tokens: 318,
    completion_tokens: 180,
    cost_usd: 0.000156,
    baseline_cost_usd: 0.003654,
    latency_ms: 264,
    status: "OK",
    failover_events: [],
    started_at: "2026-12-04T18:15:01.280Z",
    ended_at: "2026-12-04T18:15:01.544Z",
  },
  {
    trace_id: "tr-demo-sox404-001",
    span_id: "sp-demo-0003",
    name: "Policy & Regulatory Synthesis",
    workflow_id: "wf-demo-0001",
    provider: "bedrock",
    model_id: "anthropic.claude-3-7-sonnet-20250219-v1:0",
    route_tier: "frontier",
    category: "policy_synthesis",
    complexity_score: 0.92,
    prompt_tokens: 468,
    completion_tokens: 480,
    cost_usd: 0.008604,
    baseline_cost_usd: 0.008604,
    latency_ms: 1245,
    status: "OK",
    failover_events: [],
    started_at: "2026-12-04T18:15:01.550Z",
    ended_at: "2026-12-04T18:15:02.795Z",
  },
  {
    trace_id: "tr-demo-sox404-001",
    span_id: "sp-demo-0004",
    name: "Audit JSON & Executive Payload Formatting",
    workflow_id: "wf-demo-0001",
    provider: "vertex",
    model_id: "gemini-2.5-flash",
    route_tier: "fast",
    category: "formatting",
    complexity_score: 0.16,
    prompt_tokens: 280,
    completion_tokens: 200,
    cost_usd: 0.000162,
    baseline_cost_usd: 0.00384,
    latency_ms: 251,
    status: "OK",
    failover_events: [],
    started_at: "2026-12-04T18:15:02.800Z",
    ended_at: "2026-12-04T18:15:03.051Z",
  },
];

let demoSpans: TraceSpan[] = [...INITIAL_DEMO_SPANS];

function isJsonResponse(resp: Response): boolean {
  const ct = resp.headers.get("content-type") ?? "";
  return resp.ok && ct.toLowerCase().includes("application/json");
}

function hashFloat(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 10000) / 10000;
}

function estimateCost(spec: ModelCatalogSpec, promptTokens: number, completionTokens: number): number {
  return (
    (promptTokens / 1_000_000) * spec.input_per_1m +
    (completionTokens / 1_000_000) * spec.output_per_1m
  );
}

function getProviderOrder(policy: RoutingPolicy, tier: ModelTier): ProviderName[] {
  if (policy === "bedrock_only") return ["bedrock"];
  if (policy === "vertex_only") return ["vertex"];
  if (policy === "openai_only") return ["openai"];
  if (tier === "fast") return ["vertex", "openai", "bedrock"];
  return ["bedrock", "vertex", "openai"];
}

function buildDemoTracesPayload(limit: number): TracesPayload {
  const sliced = demoSpans.slice(0, limit);
  const totalCost = demoSpans.reduce((acc, s) => acc + s.cost_usd, 0);
  const totalBase = demoSpans.reduce((acc, s) => acc + s.baseline_cost_usd, 0);
  const failoverCount = demoSpans.filter((s) => s.status === "FAILOVER_RECOVERED").length;
  return {
    summary: {
      total_spans: demoSpans.length,
      total_cost_usd: Number(totalCost.toFixed(6)),
      total_baseline_cost_usd: Number(totalBase.toFixed(6)),
      total_savings_usd: Number(Math.max(0, totalBase - totalCost).toFixed(6)),
      failover_recovered_spans: failoverCount,
      langfuse_enabled: false,
    },
    spans: sliced,
  };
}

function simulateIntakeEvaluation(payload: IntakeWorkflowRequest): IntakeEvaluationResponse {
  demoWorkflowCounter += 1;
  const wfNum = String(demoWorkflowCounter).padStart(4, "0");
  const workflowId = `wf-demo-${wfNum}`;
  const traceId = `tr-demo-${wfNum}-${Math.floor(hashFloat(payload.prompt + wfNum) * 9000 + 1000)}`;
  const lowered = payload.prompt.toLowerCase();

  const isPolicyHeavy = [
    "policy",
    "compliance",
    "sox",
    "hipaa",
    "gdpr",
    "regulatory",
    "legal",
    "audit",
    "contract",
  ].some((kw) => lowered.includes(kw));

  const reasoningMarkers = [
    "step-by-step",
    "justify",
    "cite",
    "cross-reference",
    "conflict",
    "exception",
    "mitigation",
    "regulatory",
    "reconcil",
  ].filter((m) => lowered.includes(m));

  const wordBoost = payload.prompt.split(/\s+/).length > 40 ? 0.05 : 0;
  const basePromptTokens = Math.max(220, Math.round(payload.prompt.length * 0.95) + 140);

  const decomposedSteps: Array<{
    step_id: string;
    step_name: string;
    category: string;
    score: number;
    expected_out: number;
    signals: string[];
  }> = [
    {
      step_id: "step-1-extract",
      step_name: "Entity & Metadata Extraction",
      category: "extraction",
      score: Math.min(0.46, Number((0.24 + wordBoost).toFixed(2))),
      expected_out: 220,
      signals: ["explicit_category:extraction", "structured_fast_path"],
    },
    {
      step_id: "step-2-triage",
      step_name: "Intent & Risk Tier Triage",
      category: "intent_triage",
      score: Math.min(0.55, Number((0.34 + wordBoost + (reasoningMarkers.length > 0 ? 0.04 : 0)).toFixed(2))),
      expected_out: 180,
      signals: ["explicit_category:intent_triage", "fast_classification_path"],
    },
    {
      step_id: "step-3-reasoning",
      step_name: isPolicyHeavy
        ? "Policy & Regulatory Synthesis"
        : "Multi-Step Risk & Reasoning Analysis",
      category: isPolicyHeavy ? "policy_synthesis" : "multi_step_reasoning",
      score: Math.min(
        0.98,
        Number(
          ((isPolicyHeavy ? 0.84 : 0.78) + wordBoost + Math.min(0.12, reasoningMarkers.length * 0.04)).toFixed(2)
        )
      ),
      expected_out: 480,
      signals: [
        `explicit_category:${isPolicyHeavy ? "policy_synthesis" : "multi_step_reasoning"}`,
        ...(reasoningMarkers.length > 0
          ? [`reasoning_markers:${reasoningMarkers.slice(0, 3).join(",")}`]
          : ["high_complexity_frontier_route"]),
      ],
    },
    {
      step_id: "step-4-format",
      step_name: "Audit JSON & Executive Payload Formatting",
      category: "formatting",
      score: 0.16,
      expected_out: 200,
      signals: ["explicit_category:formatting", "structured_fast_path"],
    },
  ];

  const baselineSpec = DEMO_MODELS.bedrock.frontier;
  let spentUsd = 0;
  let spentTokens = 0;
  let remaining429s = payload.inject_429_provider ? payload.inject_429_count : 0;
  const injectedProv = payload.inject_429_provider;

  const stepResults: StepExecutionResult[] = [];
  const newSpans: TraceSpan[] = [];
  const nowMs = Date.now();
  let offsetMs = 0;

  for (let idx = 0; idx < decomposedSteps.length; idx++) {
    const s = decomposedSteps[idx];
    const band: "low" | "medium" | "high" =
      s.score < 0.42 ? "low" : s.score < 0.62 ? "medium" : "high";
    const recommendedTier: ModelTier =
      payload.routing_policy === "all_frontier" || s.score >= 0.62 ? "frontier" : "fast";

    const classification: ClassificationResult = {
      category: s.category,
      complexity_score: s.score,
      complexity_band: band,
      recommended_tier: recommendedTier,
      signals: s.signals,
    };

    const promptTokens = basePromptTokens + idx * 36;
    const completionTokens = s.expected_out;
    const stepTotalTokens = promptTokens + completionTokens;

    let executedTier: ModelTier = recommendedTier;
    let downgraded = false;

    const initialOrder = getProviderOrder(payload.routing_policy, executedTier);
    const estPrimarySpec = DEMO_MODELS[initialOrder[0]][executedTier];
    const estCost = estimateCost(estPrimarySpec, promptTokens, completionTokens);

    if (spentUsd + estCost > payload.budget_usd || spentTokens + stepTotalTokens > payload.max_tokens) {
      if (payload.budget_mode === "strict") {
        throw new Error(
          `HTTP 402 BudgetExceededError: Step '${s.step_name}' ($${estCost.toFixed(
            5
          )}) would exceed hard workflow budget cap ($${payload.budget_usd.toFixed(4)}). Switch to Graceful Downgrade or raise the cap.`
        );
      }
      if (executedTier === "frontier") {
        executedTier = "fast";
        downgraded = true;
      }
    }

    const candidates = getProviderOrder(payload.routing_policy, executedTier);
    let chosenProvider: ProviderName = candidates[0];
    const failoverEvents: FailoverEvent[] = [];
    let extraBackoffMs = 0;

    for (let cIdx = 0; cIdx < candidates.length; cIdx++) {
      const candidate = candidates[cIdx];
      const provStatus = demoProviders.find((p) => p.provider === candidate)!;

      // If circuit is already open and another candidate exists, fast-fail immediately
      if (provStatus.circuit_state === "open" && cIdx < candidates.length - 1) {
        const nextProv = candidates[cIdx + 1];
        failoverEvents.push({
          from_provider: candidate,
          to_provider: nextProv,
          status_code: 429,
          reason: `Circuit OPEN on ${candidate}; fast-failing directly to ${nextProv}`,
          backoff_ms: 0,
          attempt: 1,
          circuit_opened: false,
        });
        continue;
      }

      // Check injected 429 rate-limit burst on this provider
      if (injectedProv === candidate && remaining429s > 0) {
        const attemptsOnThisProvider = Math.min(2, remaining429s);
        let tripped = false;
        for (let attempt = 1; attempt <= attemptsOnThisProvider; attempt++) {
          remaining429s -= 1;
          provStatus.total_429_errors += 1;
          provStatus.recent_failures += 1;
          provStatus.last_error = "HTTP 429 ThrottlingException: Too many requests";
          const backoff = attempt === 1 ? 55 : 118;
          extraBackoffMs += backoff;
          if (provStatus.recent_failures >= 2) {
            provStatus.circuit_state = "open";
            tripped = true;
          }
          const nextProv =
            attempt === attemptsOnThisProvider && cIdx < candidates.length - 1
              ? candidates[cIdx + 1]
              : null;
          failoverEvents.push({
            from_provider: candidate,
            to_provider: nextProv,
            status_code: 429,
            reason: tripped
              ? `HTTP 429 burst tripped ${candidate} circuit breaker -> failover to ${nextProv ?? candidate}`
              : `HTTP 429 rate-limit burst on ${candidate} (exponential backoff retry)`,
            backoff_ms: backoff,
            attempt,
            circuit_opened: tripped,
          });
        }
        if (cIdx < candidates.length - 1) {
          continue;
        }
      }

      chosenProvider = candidate;
      provStatus.total_requests += 1;
      break;
    }

    const spec = DEMO_MODELS[chosenProvider][executedTier];
    const jitter = 0.9 + hashFloat(`${workflowId}:${s.step_id}:${chosenProvider}`) * 0.2;
    const latencyMs = Number((spec.p50_latency_ms * jitter + extraBackoffMs).toFixed(1));
    const costUsd = Number(estimateCost(spec, promptTokens, completionTokens).toFixed(6));
    const baselineCostUsd = Number(estimateCost(baselineSpec, promptTokens, completionTokens).toFixed(6));
    const qualityScore = Number(
      Math.min(0.99, Math.max(0.7, spec.accuracy[band] + (jitter - 1) * 0.02)).toFixed(4)
    );

    spentUsd += costUsd;
    spentTokens += stepTotalTokens;

    const spanId = `sp-${wfNum}-${idx + 1}-${Math.floor(hashFloat(s.step_id + wfNum) * 900 + 100)}`;
    const startedAt = new Date(nowMs + offsetMs).toISOString();
    offsetMs += latencyMs;
    const endedAt = new Date(nowMs + offsetMs).toISOString();

    stepResults.push({
      step_id: s.step_id,
      step_name: s.step_name,
      classification,
      provider: chosenProvider,
      model_id: spec.model_id,
      model_display_name: spec.display_name,
      tier_requested: recommendedTier,
      tier_executed: executedTier,
      downgraded_for_budget: downgraded,
      prompt_tokens: promptTokens,
      completion_tokens: completionTokens,
      total_tokens: stepTotalTokens,
      cost_usd: costUsd,
      baseline_frontier_cost_usd: baselineCostUsd,
      savings_usd: Number(Math.max(0, baselineCostUsd - costUsd).toFixed(6)),
      latency_ms: latencyMs,
      quality_score: qualityScore,
      output_text: `[Demo FinOps Router] Executed '${s.step_name}' via ${spec.display_name} (${executedTier.toUpperCase()}) in ${latencyMs.toFixed(0)}ms.`,
      failover_events: failoverEvents,
      trace_id: traceId,
      span_id: spanId,
      simulated: true,
    });

    newSpans.push({
      trace_id: traceId,
      span_id: spanId,
      name: s.step_name,
      workflow_id: workflowId,
      provider: chosenProvider,
      model_id: spec.model_id,
      route_tier: executedTier,
      category: s.category,
      complexity_score: s.score,
      prompt_tokens: promptTokens,
      completion_tokens: completionTokens,
      cost_usd: costUsd,
      baseline_cost_usd: baselineCostUsd,
      latency_ms: latencyMs,
      status: failoverEvents.length > 0 ? "FAILOVER_RECOVERED" : "OK",
      failover_events: failoverEvents,
      started_at: startedAt,
      ended_at: endedAt,
    });
  }

  // Prepend newest spans so waterfall shows latest evaluation immediately
  demoSpans = [...newSpans.reverse(), ...demoSpans].slice(0, 60);

  const totalPromptTokens = stepResults.reduce((a, r) => a + r.prompt_tokens, 0);
  const totalCompletionTokens = stepResults.reduce((a, r) => a + r.completion_tokens, 0);
  const totalTokens = totalPromptTokens + totalCompletionTokens;
  const totalCostUsd = Number(stepResults.reduce((a, r) => a + r.cost_usd, 0).toFixed(6));
  const baselineCostUsd = Number(
    stepResults.reduce((a, r) => a + r.baseline_frontier_cost_usd, 0).toFixed(6)
  );
  const costSavingsUsd = Number(Math.max(0, baselineCostUsd - totalCostUsd).toFixed(6));
  const costSavingsPct =
    baselineCostUsd > 0 ? Number(((costSavingsUsd / baselineCostUsd) * 100).toFixed(2)) : 0;

  const totalLatencyMs = Number(stepResults.reduce((a, r) => a + r.latency_ms, 0).toFixed(1));
  const baselineLatencyMs = Number((decomposedSteps.length * baselineSpec.p50_latency_ms).toFixed(1));
  const latencyReductionPct =
    baselineLatencyMs > 0
      ? Number((((baselineLatencyMs - totalLatencyMs) / baselineLatencyMs) * 100).toFixed(2))
      : 0;

  const avgQuality = Number(
    (stepResults.reduce((a, r) => a + r.quality_score, 0) / stepResults.length).toFixed(4)
  );
  const failoverCount = stepResults.reduce((a, r) => a + r.failover_events.length, 0);
  const downgradeCount = stepResults.filter((r) => r.downgraded_for_budget).length;
  const budgetUtilPct = Number(((totalCostUsd / Math.max(0.0001, payload.budget_usd)) * 100).toFixed(1));

  const verdict: IntakeEvaluationResponse["feasibility_verdict"] =
    totalCostUsd > payload.budget_usd
      ? "REVIEW_BUDGET"
      : downgradeCount > 0 || failoverCount > 0
      ? "APPROVED_WITH_GUARDRAILS"
      : "APPROVED_FOR_PROD";

  return {
    workflow_id: workflowId,
    trace_id: traceId,
    use_case_name: payload.use_case_name,
    business_unit: payload.business_unit,
    routing_policy: payload.routing_policy,
    feasibility_verdict: verdict,
    step_results: stepResults,
    total_prompt_tokens: totalPromptTokens,
    total_completion_tokens: totalCompletionTokens,
    total_tokens: totalTokens,
    total_cost_usd: totalCostUsd,
    baseline_frontier_cost_usd: baselineCostUsd,
    cost_savings_usd: costSavingsUsd,
    cost_savings_pct: costSavingsPct,
    total_latency_ms: totalLatencyMs,
    baseline_frontier_latency_ms: baselineLatencyMs,
    latency_reduction_pct: latencyReductionPct,
    avg_quality_score: avgQuality,
    projected_monthly_cost_usd: Math.round(totalCostUsd * payload.monthly_volume),
    projected_monthly_savings_usd: Math.round(costSavingsUsd * payload.monthly_volume),
    budget_usd: payload.budget_usd,
    budget_utilization_pct: budgetUtilPct,
    failover_count: failoverCount,
    downgrade_count: downgradeCount,
    timestamp: new Date().toISOString(),
  };
}

export async function fetchLatestBenchmark(refresh = false): Promise<{
  data: ParetoBenchmarkReport;
  live: boolean;
}> {
  if (!demoModeDetected || !refresh) {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/benchmarks/latest?refresh=${refresh}`);
      if (isJsonResponse(resp)) {
        demoModeDetected = false;
        return { data: (await resp.json()) as ParetoBenchmarkReport, live: true };
      }
    } catch {
      // Fall through to client-side Live Demo Simulation Mode
    }
  }
  demoModeDetected = true;
  if (refresh) {
    await new Promise((r) => setTimeout(r, 240));
  }
  return {
    data: {
      ...FALLBACK_BENCHMARK_REPORT,
      generated_at: refresh ? new Date().toISOString() : FALLBACK_BENCHMARK_REPORT.generated_at,
    },
    live: false,
  };
}

export async function fetchProviderStatus(): Promise<{
  data: ProviderHealthStatus[];
  live: boolean;
}> {
  if (!demoModeDetected) {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/providers/status`);
      if (isJsonResponse(resp)) {
        return { data: (await resp.json()) as ProviderHealthStatus[], live: true };
      }
    } catch {
      // Fall through to demo state
    }
  }
  demoModeDetected = true;
  return {
    data: demoProviders.map((p) => ({ ...p, models: { ...p.models } })),
    live: false,
  };
}

export async function fetchTraces(limit = 30): Promise<TracesPayload> {
  if (!demoModeDetected) {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/traces?limit=${limit}`);
      if (isJsonResponse(resp)) {
        return (await resp.json()) as TracesPayload;
      }
    } catch {
      // Fall through to demo spans
    }
  }
  demoModeDetected = true;
  return buildDemoTracesPayload(limit);
}

export async function resetProviders(): Promise<void> {
  if (!demoModeDetected) {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/providers/reset`, { method: "POST" });
      if (resp.ok) return;
    } catch {
      // Fall through to demo reset
    }
  }
  demoModeDetected = true;
  for (const p of demoProviders) {
    p.circuit_state = "closed";
    p.recent_failures = 0;
    p.last_error = null;
  }
}

export async function evaluateIntakeWorkflow(
  payload: IntakeWorkflowRequest
): Promise<IntakeEvaluationResponse> {
  if (!demoModeDetected) {
    try {
      const resp = await fetch(`${API_BASE}/api/v1/intake/evaluate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (isJsonResponse(resp)) {
        return (await resp.json()) as IntakeEvaluationResponse;
      }
      // Preserve real backend HTTP 402/422 JSON errors when talking to FastAPI
      const ct = resp.headers.get("content-type") ?? "";
      if (ct.toLowerCase().includes("application/json")) {
        let detailMessage = `Request failed with HTTP ${resp.status}`;
        const errBody = await resp.json();
        if (errBody?.detail?.message) {
          detailMessage = errBody.detail.message;
        } else if (typeof errBody?.detail === "string") {
          detailMessage = errBody.detail;
        }
        throw new Error(detailMessage);
      }
    } catch (err) {
      if (err instanceof Error && err.message.includes("Budget")) {
        throw err;
      }
      // Backend unreachable or static GitHub Pages 404/405 -> activate Live Demo Mode
    }
  }

  demoModeDetected = true;
  await new Promise((r) => setTimeout(r, 220));
  return simulateIntakeEvaluation(payload);
}
