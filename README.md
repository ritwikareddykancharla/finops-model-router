# Multi-Provider FinOps Model Router & Enterprise Agent Intake Sandbox

**[🚀 Live Interactive Demo](https://ritwikareddykancharla.github.io/finops-model-router/)** · **[📐 Open Editable Excalidraw File](docs/architecture.excalidraw)** · **[🏗️ Detailed Architecture](ARCHITECTURE.md)**

A production-shaped multi-cloud LLM FinOps control plane and enterprise agent feasibility workbench built for **AWS Bedrock**, **Google Vertex AI**, and **OpenAI / vLLM** (with a calibrated deterministic offline simulation engine for zero-credential local execution and CI regression gating).

## System Architecture

![Architecture Diagram](docs/architecture.svg)

> [Open editable Excalidraw file](docs/architecture.excalidraw) · Explore the **[Live Interactive Demo](https://ritwikareddykancharla.github.io/finops-model-router/)** (Pareto Frontier chart, live 4-step Complexity Classifier & Budget Guardrails, simulated 429 Bedrock → Vertex failover, and OpenTelemetry Trace Waterfall).

## Measured 50-Task Enterprise Feasibility Benchmark

Generated reproducibly via `uv run python -m app.eval.run_benchmark` across **50 realistic multi-step enterprise workflows (184 total steps)** spanning 10 regulated domains (Financial Services, Healthcare, Insurance, Procurement/AP, Legal/Compliance, Cybersecurity/SOC, Supply Chain, Tax/Audit, HR Ops, Enterprise IT Ops):

| Strategy | Cost / 1k Workflows | Avg Accuracy | p50 Latency | p95 Latency | Fast Tier Share | Pareto Optimal |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **All-Frontier Baseline** (Claude 3.7 Sonnet) | `$16.77` | `96.09%` | `5277.2 ms` | `6736.1 ms` | `0.0%` | Yes |
| **Tiered FinOps Router (Multi-Provider)** | **`$8.07`** | **`94.63%`** | **`2493.5 ms`** | **`3119.2 ms`** | **`72.8%`** | **Yes** |
| AWS Bedrock Only (Haiku + Sonnet) | `$10.09` | `94.87%` | `2740.8 ms` | `3332.6 ms` | `72.8%` | Yes |
| Google Vertex AI Only (Flash + Pro) | `$5.54` | `94.28%` | `2289.6 ms` | `2858.0 ms` | `72.8%` | Yes |
| OpenAI / vLLM Only (4o-mini + 4o) | `$5.51` | `93.44%` | `2270.6 ms` | `2752.2 ms` | `72.8%` | Yes |

### Headline Measured Impact (`Tiered FinOps` vs. `All-Frontier Baseline`)
- **Cost Reduction:** **`-51.84%`** (`$8.07` vs. `$16.77` per 1,000 multi-step workflows)
- **p95 Latency Reduction:** **`-53.69%`** (`3119.2 ms` vs. `6736.1 ms`)
- **Accuracy Delta:** **`-1.46 pp`** (`94.63%` vs. `96.09%`, preserving frontier quality on complex reasoning/policy steps)
- **429 Rate-Limit Burst Failover Recovery:** **`100.0%`** (`74/74` steps recovered across 20 workflows under 12 injected HTTP 429 bursts on Bedrock; circuit breaker tripped cleanly once and failed over 20 frontier steps to Vertex AI `gemini-2.5-pro`, p95 burst latency `2593.52 ms`).

![Pareto Frontier Chart](reports/pareto_chart.svg)

---

## Core Capabilities

1. **Unified Multi-Cloud Async Provider Layer (`backend/app/providers/`)**
   - **AWS Bedrock (`bedrock.py`)**: Production `boto3` Bedrock Runtime Converse API adapter (`Claude 3.7 Sonnet` & `Claude 3.5 Haiku`) with `ClientError` throttling mapping.
   - **Google Vertex AI (`vertex.py`)**: Async `httpx` REST adapter for `Gemini 2.5 Pro` & `Gemini 2.5 Flash`.
   - **OpenAI / vLLM (`openai_compat.py`)**: Async `httpx` OpenAI-compatible adapter supporting `GPT-4o`, `GPT-4o-mini`, or self-hosted vLLM endpoints via `OPENAI_BASE_URL`.
   - **Calibrated Offline Simulator (`simulator.py`)**: Activated automatically when `SIMULATION_MODE=true` or cloud keys are absent, featuring deterministic hash-seeded latency/cost/quality distributions and injectable 429/529 bursts.

2. **Tiered FinOps Model Router (`backend/app/router/`)**
   - **Complexity Classifier (`classifier.py`)**: Scores each step across `extraction`, `formatting`, `intent_triage`, `multi_step_reasoning`, and `policy_synthesis`, routing mechanical steps to fast models and analytical/compliance steps to frontier models.
   - **Workflow Budget Guardrails (`budget.py`)**: Enforces hard per-workflow USD & token caps with configurable `strict` (HTTP 402 `BudgetExceededError`) or `downgrade` (automatic frontier-to-fast step-down) modes.
   - **Circuit Breaker & Backoff (`circuit_breaker.py`)**: Independent per-provider `closed -> open -> half_open` circuit breakers with decorrelated exponential backoff and automatic cross-provider failover on HTTP 429/529.

3. **OpenTelemetry + LangFuse Telemetry (`backend/app/telemetry/tracer.py`)**
   - Captures OTel-shaped `gen_ai.*` and `finops.*` span attributes (prompt/completion tokens, USD cost, baseline savings, latency, route tier, failover events) and exports asynchronously to LangFuse when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set.

4. **Enterprise FinOps Workbench UI (`frontend/`)**
   - Interactive SVG **Pareto Frontier Chart**, **Use-Case Intake Sandbox** (budget cap, policy selector, live 429 burst injector), **Provider Circuit-Breaker Status Bar**, and **OpenTelemetry Trace Waterfall**.

5. **Production Infrastructure & CI (`infra/terraform/`, `Dockerfile`, `.github/workflows/ci.yml`)**
   - AWS ECS Fargate Terraform module with private-subnet posture, scoped least-privilege Bedrock IAM policy, and CloudWatch alarms for 429 bursts and p95 latency SLAs.

---

## Quickstart

### 1. Backend (Python 3.11+ via `uv`)
```bash
uv sync
uv run pytest -v
uv run python -m app.eval.run_benchmark
uv run uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Vite + React + TypeScript)
```bash
cd frontend
npm install
npm run dev       # http://localhost:5173 (proxies /api -> localhost:8000)
npm run build     # Production TypeScript check + Vite bundle
```

### 3. Docker Compose (Full Stack)
```bash
docker compose up --build
# Backend API: http://localhost:8000/docs
# Frontend UI: http://localhost:3000
```

### 4. Switching to Live Cloud Providers
Set `SIMULATION_MODE=false` alongside any combination of credentials:
```bash
export SIMULATION_MODE=false
export AWS_REGION=us-east-1 AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=...
export GCP_PROJECT_ID=... VERTEX_ACCESS_TOKEN=...
export OPENAI_API_KEY=... OPENAI_BASE_URL=https://api.openai.com/v1
# Optional LangFuse trace export:
export LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=...
```

---

## REST API Surface

| Endpoint | Method | Description |
| :--- | :---: | :--- |
| `/health` | `GET` | Service status, active mode, and registered providers |
| `/api/v1/route` | `POST` | Route a single prompt step with complexity scoring, budget cap, and failover |
| `/api/v1/intake/evaluate` | `POST` | Evaluate a multi-step enterprise use case with monthly ROI projections & optional 429 burst injection |
| `/api/v1/benchmarks/latest` | `GET` | Retrieve (or `?refresh=true` re-run) the 50-task Pareto benchmark report |
| `/api/v1/benchmarks/chart.svg` | `GET` | Render the live Pareto Frontier SVG chart |
| `/api/v1/traces` | `GET` | Inspect recent OpenTelemetry spans and aggregate FinOps savings |
| `/api/v1/providers/status` | `GET` | Live vs. simulation status, circuit breaker states, and 429 counters |
| `/api/v1/providers/reset` | `POST` | Clear injected faults and close all circuit breakers |

See [ARCHITECTURE.md](ARCHITECTURE.md) for Business Context, Routing/Failover Sequence, and Data-Flow Mermaid diagrams.
