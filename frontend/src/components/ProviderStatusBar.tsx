import type { ProviderHealthStatus } from "../types";

interface Props {
  providers: ProviderHealthStatus[];
  onReset: () => Promise<void>;
  resetting: boolean;
}

const PROVIDER_LABELS: Record<string, string> = {
  bedrock: "AWS Bedrock",
  vertex: "Google Vertex AI",
  openai: "OpenAI / vLLM",
};

export function ProviderStatusBar({ providers, onReset, resetting }: Props) {
  return (
    <div className="provider-bar">
      {providers.map((p) => {
        const circuitClass =
          p.circuit_state === "closed"
            ? "pill-emerald"
            : p.circuit_state === "half_open"
            ? "pill-amber"
            : "pill-rose";

        return (
          <div className="provider-card" key={p.provider}>
            <div>
              <div className="provider-name">{PROVIDER_LABELS[p.provider] ?? p.provider}</div>
              <div className="provider-models mono">
                Fast: {p.models.fast?.split(".").pop()?.slice(0, 22)} · Frontier:{" "}
                {p.models.frontier?.split(".").pop()?.slice(0, 22)}
              </div>
              <div className="provider-models">
                Reqs: {p.total_requests} · 429s: {p.total_429_errors} · Mode: {p.mode}
              </div>
            </div>
            <span className={`pill ${circuitClass}`}>
              Circuit: {p.circuit_state.toUpperCase()}
            </span>
          </div>
        );
      })}
      <button className="btn" onClick={onReset} disabled={resetting}>
        {resetting ? "Resetting..." : "Reset Circuits"}
      </button>
    </div>
  );
}
