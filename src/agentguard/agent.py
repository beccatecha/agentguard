"""Minimal LangGraph SRE triage agent skeleton."""

import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import MessagesState

load_dotenv()

SYSTEM_PROMPT = """TODO (Step 2): Engineer your SRE triage system prompt here."""


def build_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("MODEL_ID", "gpt-4o-mini"),
        temperature=0,
        api_key=os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_API_BASE") or None,
    )


def run_triage(alert_text: str) -> dict:
    """Execute one guarded triage run and return structured output + LiveSLI."""
    raise NotImplementedError("Step 2: Wire LangGraph reason -> tools -> guardrail loop")
