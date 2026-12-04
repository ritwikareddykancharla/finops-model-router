import type { TracesPayload } from "../types";

interface Props {
  traces: TracesPayload;
}

export function TraceWaterfall({ traces }: Props) {
  const maxLatency = Math.max(
    500,
    ...traces.spans.map((s) => s.latency_ms)
  );

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">OpenTelemetry Trace Waterfall</h2>
          <p className="panel-desc">
            Recent routed step spans capturing exact tokens, USD cost, savings vs. frontier anchor,
            latency distribution, and 429 failover recovery status.
          </p>
        </div>
        <div className="status-pills">
          <span className="pill">Spans: {traces.summary.total_spans}</span>
          <span className="pill pill-emerald">
            Saved: ${traces.summary.total_savings_usd.toFixed(5)}
          </span>
          <span className="pill pill-amber">
            Failover Recovered: {traces.summary.failover_recovered_spans}
          </span>
        </div>
      </div>

      {traces.spans.length === 0 ? (
        <div style={{ padding: "18px 0", color: "#94a3b8", fontSize: "0.88rem" }}>
          No live traces recorded yet. Submit an evaluation in the Enterprise Use-Case Intake
          Sandbox above to stream OpenTelemetry spans into this waterfall.
        </div>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Workflow / Step</th>
                <th>Provider &amp; Model</th>
                <th>Tier</th>
                <th>Tokens</th>
                <th>Cost USD</th>
                <th>Latency Waterfall</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {traces.spans.map((span) => {
                const pct = Math.min(100, Math.max(6, (span.latency_ms / maxLatency) * 100));
                const barColor =
                  span.status === "FAILOVER_RECOVERED"
                    ? "#f59e0b"
                    : span.route_tier === "fast"
                    ? "#38bdf8"
                    : "#a855f7";

                return (
                  <tr key={span.span_id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{span.name}</div>
                      <div className="mono" style={{ fontSize: "0.73rem", color: "#64748b" }}>
                        {span.workflow_id} · {span.span_id.slice(0, 8)}
                      </div>
                    </td>
                    <td>
                      <div style={{ textTransform: "uppercase", fontSize: "0.76rem", fontWeight: 700 }}>
                        {span.provider}
                      </div>
                      <div className="mono" style={{ fontSize: "0.73rem", color: "#94a3b8" }}>
                        {span.model_id}
                      </div>
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          span.route_tier === "fast" ? "pill-sky" : "pill-violet"
                        }`}
                      >
                        {span.route_tier.toUpperCase()}
                      </span>
                    </td>
                    <td className="mono">
                      {span.prompt_tokens + span.completion_tokens}
                    </td>
                    <td className="mono">${span.cost_usd.toFixed(5)}</td>
                    <td>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <div className="waterfall-track">
                          <div
                            className="waterfall-fill"
                            style={{ width: `${pct}%`, background: barColor }}
                          />
                        </div>
                        <span className="mono" style={{ fontSize: "0.76rem" }}>
                          {span.latency_ms.toFixed(0)}ms
                        </span>
                      </div>
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          span.status === "FAILOVER_RECOVERED"
                            ? "pill-amber"
                            : span.status === "OK"
                            ? "pill-emerald"
                            : "pill-rose"
                        }`}
                      >
                        {span.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
