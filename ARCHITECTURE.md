# Architecture — Multi-Provider FinOps Model Router & Enterprise Agent Intake Sandbox

![Architecture Diagram](docs/architecture.svg)

> [Open editable Excalidraw file](docs/architecture.excalidraw) · [Live Interactive Demo](https://ritwikareddykancharla.github.io/finops-model-router/)

## 1. Business Context Diagram

The FinOps Model Router acts as a unified enterprise AI control plane between business-unit agent workflows and multi-cloud foundation model providers (**AWS Bedrock**, **Google Vertex AI**, and **OpenAI / vLLM**). It prevents runaway LLM spend, enforces per-workflow USD/token budgets, eliminates single-vendor 429 throttling outages, and provides auditable feasibility telemetry prior to production approval.

```mermaid
flowchart LR
    BU["Enterprise Business Units\n(Risk, Finance, Healthcare, Ops)"] --> UI["FinOps Workbench UI\n(Vite + React + TypeScript)"]
    AGENTS["Internal AI Agents & Pipelines\n(REST / SDK Clients)"] --> API["FinOps Router API\n(FastAPI on AWS ECS Fargate)"]
    UI --> API

    subgraph ControlPlane["Multi-Provider FinOps Control Plane"]
        API --> CLF["Step Complexity Classifier\n(extraction / triage / formatting / reasoning / policy)"]
        CLF --> BUDGET["Workflow Budget Guardrail\n(Hard USD & Token Cap / Downgrade)"]
        BUDGET --> CB["Circuit Breaker & Backoff Engine\n(429 / 529 Burst Failover)"]
        CB --> OTEL["OpenTelemetry Span Collector\n(+ Optional LangFuse Exporter)"]
    end

    CB --> BEDROCK["AWS Bedrock\n(Claude 3.7 Sonnet / 3.5 Haiku)"]
    CB --> VERTEX["Google Vertex AI\n(Gemini 2.5 Pro / 2.5 Flash)"]
    CB --> OPENAI["OpenAI / Self-Hosted vLLM\n(GPT-4o / GPT-4o-mini)"]
    CB -.-> SIM["Deterministic Calibrated Simulator\n(Offline Dev / CI / 429 Chaos Tests)"]

    OTEL --> CW["AWS CloudWatch Metrics & Alarms\n(p95 Latency, 429 Bursts, Cost)"]
    OTEL -.-> LF["LangFuse Observability\n(Optional Batch Ingestion)"]
```

---

## 2. Sequence Diagram — Tiered Routing, Budget Enforcement & 429 Failover

Each multi-step workflow is classified per step. Simple deterministic steps (`extraction`, `formatting`, `intent_triage`) route to fast/low-cost models (`Gemini 2.5 Flash` / `GPT-4o-mini` / `Claude 3.5 Haiku`), while high-complexity steps (`multi_step_reasoning`, `policy_synthesis`) route to frontier models (`Claude 3.7 Sonnet` / `Gemini 2.5 Pro` / `GPT-4o`). If the primary provider suffers a 429/529 burst, exponential backoff retries occur, the provider circuit breaker opens upon hitting `failure_threshold`, and subsequent steps fast-fail directly to healthy fallback providers with 100% recovery.

```mermaid
sequenceDiagram
    autonumber
    participant Client as Intake UI / Agent
    participant Router as FinOpsModelRouter
    participant Clf as ComplexityClassifier
    participant Budget as WorkflowBudgetTracker
    participant CB as CircuitBreakerRegistry
    participant Bedrock as AWS Bedrock (Frontier Primary)
    participant Vertex as Google Vertex AI (Fallback / Fast Primary)
    participant OTel as TelemetryCollector

    Client->>Router: POST /api/v1/intake/evaluate (prompt, budget_usd, policy)
    Router->>Clf: Classify Step 1 (Entity Extraction)
    Clf-->>Router: category=extraction, score=0.24 -> tier=FAST
    Router->>Budget: evaluate_step(tier=FAST, est_cost)
    Budget-->>Router: allowed_tier=FAST (within_budget)
    Router->>Vertex: invoke(gemini-2.5-flash)
    Vertex-->>Router: 200 OK (290ms, $0.00018)
    Router->>OTel: record_span(status=OK, tier=fast)

    Router->>Clf: Classify Step 3 (SOX Policy Synthesis)
    Clf-->>Router: category=policy_synthesis, score=0.92 -> tier=FRONTIER
    Router->>Budget: evaluate_step(tier=FRONTIER, est_cost)
    alt Within USD Cap
        Budget-->>Router: allowed_tier=FRONTIER
    else Exceeds Cap (mode=downgrade)
        Budget-->>Router: allowed_tier=FAST (downgraded_for_budget=true)
    else Exceeds Cap (mode=strict)
        Budget-->>Client: HTTP 402 BudgetExceededError
    end

    Router->>CB: can_attempt(bedrock) -> true
    Router->>Bedrock: invoke(claude-3-7-sonnet) [Attempt 1]
    Bedrock-->>Router: HTTP 429 RateLimitError
    Router->>CB: record_failure(bedrock) -> count=1 (backoff 54.8ms)
    Router->>Bedrock: invoke(claude-3-7-sonnet) [Attempt 2]
    Bedrock-->>Router: HTTP 429 RateLimitError
    Router->>CB: record_failure(bedrock) -> CIRCUIT OPEN
    Router->>Vertex: failover invoke(gemini-2.5-pro)
    Vertex-->>Router: 200 OK (1140ms, $0.0054)
    Router->>OTel: record_span(status=FAILOVER_RECOVERED, failover_events=2)
    Router-->>Client: 200 IntakeEvaluationResponse (savings %, verdict, traces)
```

---

## 3. Data-Flow Diagram — Evaluation Pipeline & Telemetry

```mermaid
flowchart TD
    DS["eval/dataset.json\n(50 Enterprise Workflows / 184 Steps\nacross 10 Industry Domains)"] --> RUNNER["FeasibilityBenchmarkRunner\n(backend/app/eval/benchmark.py)"]

    RUNNER --> S1["All-Frontier Baseline\n(Claude 3.7 Sonnet)"]
    RUNNER --> S2["Tiered FinOps Router\n(Multi-Provider)"]
    RUNNER --> S3["Single-Provider Comparisons\n(Bedrock / Vertex / OpenAI)"]
    RUNNER --> S4["429 Burst Chaos Suite\n(12 Injected 429s on Bedrock)"]

    S1 --> AGG["Pareto Frontier Aggregator\n(Cost/1k WF, Accuracy, p50/p95 Latency, Recovery %)"]
    S2 --> AGG
    S3 --> AGG
    S4 --> AGG

    AGG --> JSON["reports/pareto_report.json"]
    AGG --> SVG["reports/pareto_chart.svg"]
    JSON --> API_BENCH["GET /api/v1/benchmarks/latest"]
    SVG --> API_SVG["GET /api/v1/benchmarks/chart.svg"]
    API_BENCH --> WORKBENCH["React FinOps Workbench\n(Interactive Pareto Chart & Intake Sandbox)"]
```

---

## 4. Security & Cloud Deployment Posture (AWS ECS Fargate)

The Terraform module under [`infra/terraform/`](infra/terraform/) defines a production AWS deployment pattern:
- **Zero Public Exposure on Compute**: ECS Fargate tasks run in private subnets (`assign_public_ip = false`) with egress restricted to TCP 443.
- **Least-Privilege Bedrock IAM**: Task execution role is separated from task runtime role; the runtime role allows `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` **strictly scoped to allowlisted foundation model ARNs** (`anthropic.claude-3-7-sonnet-20250219-v1:0` and `anthropic.claude-3-5-haiku-20241022-v1:0`), plus `aws:SourceAccount` trust condition against confused deputy attacks.
- **Operational Guardrails**: CloudWatch Container Insights and custom metric alarms monitor 429 throttling bursts, p95 workflow latency SLA breaches, and ECS Fargate CPU saturation.
