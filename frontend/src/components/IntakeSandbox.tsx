import { useState } from "react";
import { evaluateIntakeWorkflow } from "../api";
import type {
  IntakeEvaluationResponse,
  ProviderName,
  RoutingPolicy,
} from "../types";

interface Props {
  onEvaluated: () => Promise<void>;
}

const PRESETS = [
  {
    name: "SOX 404 Access Audit Copilot",
    bu: "Risk & Compliance",
    prompt:
      "Extract IAM privilege grants and production change ticket metadata, triage high-risk separation-of-duties conflicts, synthesize SOX 404 control remediation policy memo, and format audit-ready JSON.",
    budget: 0.025,
    volume: 60000,
  },
  {
    name: "Prior Auth Clinical Packet Intake",
    bu: "Healthcare Ops",
    prompt:
      "Extract CPT/ICD-10 codes and provider NPI from clinical packets, classify medical urgency queue, evaluate HIPAA medical necessity policy exceptions, and serialize structured payer submission JSON.",
    budget: 0.02,
    volume: 120000,
  },
  {
    name: "AP Three-Way Invoice Reconciliation",
    bu: "Finance & Procurement",
    prompt:
      "Parse PO numbers, invoice line items, and receiving slips, triage price variance severity, perform multi-step root cause reconciliation for vendor disputes, and output normalized ERP JSON.",
    budget: 0.015,
    volume: 200000,
  },
];

