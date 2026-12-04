import { useState } from "react";
import type { ParetoBenchmarkReport, StrategyBenchmarkMetrics } from "../types";

interface Props {
  report: ParetoBenchmarkReport;
  onRefresh: () => Promise<void>;
  refreshing: boolean;
}

const STRATEGY_COLORS: Record<string, string> = {
  all_frontier: "#f43f5e",
  tiered_finops: "#10b981",
  bedrock_only: "#f59e0b",
  vertex_only: "#38bdf8",
  openai_only: "#a855f7",
};

const SHORT_NAMES: Record<string, string> = {
  all_frontier: "All-Frontier",
  tiered_finops: "Tiered FinOps",
  bedrock_only: "Bedrock Only",
  vertex_only: "Vertex Only",
  openai_only: "OpenAI Only",
};

export function ParetoChart({ report, onRefresh, refreshing }: Props) {
  const [selected, setSelected] = useState<string>("tiered_finops");

  const width = 640;
  const height = 340;
  const padL = 62;
  const padR = 26;
  const padT = 26;
  const padB = 50;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const costs = report.strategies.map((s) => s.cost_per_1k_workflows_usd);
  const accs = report.strategies.map((s) => s.avg_accuracy * 100);
  const lats = report.strategies.map((s) => s.p95_latency_ms);

  const maxCost = Math.max(...costs, 10) * 1.15;
  const minAcc = Math.max(80, Math.floor(Math.min(...accs, 90) - 1.5));
  const maxAcc = Math.min(100, Math.ceil(Math.max(...accs, 96) + 1.0));
  const minLat = Math.min(...lats, 1000);
  const maxLat = Math.max(...lats, 6000);

  const xPos = (cost: number) => padL + (cost / maxCost) * plotW;
  const yPos = (accPct: number) =>
    padT + plotH - ((accPct - minAcc) / Math.max(1, maxAcc - minAcc)) * plotH;
  const bubbleR = (latMs: number) =>
    10 + ((latMs - minLat) / Math.max(1, maxLat - minLat)) * 13;

  const paretoPoints = [...report.strategies]
    .filter((s) => s.pareto_optimal)
    .sort((a, b) => a.cost_per_1k_workflows_usd - b.cost_per_1k_workflows_usd)
    .map((s) => `${xPos(s.cost_per_1k_workflows_usd).toFixed(1)},${yPos(s.avg_accuracy * 100).toFixed(1)}`)
    .join(" ");

  const activeStrategy: StrategyBenchmarkMetrics | undefined =
    report.strategies.find((s) => s.strategy === selected) ?? report.strategies[1];

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Pareto Frontier: Cost vs. Accuracy vs. p95 Latency</h2>
          <p className="panel-desc">
            {report.dataset_size}-task standardized enterprise benchmark (
            {report.total_steps_per_strategy} steps/strategy). Bubble radius scales with p95
            latency. Click any point to inspect.
          </p>
        </div>
        <button className="btn" onClick={onRefresh} disabled={refreshing}>
          {refreshing ? "Running 50-Task Eval..." : "Re-Run Benchmark"}
        </button>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: "100%", height: "auto", display: "block" }}
        role="img"
        aria-label="Cost vs Accuracy vs p95 Latency Pareto Frontier Chart"
      >
        <rect
          x={padL}
          y={padT}
          width={plotW}
          height={plotH}
          rx={8}
          fill="#091020"
          stroke="#1e2d4a"
        />

        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const gx = padL + f * plotW;
          const gy = padT + plotH - f * plotH;
          const cVal = f * maxCost;
          const aVal = minAcc + f * (maxAcc - minAcc);
          return (
            <g key={f}>
              <line x1={gx} y1={padT} x2={gx} y2={padT + plotH} stroke="#16223a" />
              <text x={gx} y={padT + plotH + 18} fill="#94a3b8" fontSize="11" textAnchor="middle">
                ${cVal.toFixed(1)}
              </text>
              <line x1={padL} y1={gy} x2={padL + plotW} y2={gy} stroke="#16223a" />
              <text x={padL - 8} y={gy + 4} fill="#94a3b8" fontSize="11" textAnchor="end">
                {aVal.toFixed(1)}%
              </text>
            </g>
          );
        })}

        {paretoPoints && (
          <polyline
            points={paretoPoints}
            fill="none"
            stroke="#10b981"
            strokeWidth={2}
            strokeDasharray="6,5"
            opacity={0.85}
          />
        )}

        {report.strategies.map((strat, idx) => {
          const cx = xPos(strat.cost_per_1k_workflows_usd);
          const cy = yPos(strat.avg_accuracy * 100);
          const r = bubbleR(strat.p95_latency_ms);
          const color = STRATEGY_COLORS[strat.strategy] ?? "#cbd5e1";
          const isSelected = strat.strategy === selected;
          const labelDy = idx % 2 === 0 ? -r - 8 : r + 15;

          return (
            <g
              key={strat.strategy}
              style={{ cursor: "pointer" }}
              onClick={() => setSelected(strat.strategy)}
            >
              <circle
                cx={cx}
                cy={cy}
                r={r}
                fill={color}
                fillOpacity={isSelected ? 0.45 : 0.26}
                stroke={isSelected ? "#ffffff" : color}
                strokeWidth={isSelected ? 2.5 : 1.5}
              />
              <circle cx={cx} cy={cy} r={4} fill={color} />
              <text
                x={cx}
                y={cy + labelDy}
                fill="#f8fafc"
                fontSize="11"
                fontWeight={isSelected ? 700 : 500}
                textAnchor="middle"
              >
                {SHORT_NAMES[strat.strategy] ?? strat.strategy}
              </text>
            </g>
          );
        })}

        <text
          x={padL + plotW / 2}
          y={height - 8}
          fill="#cbd5e1"
          fontSize="11.5"
          fontWeight={600}
          textAnchor="middle"
        >
          Cost per 1,000 Enterprise Workflows (USD) — Lower is Better
        </text>
        <text
          x={16}
          y={padT + plotH / 2}
          fill="#cbd5e1"
          fontSize="11.5"
          fontWeight={600}
          textAnchor="middle"
          transform={`rotate(-90 16 ${padT + plotH / 2})`}
        >
          Accuracy (%)
        </text>
      </svg>

      {activeStrategy && (
        <div className="result-banner" style={{ marginTop: 12 }}>
          <div className="step-top">
            <strong>{activeStrategy.label}</strong>
            <span className="pill pill-emerald">
              Fast Tier Share: {activeStrategy.fast_tier_share_pct.toFixed(1)}%
            </span>
          </div>
          <div className="result-metrics" style={{ marginBottom: 0 }}>
            <div className="mini-metric">
              <div className="lbl">Cost / 1k WF</div>
              <div className="val">${activeStrategy.cost_per_1k_workflows_usd.toFixed(2)}</div>
            </div>
            <div className="mini-metric">
              <div className="lbl">Avg Accuracy</div>
              <div className="val">{(activeStrategy.avg_accuracy * 100).toFixed(2)}%</div>
            </div>
            <div className="mini-metric">
              <div className="lbl">p50 / p95 Latency</div>
              <div className="val">
                {activeStrategy.p50_latency_ms.toFixed(0)} /{" "}
                {activeStrategy.p95_latency_ms.toFixed(0)}ms
              </div>
            </div>
            <div className="mini-metric">
              <div className="lbl">429 Burst Recovery</div>
              <div className="val">{report.burst_failover_test.recovery_rate_pct.toFixed(0)}%</div>
            </div>
          </div>
        </div>
      )}

      <div style={{ marginTop: 14, overflowX: "auto" }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Strategy</th>
              <th>$/1k WF</th>
              <th>Accuracy</th>
              <th>p95 Latency</th>
              <th>Fast %</th>
            </tr>
          </thead>
          <tbody>
            {report.strategies.map((s) => (
              <tr
                key={s.strategy}
                onClick={() => setSelected(s.strategy)}
                style={{
                  cursor: "pointer",
                  background:
                    s.strategy === selected ? "rgba(56, 189, 248, 0.08)" : "transparent",
                }}
              >
                <td>
                  <span
                    style={{
                      display: "inline-block",
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      background: STRATEGY_COLORS[s.strategy],
                      marginRight: 8,
                    }}
                  />
                  {SHORT_NAMES[s.strategy] ?? s.label}
                </td>
                <td className="mono">${s.cost_per_1k_workflows_usd.toFixed(2)}</td>
                <td className="mono">{(s.avg_accuracy * 100).toFixed(2)}%</td>
                <td className="mono">{s.p95_latency_ms.toFixed(0)} ms</td>
                <td className="mono">{s.fast_tier_share_pct.toFixed(1)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
