import os
import time
from dotenv import load_dotenv
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from agentguard.chaos import build_tools
from agentguard.telemetry import init_telemetry
from agentguard.tools import fetch_runbook, query_metrics, search_logs

load_dotenv()
tracer = init_telemetry()

PROMPT_VERSION = "v1.0.0"
MODEL_ID = "gpt-4o-mini"
INPUT_COST_PER_1M = 0.15
OUTPUT_COST_PER_1M = 0.60

SYSTEM_PROMPT = """You are a Senior Site Reliability Engineer triaging a production alert.
Use your diagnostic tools (query_metrics, search_logs, fetch_runbook) to gather evidence before stating a root cause.
Be concise. Output:
1. Root Cause
2. Evidence Found
3. Immediate Mitigation"""

base_tools = [query_metrics, search_logs, fetch_runbook]
# Keep the adapter in the agent wiring so production tools stay reusable and
# request-local ChaosConfig controls remain inert unless explicitly configured.
tools = build_tools(base_tools, chaos_enabled=True)
llm = ChatOpenAI(
    model=MODEL_ID,
    temperature=0,
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("OPENAI_API_BASE"),
).bind_tools(tools)


def reason_node(state: MessagesState) -> dict:
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response = llm.invoke(messages)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return END


workflow = StateGraph(MessagesState)
workflow.add_node("reason", reason_node)
workflow.add_node("tools", ToolNode(tools))
workflow.add_edge(START, "reason")
workflow.add_conditional_edges("reason", should_continue, ["tools", END])
workflow.add_edge("tools", "reason")

triage_agent = workflow.compile()


def run_triage(alert_text: str) -> dict:
    start_time = time.perf_counter()

    # Start parent root span BEFORE invoking the agent so child spans attach under it
    with tracer.start_as_current_span("agentguard.triage") as span:
        span.set_attribute("agent.prompt_version", PROMPT_VERSION)
        span.set_attribute("agent.model_id", MODEL_ID)
        span.set_attribute("agent.alert_input", alert_text)

        try:
            result = triage_agent.invoke({"messages": [("user", alert_text)]})
            messages = result["messages"]

            tool_calls = [
                tc["name"]
                for msg in messages
                if getattr(msg, "tool_calls", None)
                for tc in msg.tool_calls
            ]

            input_tokens = sum(
                (getattr(msg, "usage_metadata", None) or {}).get("input_tokens", 0)
                for msg in messages
            )
            output_tokens = sum(
                (getattr(msg, "usage_metadata", None) or {}).get("output_tokens", 0)
                for msg in messages
            )
            total_tokens = input_tokens + output_tokens
            cost_usd = round(
                (input_tokens / 1_000_000) * INPUT_COST_PER_1M
                + (output_tokens / 1_000_000) * OUTPUT_COST_PER_1M,
                6,
            )
            loop_count = sum(1 for msg in messages if getattr(msg, "tool_calls", None))
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

            # Attach high-cardinality SRE wide-event attributes to the root span
            span.set_attribute("agent.tool_selected", ",".join(tool_calls) or "none")
            span.set_attribute("agent.loop_count", loop_count)
            span.set_attribute("agent.token_burn", total_tokens)
            span.set_attribute("agent.cost_usd", cost_usd)
            span.set_attribute("agent.latency_ms", latency_ms)
            span.set_status(Status(StatusCode.OK))

            return {
                "alert": alert_text,
                "tools_called": tool_calls,
                "loop_count": loop_count,
                "token_burn": total_tokens,
                "cost_usd": cost_usd,
                "latency_ms": latency_ms,
                "final_diagnosis": messages[-1].content,
            }
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise


if __name__ == "__main__":
    sample_alert = (
        "SEV-2: checkout-api p99 latency breached 4000ms SLO with rising 504 errors."
    )
    output = run_triage(sample_alert)
    print(
        f"Tools: {output['tools_called']} | Loops: {output['loop_count']} | "
        f"Tokens: {output['token_burn']} | Cost: ${output['cost_usd']} | Latency: {output['latency_ms']}ms"
    )
    print("\nDiagnosis:\n", output["final_diagnosis"])

    # Force flush batched spans before short-lived CLI script exits
    provider = trace.get_tracer_provider()
    if hasattr(provider, "force_flush"):
        provider.force_flush()
