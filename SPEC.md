# AgentGuard — Engineering Specification

## 1. Problem Statement
Tool-using agents fail probabilistically and silently: noisy logs blow out context budgets, untrusted tool outputs carry indirect prompt injections, and stuck APIs trigger runaway token/cost loops. Meanwhile, prompt or model edits can quietly degrade faithfulness without throwing exceptions.

AgentGuard provides two decoupled primitives for any tool-using agent:
1. **Runtime Control Plane:** Deterministic payload sanitization, token/USD cost caps, duplicate-call loop breakers, and live OpenTelemetry SLI emission.
2. **Async Reference-Free Evaluation:** Sampled background RAGAS evaluation (`Faithfulness`, `AnswerRelevancy`) appended back onto OpenTelemetry / Arize Phoenix traces without blocking production latency.

## 2. Build Sequence (First Principles)
- **Step 1 (`policy.py` & `guardrails.py`):** Implement and unit-test deterministic redaction, head+tail `tiktoken` truncation, and `max_cost_usd` / duplicate-call circuit breakers (`tests/test_guardrails.py`).
- **Step 2 (`agent.py` & Prompt Engineering):** Craft `SYSTEM_PROMPT`, wire tool execution through `guardrail_node`, and verify clean reasoning on normal alerts.
- **Step 3 (`telemetry.py` & `evaluator.py`):** Emit live OTel SLIs (`cost_usd`, `latency_ms`, `circuit_tripped`) and wire non-blocking sampled RAGAS annotations to Phoenix spans.
- **Step 4 (`evals/`):** Run pre-release regression checks before prompt or model updates.
