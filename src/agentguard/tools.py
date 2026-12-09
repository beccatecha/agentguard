from langchain_core.tools import tool


@tool
def query_metrics(service: str, metric: str) -> dict:
    """Query time-series metrics (latency_p99, error_rate, db_pool_saturation, memory_utilization, tls_handshake_errors) for a service."""
    mock_data = {
        "checkout-api": {
            "latency_p99": "4200ms (baseline: 180ms)",
            "error_rate": "14.2% (HTTP 504)",
            "db_pool_saturation": "100% (50/50 active connections)",
        },
        "payment-worker": {
            "latency_p99": "950ms (baseline: 210ms)",
            "error_rate": "22.8% (HTTP 429 Upstream Rate Limit)",
        },
        "auth-service": {
            "memory_utilization": "98.4% (3.94Gi / 4.00Gi limit)",
            "error_rate": "6.5% (HTTP 502 Bad Gateway)",
            "latency_p99": "620ms (baseline: 95ms)",
        },
        "search-indexer": {
            "tls_handshake_errors": "100% failed handshakes to elastic-cluster-prod",
            "error_rate": "41.0% (connection reset / x509)",
        },
    }
    return mock_data.get(service, {"status": "no anomalous metrics found"})


@tool
def search_logs(service: str, query: str) -> list[str]:
    """Search recent error logs for a service."""
    mock_logs = {
        "checkout-api": [
            (
                "2026-12-04T20:11:02Z ERROR [checkout-api] Timeout waiting for"
                " connection from pool 'orders-primary' after 3000ms"
            ),
            (
                "2026-12-04T20:11:04Z WARN  [checkout-api] Retry attempt 3/3"
                " failed for POST /v1/orders"
            ),
        ],
        "payment-worker": [
            (
                "2026-12-04T20:14:10Z ERROR [payment-worker] Stripe API returned"
                " HTTP 429: rate_limit_exceeded on /v1/charges"
            ),
            (
                "2026-12-04T20:14:12Z WARN  [payment-worker] Exponential backoff"
                " queue depth exceeded 1200 jobs"
            ),
        ],
        "auth-service": [
            (
                "2026-12-04T20:18:45Z CRITICAL [auth-service] OOMKilled: Container"
                " exceeded 4Gi memory limit after deploy v2.14.0"
            ),
            (
                "2026-12-04T20:18:47Z ERROR [auth-service] Unbounded session"
                " cache growth detected in token_validator.py"
            ),
        ],
        "search-indexer": [
            (
                "2026-12-04T20:22:01Z ERROR [search-indexer] TLS handshake"
                " failed: x509: certificate has expired or is not yet valid"
                " (CN=elastic-cluster-prod)"
            ),
            (
                "2026-12-04T20:22:05Z WARN  [search-indexer] Bulk indexing paused"
                " due to upstream TLS verification failure"
            ),
        ],
    }
    return mock_logs.get(service, ["No matching error logs."])


@tool
def fetch_runbook(alert_type: str) -> str:
    """Fetch SOP runbook for alert_type: 'db_pool_exhaustion', 'upstream_rate_limit', 'oom_memory_leak', or 'tls_cert_expiry'."""
    runbooks = {
        "db_pool_exhaustion": (
            "1. Check active DB connections on orders-primary. 2. Verify if a"
            " recent deploy altered connection pool max_lifetime or leaked"
            " transactions. 3. Mitigate via pgbouncer pool reset or rollback."
        ),
        "upstream_rate_limit": (
            "1. Enable adaptive token-bucket throttling on payment-worker."
            " 2. Drain retry queue with jittered backoff. 3. Request burst quota"
            " increase from payment processor."
        ),
        "oom_memory_leak": (
            "1. Roll back recent auth-service deployment (v2.14.0) to restore"
            " stable heap baseline. 2. Capture heap profile before pod"
            " termination. 3. Enforce TTL eviction on session cache."
        ),
        "tls_cert_expiry": (
            "1. Trigger cert-manager renewal for elastic-cluster-prod leaf"
            " certificate. 2. Reload TLS secret on search-indexer pods. 3. Verify"
            " chain validity via openssl s_client."
        ),
    }
    return runbooks.get(
        alert_type,
        "Generic triage: correlate metrics spike with recent deploys.",
    )
