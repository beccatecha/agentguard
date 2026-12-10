"""Core Pydantic contracts for AgentGuard runtime policies and live SLIs."""

from pydantic import BaseModel, ConfigDict, Field


class GuardrailPolicy(BaseModel):
    """Deterministic runtime safety and cost limits."""

    model_config = ConfigDict(frozen=True)

    max_tool_tokens: int = Field(default=800, ge=100)
    head_tokens: int = Field(default=200, ge=50)
    tail_tokens: int = Field(default=600, ge=50)
    max_duplicate_calls: int = Field(default=2, ge=1)
    max_loops: int = Field(default=5, ge=1)
    max_cost_usd: float = Field(default=0.05, gt=0.0)


class LiveSLI(BaseModel):
    """Service Level Indicators recorded on every live agent execution."""

    status: str  # "ok" | "degraded"
    cost_usd: float
    latency_ms: float
    token_burn: int
    loop_count: int
    circuit_tripped: bool
    trip_reason: str = ""
