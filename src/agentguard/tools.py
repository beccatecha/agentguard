from langchain_core.tools import tool


@tool
def query_metrics(service: str, metric: str) -> dict:
    """Query time-series metrics (latency_p99, error_rate, db_pool_saturation) for a service."""
    mock_data = {
        "checkout-api": {
            "latency_p99": "4200ms (baseline: 180ms)",
            "error_rate": "14.2% (HTTP 504)",
            "db_pool_saturation": "100% (50/50 active connections)",
        }
    }
    return mock_data.get(service, {"status": "no anomalous metrics found"})


@tool
def search_logs(service: str, query: str) -> list[str]:
    """Search recent error logs for a service."""
    if service == "checkout-api":
        return [
            "2026-12-04T20:11:02Z ERROR [checkout-api] Timeout waiting for connection from pool 'orders-primary' after 3000ms",
            "2026-12-04T20:11:04Z WARN  [checkout-api] Retry attempt 3/3 failed for POST /v1/orders",
        ]
    return ["No matching error logs."]


@tool
def fetch_runbook(alert_type: str) -> str:
    """Fetch standard operating procedure runbook for an alert category."""
    runbooks = {
        "db_pool_exhaustion": (
            "1. Check active DB connections on orders-primary. "
            "2. Verify if a recent deploy altered connection pool max_lifetime or leaked transactions. "
            "3. Mitigate via pgbouncer pool reset or rollback."
        )
    }
    return runbooks.get(
        alert_type, "Generic triage: correlate metrics spike with recent deploys."
    )
