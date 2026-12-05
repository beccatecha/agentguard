from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from agentguard.agent import run_triage
from agentguard.telemetry import init_telemetry

init_telemetry()
app = FastAPI(title="AgentGuard Triage Service", version="0.1.0")


class AlertRequest(BaseModel):
    alert_text: str = Field(
        ..., min_length=5, description="Incoming production alert payload"
    )


class TriageResponse(BaseModel):
    alert: str
    status: str = "ok"
    tools_called: list[str]
    loop_count: int
    token_burn: int
    cost_usd: float
    latency_ms: float
    final_diagnosis: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/triage", response_model=TriageResponse)
def triage_endpoint(payload: AlertRequest) -> dict:
    try:
        return run_triage(payload.alert_text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
