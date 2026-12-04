import os
from dotenv import load_dotenv
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from agentguard.tools import fetch_runbook, query_metrics, search_logs

load_dotenv()

SYSTEM_PROMPT = """You are a Senior Site Reliability Engineer triaging a production alert.
Use your diagnostic tools (query_metrics, search_logs, fetch_runbook) to gather evidence before stating a root cause.
Be concise. Output:
1. Root Cause
2. Evidence Found
3. Immediate Mitigation"""

tools = [query_metrics, search_logs, fetch_runbook]
llm = ChatOpenAI(
    model="gpt-4o-mini",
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
    result = triage_agent.invoke({"messages": [("user", alert_text)]})
    tool_calls = [
        tc["name"]
        for msg in result["messages"]
        if getattr(msg, "tool_calls", None)
        for tc in msg.tool_calls
    ]
    return {
        "alert": alert_text,
        "tools_called": tool_calls,
        "final_diagnosis": result["messages"][-1].content,
    }


if __name__ == "__main__":
    sample_alert = "SEV-2: checkout-api p99 latency breached 4000ms SLO with rising 504 errors."
    output = run_triage(sample_alert)
    print("Tools called:", output["tools_called"])
    print("\nDiagnosis:\n", output["final_diagnosis"])
