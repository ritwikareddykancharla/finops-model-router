import { useCallback, useEffect, useState } from "react";
import {
  FALLBACK_BENCHMARK_REPORT,
  FALLBACK_PROVIDERS,
  fetchLatestBenchmark,
  fetchProviderStatus,
  fetchTraces,
  resetProviders,
} from "./api";
import { IntakeSandbox } from "./components/IntakeSandbox";
import { ParetoChart } from "./components/ParetoChart";
import { ProviderStatusBar } from "./components/ProviderStatusBar";
import { TraceWaterfall } from "./components/TraceWaterfall";
import type { ParetoBenchmarkReport, ProviderHealthStatus, TracesPayload } from "./types";

export default function App() {
  const [report, setReport] = useState<ParetoBenchmarkReport>(FALLBACK_BENCHMARK_REPORT);
  const [providers, setProviders] = useState<ProviderHealthStatus[]>(FALLBACK_PROVIDERS);
  const [traces, setTraces] = useState<TracesPayload>({
    summary: {
      total_spans: 0,
      total_cost_usd: 0,
      total_baseline_cost_usd: 0,
      total_savings_usd: 0,
      failover_recovered_spans: 0,
      langfuse_enabled: false,
    },
    spans: [],
  });
  const [apiConnected, setApiConnected] = useState<boolean>(false);
  const [refreshingBench, setRefreshingBench] = useState<boolean>(false);
  const [resettingProviders, setResettingProviders] = useState<boolean>(false);

  const loadOperationalData = useCallback(async () => {
    const [provRes, traceData] = await Promise.all([
      fetchProviderStatus(),
      fetchTraces(30),
    ]);
    setProviders(provRes.data);
    setApiConnected(provRes.live);
    setTraces(traceData);
  }, []);

  useEffect(() => {
    void (async () => {
      const benchRes = await fetchLatestBenchmark(false);
      setReport(benchRes.data);
      setApiConnected(benchRes.live);
      await loadOperationalData();
    })();
  }, [loadOperationalData]);

  const handleRefreshBenchmark = async () => {
    setRefreshingBench(true);
    try {
      const benchRes = await fetchLatestBenchmark(true);
      setReport(benchRes.data);
      setApiConnected(benchRes.live);
    } finally {
      setRefreshingBench(false);
    }
  };

  const handleResetProviders = async () => {
    setResettingProviders(true);
    try {
      await resetProviders();
      await loadOperationalData();
    } finally {
      setResettingProviders(false);
    }
  };

  const h = report.headline_comparison;

  return (
    <div className="app-shell">
      <header className="top-header">
        <div>
          <h1 className="brand-title">Multi-Provider FinOps Model Router</h1>
          <p className="brand-subtitle">
            Enterprise Agent Intake Sandbox · AWS Bedrock · Google Vertex AI · OpenAI / vLLM
          </p>
        </div>
        <div className="status-pills">
          <span className={`pill ${apiConnected ? "pill-emerald" : "pill-amber"}`}>
            {apiConnected
              ? "Live FastAPI Connected"
              : "Live Interactive Demo Mode — Connect local FastAPI for live API keys"}
          </span>
          <span className="pill pill-sky">50-Task Feasibility Suite</span>
        </div>
      </header>

      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Cost Reduction vs. All-Frontier</div>
          <div className="kpi-value" style={{ color: "#34d399" }}>
            -{h.cost_reduction_pct?.toFixed(2)}%
          </div>
          <div className="kpi-sub">
            ${h.tiered_cost_per_1k_usd?.toFixed(2)} vs ${h.baseline_cost_per_1k_usd?.toFixed(2)} per
            1k workflows
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">p95 Latency Reduction</div>
          <div className="kpi-value" style={{ color: "#7dd3fc" }}>
            -{h.p95_latency_reduction_pct?.toFixed(2)}%
          </div>
          <div className="kpi-sub">72.8% of workflow steps served via fast tier</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Workflow Accuracy Retention</div>
          <div className="kpi-value">{h.tiered_avg_accuracy_pct?.toFixed(2)}%</div>
          <div className="kpi-sub">
            Delta {h.accuracy_delta_pct >= 0 ? "+" : ""}
            {h.accuracy_delta_pct?.toFixed(2)} pp vs {h.baseline_avg_accuracy_pct?.toFixed(2)}%
            frontier
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">429 Burst Failover Recovery</div>
          <div className="kpi-value" style={{ color: "#fbbf24" }}>
            {report.burst_failover_test.recovery_rate_pct.toFixed(1)}%
          </div>
          <div className="kpi-sub">
            {report.burst_failover_test.recovered_steps}/{report.burst_failover_test.steps_tested}{" "}
            steps recovered · {report.burst_failover_test.circuit_breaks_triggered} circuit trip
          </div>
        </div>
      </section>

      <ProviderStatusBar
        providers={providers}
        onReset={handleResetProviders}
        resetting={resettingProviders}
      />

      <main className="main-grid">
        <ParetoChart
          report={report}
          onRefresh={handleRefreshBenchmark}
          refreshing={refreshingBench}
        />
        <IntakeSandbox onEvaluated={loadOperationalData} />
      </main>

      <TraceWaterfall traces={traces} />
    </div>
  );
}
