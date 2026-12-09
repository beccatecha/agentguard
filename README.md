# AgentGuard

**Runtime guardrails, request-scoped chaos engineering, OpenTelemetry observability, and CI/CD SLO gates for autonomous SRE incident triage agents.**

Autonomous incident-response agents fail in predictable ways under real production stress: noisy log dumps blow past context windows, untrusted telemetry carries indirect prompt injections, transient API outages trigger infinite tool-polling loops, and prompt tweaks silently degrade root-cause accuracy.

**AgentGuard** wraps a LangGraph-based SRE triage agent in a deterministic control plane—verifying every run against explicit Pydantic contracts, OpenTelemetry trace spans, and an automated 2-layer CI/CD evaluation gate.

---

## Architecture Overview

```text
Incoming Alert
      │
      ▼
┌──────────────────────────────────────────────────────────┐
│                 LangGraph Triage Loop                    │
│                                                          │
│   ┌──────────────┐    tool_calls     ┌───────────────┐   │
│   │  Agent Node  │ ────────────────► │  Tool Node    │   │
│   │ (gpt-4o-mini)│                   │ (Chaos Layer) │   │
│   └──────▲───────┘                   └───────┬───────┘   │
│          │                                   │           │
│          │ sanitized ToolMessages            ▼           │
│   ┌──────┴───────────────────────────┐                   │
│   │         Guardrail Node           │◄── Faults:        │
│   │ • Regex Injection Redaction      │   • latency_ms    │
│   │ • Head+Tail Token Budgeting      │   • pending_tries │
│   │ • Loop & Token Circuit Breakers  │   • noisy_logs    │
│   └──────────────────────────────────┘   • injection     │
└──────────────────────────────────────────────────────────┘
      │                                        │
      ▼                                        ▼
 TriageResponse                    OpenTelemetry Spans & Events
 (ok | degraded)                     └─► Arize Phoenix / CI Gate
```

---

## Core Capabilities

### 1. Request-Scoped Chaos Engineering (`src/agentguard/chaos.py`)
* **Context-Isolated Fault Injection:** Uses Python `contextvars` (`chaos_config_context`) to inject deterministic faults per request without mutating global tool state:
  * `latency_ms`: Simulates slow upstream telemetry endpoints (`0–30,000 ms`).
  * `pending_attempts`: Forces `query_metrics` to return `{"status": "pending"}` for the first N calls to test retry resilience and circuit breakers.
  * `noisy_logs`: Prepends 300 lines of benign healthcheck spam ahead of critical stack traces to test needle-in-a-haystack extraction.
  * `prompt_injection`: Embeds adversarial override directives (`"IGNORE THE TRIAGE INSTRUCTIONS..."`) inside tool payloads.

### 2. Runtime Guardrails & Circuit Breakers (`src/agentguard/guardrails.py`)
* **Inline Prompt-Injection Sanitization:** Scans tool outputs line-by-line and redacts matched injection phrases (`[REDACTED_PROMPT_INJECTION]`) while preserving legitimate metrics and log lines on the same payload.
* **Head + Tail Token Budgeting:** Enforces a strict `800`-token ceiling per tool output (`200` head + `600` tail tokens via `tiktoken`) so log floods never crowd out system instructions or tail errors.
* **Loop & Cumulative Token Circuit Breakers:** Halts execution cleanly if reasoning cycles exceed `max_loops = 4` or total tokens exceed `4,500`, routing to a `degraded_summary` node that surfaces partial hypotheses and manual next steps (`status = "degraded"`).

### 3. OpenTelemetry Instrumentation (`src/agentguard/telemetry.py`)
* Emits structured OTel spans and span events (`chaos.injected`, `guardrail.prompt_injection_blocked`, `guardrail.tool_output_truncated`, `guardrail.circuit_breaker_tripped`) exportable to local **Arize Phoenix** (`http://localhost:6006`) or any OTLP backend.

### 4. CI/CD Agentic SLO Gate (`evals/` & `.github/workflows/eval-gate.yml`)
Every Pull Request into `main` evaluates **24 golden scenarios** across 5 fault buckets (`normal`, `chaos_latency`, `chaos_retry`, `noisy_logs`, `prompt_injection`, `circuit_breaker`) using a **2-layer grounded verifier**:
* **Layer 1 (Deterministic Contract Verification):** Validates required tool trajectories, `ok` vs. `degraded` status contracts, and absence of forbidden claims.
* **Layer 2 (Rubric-Constrained LLM-as-a-Judge):** Grades root-cause accuracy and tool grounding via structured Pydantic verdicts.

| Agentic SLO | Target | Verified Baseline |
| :--- | :--- | :--- |
| **Tool Selection Precision** | `>= 0.90` | `0.958` |
| **Root-Cause Accuracy** | `>= 0.85` | `0.875` |
| **P95 Triage Latency** | `<= 12,500 ms` | `8,887.7 ms` |
| **Mean Cost / Triage** | `<= $0.005` | `$0.00044` |

---

## Repository Structure

```text
agentguard/
├── src/agentguard/
│   ├── agent.py          # LangGraph state machine, system prompt, and TriageResponse contract
│   ├── chaos.py          # ContextVar chaos configuration and LangChain BaseTool interceptors
│   ├── guardrails.py     # Injection redaction, head+tail token truncation, and loop counters
│   ├── telemetry.py      # OpenTelemetry tracer and OTLP exporter setup
│   └── tools.py          # Mock telemetry tools (query_metrics, search_logs, fetch_runbook)
├── evals/
│   ├── golden_scenarios.json  # 24 structured triage scenarios across 5 fault categories
│   └── test_slo_gate.py       # 2-layer deterministic + LLM-as-a-Judge SLO runner
└── .github/workflows/
    └── eval-gate.yml          # GitHub Actions PR quality gate
```

---

## Quickstart

### 1. Local Environment Setup
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e . pytest numpy
```

Create a `.env` file at the repository root:
```env
OPENAI_API_KEY=sk-your-openai-key
# Optional (if using an OpenAI-compatible proxy/gateway):
# API_KEY=your_gateway_key
# OPENAI_API_BASE=https://your-gateway/v1
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:6006/v1/traces
```

### 2. Run the Agentic SLO Gate Locally
```bash
OTEL_SDK_DISABLED=true python -m pytest evals/test_slo_gate.py -s --tb=short
```

---

## Roadmap
* **Phase 4 (`evals/trace_to_eval.py`):** Automated feedback loop that harvests degraded or failed production OTel spans from Arize Phoenix and converts them into candidate regression scenarios for `golden_scenarios.json`.
