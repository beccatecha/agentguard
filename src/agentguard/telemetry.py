"""OpenTelemetry tracer initialization and live SLI attribute recording."""

import os
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from agentguard.policy import LiveSLI

_INITIALIZED = False


def init_telemetry(service_name: str = "agentguard") -> trace.Tracer:
    global _INITIALIZED
    if not _INITIALIZED:
        endpoint = os.getenv(
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://localhost:6006/v1/traces"
        )
        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
        _INITIALIZED = True
    return trace.get_tracer(service_name)


def record_live_slis(span: trace.Span, sli: LiveSLI) -> None:
    """Attach bounded agent.sli.* attributes to the active root span."""
    raise NotImplementedError("Step 3: Attach LiveSLI fields to span attributes")
