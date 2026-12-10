"""Sampled asynchronous RAGAS evaluation and OpenTelemetry trace annotation."""

from typing import Any


def extract_ragas_sample(messages: list[Any]) -> dict[str, Any]:
    """Extract user_input, retrieved_contexts (from ToolMessages), and final response."""
    raise NotImplementedError("Step 3: Extract SingleTurnSample fields from trace messages")


def schedule_async_eval(
    trace_id: str, span_id: str, messages: list[Any], sample_rate: float = 0.05
) -> None:
    """Sample live traces at sample_rate and append RAGAS scores back to trace_id/span_id."""
    raise NotImplementedError("Step 3: Run RAGAS Faithfulness/AnswerRelevancy off critical path")
