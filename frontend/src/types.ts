export type ProviderName = "bedrock" | "vertex" | "openai";
export type ModelTier = "fast" | "frontier";
export type RoutingPolicy =
  | "tiered_finops"
  | "all_frontier"
  | "bedrock_only"
  | "vertex_only"
  | "openai_only";

export interface ClassificationResult {
  category: string;
  complexity_score: number;
  complexity_band: "low" | "medium" | "high";
  recommended_tier: ModelTier;
  signals: string[];
}

export interface FailoverEvent {
  from_provider: ProviderName;
  to_provider: ProviderName | null;
  status_code: number;
  reason: string;
  backoff_ms: number;
  attempt: number;
  circuit_opened: boolean;
}

export interface StepExecutionResult {
  step_id: string;
  step_name: string;
  classification: ClassificationResult;
  provider: ProviderName;
  model_id: string;
  model_display_name: string;
  tier_requested: ModelTier;
  tier_executed: ModelTier;
  downgraded_for_budget: boolean;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  baseline_frontier_cost_usd: number;
  savings_usd: number;
  latency_ms: number;
  quality_score: number;
  output_text: string;
  failover_events: FailoverEvent[];
  trace_id: string;
  span_id: string;
  simulated: boolean;
}

export interface IntakeWorkflowRequest {
  use_case_name: string;
  business_unit: string;
  prompt: string;
  budget_usd: number;
  max_tokens: number;
  budget_mode: "strict" | "downgrade";
  routing_policy: RoutingPolicy;
  inject_429_provider: ProviderName | null;
  inject_429_count: number;
  monthly_volume: number;
}

export interface IntakeEvaluationResponse {
  workflow_id: string;
  trace_id: string;
  use_case_name: string;
  business_unit: string;
  routing_policy: string;
  feasibility_verdict: "APPROVED_FOR_PROD" | "APPROVED_WITH_GUARDRAILS" | "REVIEW_BUDGET";
  step_results: StepExecutionResult[];
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  total_cost_usd: number;
  baseline_frontier_cost_usd: number;
  cost_savings_usd: number;
  cost_savings_pct: number;
  total_latency_ms: number;
  baseline_frontier_latency_ms: number;
  latency_reduction_pct: number;
  avg_quality_score: number;
  projected_monthly_cost_usd: number;
  projected_monthly_savings_usd: number;
  budget_usd: number;
  budget_utilization_pct: number;
  failover_count: number;
  downgrade_count: number;
  timestamp: string;
}

export interface TraceSpan {
  trace_id: string;
  span_id: string;
  name: string;
  workflow_id: string;
  provider: ProviderName;
  model_id: string;
  route_tier: ModelTier;
  category: string;
  complexity_score: number;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  baseline_cost_usd: number;
  latency_ms: number;
  status: "OK" | "ERROR" | "FAILOVER_RECOVERED";
  failover_events: FailoverEvent[];
  started_at: string;
  ended_at: string;
}

export interface TracesPayload {
  summary: {
    total_spans: number;
    total_cost_usd: number;
    total_baseline_cost_usd: number;
    total_savings_usd: number;
    failover_recovered_spans: number;
    langfuse_enabled: boolean;
  };
  spans: TraceSpan[];
}

export interface ProviderHealthStatus {
  provider: ProviderName;
  mode: "live" | "simulation";
  circuit_state: "closed" | "open" | "half_open";
  recent_failures: number;
  total_requests: number;
  total_429_errors: number;
  models: Record<string, string>;
  last_error: string | null;
}

export interface StrategyBenchmarkMetrics {
  strategy: string;
  label: string;
  tasks_evaluated: number;
  steps_evaluated: number;
  total_cost_usd: number;
  avg_cost_per_task_usd: number;
  cost_per_1k_workflows_usd: number;
  avg_accuracy: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  avg_step_latency_ms: number;
  fast_tier_share_pct: number;
  frontier_tier_share_pct: number;
  failover_events: number;
  success_rate_pct: number;
  pareto_optimal: boolean;
}

export interface BurstFailoverSummary {
  injected_provider: ProviderName;
  burst_429_injected: number;
  tasks_tested: number;
  steps_tested: number;
  failover_events_triggered: number;
  circuit_breaks_triggered: number;
  recovered_steps: number;
  recovery_rate_pct: number;
  fallback_providers_used: Record<string, number>;
  p95_latency_during_burst_ms: number;
}

export interface ParetoBenchmarkReport {
  generated_at: string;
  dataset_name: string;
  dataset_size: number;
  total_steps_per_strategy: number;
  strategies: StrategyBenchmarkMetrics[];
  headline_comparison: Record<string, number>;
  burst_failover_test: BurstFailoverSummary;
  chart_svg_path: string;
}