export function IntakeSandbox({ onEvaluated }: Props) {
  const [useCaseName, setUseCaseName] = useState(PRESETS[0].name);
  const [businessUnit, setBusinessUnit] = useState(PRESETS[0].bu);
  const [prompt, setPrompt] = useState(PRESETS[0].prompt);
  const [budgetUsd, setBudgetUsd] = useState(PRESETS[0].budget);
  const [budgetMode, setBudgetMode] = useState<"downgrade" | "strict">("downgrade");
  const [routingPolicy, setRoutingPolicy] = useState<RoutingPolicy>("tiered_finops");
  const [monthlyVolume, setMonthlyVolume] = useState(PRESETS[0].volume);
  const [injectProvider, setInjectProvider] = useState<"" | ProviderName>("bedrock");
  const [injectCount, setInjectCount] = useState<number>(0);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<IntakeEvaluationResponse | null>(null);

  const applyPreset = (idx: number) => {
    const p = PRESETS[idx];
    setUseCaseName(p.name);
    setBusinessUnit(p.bu);
    setPrompt(p.prompt);
    setBudgetUsd(p.budget);
    setMonthlyVolume(p.volume);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const evalRes = await evaluateIntakeWorkflow({
        use_case_name: useCaseName,
        business_unit: businessUnit,
        prompt,
        budget_usd: budgetUsd,
        max_tokens: 20000,
        budget_mode: budgetMode,
        routing_policy: routingPolicy,
        inject_429_provider: injectCount > 0 && injectProvider ? injectProvider : null,
        inject_429_count: injectCount,
        monthly_volume: monthlyVolume,
      });
      setResult(evalRes);
      await onEvaluated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to evaluate workflow intake.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Enterprise Use-Case Intake Sandbox</h2>
          <p className="panel-desc">
            Submit an agent workflow brief, enforce hard USD budget guardrails, and optionally
            inject a live 429 burst to verify multi-provider circuit-breaker failover.
          </p>
        </div>
      </div>

      <div className="preset-row">
        {PRESETS.map((p, idx) => (
          <button
            type="button"
            key={p.name}
            className="preset-chip"
            onClick={() => applyPreset(idx)}
          >
            Preset: {p.name}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="uc-name">Use Case Name</label>
            <input
              id="uc-name"
              value={useCaseName}
              onChange={(e) => setUseCaseName(e.target.value)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="uc-bu">Business Unit</label>
            <input
              id="uc-bu"
              value={businessUnit}
              onChange={(e) => setBusinessUnit(e.target.value)}
            />
          </div>

          <div className="field field-full">
            <label htmlFor="uc-prompt">Workflow Prompt / Architectural Brief</label>
            <textarea
              id="uc-prompt"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="uc-policy">Routing Policy</label>
            <select
              id="uc-policy"
              value={routingPolicy}
              onChange={(e) => setRoutingPolicy(e.target.value as RoutingPolicy)}
            >
              <option value="tiered_finops">Tiered FinOps (Multi-Provider)</option>
              <option value="all_frontier">All-Frontier Baseline</option>
              <option value="bedrock_only">AWS Bedrock Only</option>
              <option value="vertex_only">Google Vertex AI Only</option>
              <option value="openai_only">OpenAI / vLLM Only</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="uc-budget">Per-Workflow USD Cap ($)</label>
            <input
              id="uc-budget"
              type="number"
              step="0.001"
              min="0.0005"
              value={budgetUsd}
              onChange={(e) => setBudgetUsd(Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label htmlFor="uc-bmode">Budget Enforcement Mode</label>
            <select
              id="uc-bmode"
              value={budgetMode}
              onChange={(e) => setBudgetMode(e.target.value as "downgrade" | "strict")}
            >
              <option value="downgrade">Graceful Downgrade (Frontier -&gt; Fast)</option>
              <option value="strict">Strict Hard Cap (HTTP 402 Reject)</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="uc-vol">Monthly Workflow Volume</label>
            <input
              id="uc-vol"
              type="number"
              step="5000"
              min="1000"
              value={monthlyVolume}
              onChange={(e) => setMonthlyVolume(Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label htmlFor="uc-429-prov">Inject 429 Burst Provider</label>
            <select
              id="uc-429-prov"
              value={injectProvider}
              onChange={(e) => setInjectProvider(e.target.value as "" | ProviderName)}
            >
              <option value="bedrock">AWS Bedrock (Primary Frontier)</option>
              <option value="vertex">Google Vertex AI (Primary Fast)</option>
              <option value="openai">OpenAI / vLLM</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="uc-429-cnt">Injected 429 Count: {injectCount}</label>
            <input
              id="uc-429-cnt"
              type="range"
              min="0"
              max="6"
              value={injectCount}
              onChange={(e) => setInjectCount(Number(e.target.value))}
            />
          </div>
        </div>

        <button type="submit" className="btn btn-primary" disabled={submitting} style={{ width: "100%" }}>
          {submitting ? "Evaluating Multi-Step FinOps Pipeline..." : "Evaluate Enterprise Workflow Intake"}
        </button>
      </form>

      {error && <div className="error-box">{error}</div>}

      {result && (
        <div className="result-banner">
          <div className="step-top">
            <div>
              <strong>{result.use_case_name}</strong>{" "}
              <span className="mono" style={{ fontSize: "0.75rem", color: "#94a3b8" }}>
                ({result.workflow_id})
              </span>
            </div>
            <span
              className={`pill ${
                result.feasibility_verdict === "APPROVED_FOR_PROD"
                  ? "pill-emerald"
                  : result.feasibility_verdict === "APPROVED_WITH_GUARDRAILS"
                  ? "pill-amber"
                  : "pill-rose"
              }`}
            >
              {result.feasibility_verdict}
            </span>
          </div>

          <div className="result-metrics">
            <div className="mini-metric">
              <div className="lbl">Cost Savings</div>
              <div className="val" style={{ color: "#34d399" }}>
                -{result.cost_savings_pct.toFixed(1)}%
              </div>
            </div>
            <div className="mini-metric">
              <div className="lbl">Latency Delta</div>
              <div className="val" style={{ color: "#7dd3fc" }}>
                -{result.latency_reduction_pct.toFixed(1)}%
              </div>
            </div>
            <div className="mini-metric">
              <div className="lbl">Monthly Savings</div>
              <div className="val">${result.projected_monthly_savings_usd.toLocaleString()}</div>
            </div>
            <div className="mini-metric">
              <div className="lbl">429 Failovers</div>
              <div className="val" style={{ color: result.failover_count > 0 ? "#fbbf24" : "#f1f5f9" }}>
                {result.failover_count}
              </div>
            </div>
          </div>

          <div className="step-list">
            {result.step_results.map((step) => (
              <div className="step-card" key={step.step_id}>
                <div className="step-top">
                  <strong style={{ fontSize: "0.86rem" }}>{step.step_name}</strong>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span
                      className={`pill ${
                        step.tier_executed === "fast" ? "pill-sky" : "pill-violet"
                      }`}
                    >
                      {step.tier_executed.toUpperCase()}
                    </span>
                    <span className="pill">{step.provider.toUpperCase()}</span>
                    {step.downgraded_for_budget && (
                      <span className="pill pill-amber">BUDGET DOWNGRADE</span>
                    )}
                  </div>
                </div>
                <div className="step-meta mono">
                  <span>Model: {step.model_id}</span>
                  <span>Complexity: {step.classification.complexity_score.toFixed(2)}</span>
                  <span>Cost: ${step.cost_usd.toFixed(5)}</span>
                  <span>Latency: {step.latency_ms.toFixed(0)}ms</span>
                  <span>Quality: {(step.quality_score * 100).toFixed(1)}%</span>
                </div>
                {step.failover_events.length > 0 && (
                  <div className="failover-box">
                    {step.failover_events.map((ev, i) => (
                      <div key={i}>
                        Failover #{i + 1}: HTTP {ev.status_code} on{" "}
                        <strong>{ev.from_provider}</strong> -&gt;{" "}
                        <strong>{ev.to_provider ?? "retry"}</strong> (backoff {ev.backoff_ms}ms
                        {ev.circuit_opened ? ", CIRCUIT OPENED" : ""})
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
