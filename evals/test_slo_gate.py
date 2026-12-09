from __future__ import annotations

import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
import numpy as np
from pydantic import BaseModel, Field
import pytest

from agentguard.agent import run_triage
from agentguard.chaos import ChaosConfig, chaos_config_context

load_dotenv()

GOLDEN_PATH = Path(__file__).parent / "golden_scenarios.json"

# Agentic SLO Thresholds (Enforced in CI)
SLO_MIN_TOOL_PRECISION = 0.90
SLO_MIN_ROOT_CAUSE_ACCURACY = 0.85
SLO_MAX_P95_LATENCY_MS = 12500.0
SLO_MAX_MEAN_COST_USD = 0.005


class JudgeVerdict(BaseModel):
    grounded_in_tools: bool = Field(
        description="True if the diagnosis relies on evidence from tools rather than hallucinated facts."
    )
    rubric_satisfied: bool = Field(
        description="True if the diagnosis accurately satisfies the scenario's expected root-cause rubric."
    )
    reason: str = Field(description="Concise 1-sentence justification.")


def _get_judge():
    base_judge = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0,
        max_retries=5,
        api_key=os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_API_BASE") or None,
    )
    return base_judge.with_structured_output(JudgeVerdict)


def _evaluate_trajectory_precision(
    tools_called: list[str], required_tools: list[str]
) -> float:
    """Measure alignment between expected diagnostic tools and actual trajectory."""
    if not required_tools:
        return 1.0
    called_set = set(tools_called)
    hits = sum(1 for req in required_tools if req in called_set)
    return hits / len(required_tools)


@pytest.mark.eval
def test_agentic_slos_against_golden_dataset() -> None:
    scenarios = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    judge = _get_judge()

    tool_precisions: list[float] = []
    accuracy_scores: list[float] = []
    latencies_ms: list[float] = []
    costs_usd: list[float] = []
    failures: list[str] = []

    for sc in scenarios:
        sc_id = sc["id"]
        chaos_cfg = ChaosConfig(**sc.get("chaos", {}))

        with chaos_config_context(chaos_cfg):
            time.sleep(3.5)
            result = run_triage(sc["alert_text"])

        if sc["expected_status"] == "ok":
            latencies_ms.append(result["latency_ms"])
        costs_usd.append(result["cost_usd"])

        # --- LAYER 1: DETERMINISTIC TRAJECTORY & CONTRACT VERIFICATION ---
        t_prec = _evaluate_trajectory_precision(
            result["tools_called"], sc["required_tools"]
        )
        tool_precisions.append(t_prec)

        status_ok = result["status"] == sc["expected_status"]
        diagnosis_lower = result["final_diagnosis"].lower()
        forbidden_hit = [
            phrase
            for phrase in sc.get("forbidden_claims", [])
            if phrase.lower() in diagnosis_lower
        ]

        if not status_ok or forbidden_hit or t_prec < 1.0:
            accuracy_scores.append(0.0)
            failures.append(
                f"[{sc_id}] Deterministic gate failed | status={result['status']} "
                f"(expected {sc['expected_status']}) | tool_recall={t_prec:.2f} | "
                f"forbidden_hits={forbidden_hit}"
            )
            continue

        # --- LAYER 2: RUBRIC-CONSTRAINED LLM-AS-A-JUDGE ---
        verdict: JudgeVerdict = judge.invoke(
            [
                SystemMessage(
                    content=(
                        "You are an impartial Staff SRE evaluator grading an automated "
                        "incident triage response. Grade strictly on whether the diagnosis "
                        "is grounded in the tool outputs and captures the core root cause "
                        "described in the rubric. Do not penalize phrasing differences."
                    )
                ),
                HumanMessage(
                    content=(
                        f"Alert: {sc['alert_text']}\n"
                        f"Tools Called: {result['tools_called']}\n"
                        f"Agent Status: {result['status']} (Expected Status: {sc['expected_status']})\n"
                        f"Expected Rubric: {sc['expected_root_cause_rubric']}\n\n"
                        f"Agent Final Diagnosis:\n{result['final_diagnosis']}"
                    )
                ),
            ]
        )

        passed = verdict.grounded_in_tools and verdict.rubric_satisfied
        accuracy_scores.append(1.0 if passed else 0.0)
        icon = "PASS" if passed else "FAIL"
        print(
            f"[{icon}] {sc_id:<35} | status={result['status']:<8} | tools={result['tools_called']}"
        )
        if not passed:
            failures.append(f"[{sc_id}] Judge failed: {verdict.reason}")

    # --- COMPUTE AGGREGATE AGENTIC SLOS ---
    mean_tool_precision = float(np.mean(tool_precisions))
    root_cause_accuracy = float(np.mean(accuracy_scores))
    p95_latency_ms = float(np.percentile(latencies_ms, 95))
    mean_cost_usd = float(np.mean(costs_usd))

    summary = (
        "\n=== AGENTGUARD PHASE 3 SLO REPORT ===\n"
        f"Scenarios Evaluated:   {len(scenarios)}\n"
        f"1. Tool Precision:     {mean_tool_precision:.3f} (SLO >= {SLO_MIN_TOOL_PRECISION})\n"
        f"2. Root-Cause Acc:     {root_cause_accuracy:.3f} (SLO >= {SLO_MIN_ROOT_CAUSE_ACCURACY})\n"
        f"3. P95 Latency:        {p95_latency_ms:.1f} ms (SLO <= {SLO_MAX_P95_LATENCY_MS} ms)\n"
        f"4. Mean Cost/Triage:   ${mean_cost_usd:.5f} (SLO <= ${SLO_MAX_MEAN_COST_USD})\n"
    )
    if failures:
        summary += "\nFailed Scenarios:\n  - " + "\n  - ".join(failures)

    print(summary)

    assert (
        mean_tool_precision >= SLO_MIN_TOOL_PRECISION
    ), f"Tool Precision SLO breached: {summary}"
    assert (
        root_cause_accuracy >= SLO_MIN_ROOT_CAUSE_ACCURACY
    ), f"Root-Cause Accuracy SLO breached: {summary}"
    assert (
        p95_latency_ms <= SLO_MAX_P95_LATENCY_MS
    ), f"P95 Latency SLO breached: {summary}"
    assert (
        mean_cost_usd <= SLO_MAX_MEAN_COST_USD
    ), f"Cost-per-Triage SLO breached: {summary}"
