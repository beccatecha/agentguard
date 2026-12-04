import os
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from openinference.instrumentation.langchain import LangChainInstrumentor

_INITIALIZED = False


def init_telemetry(service_name: str = "agentguard-triage") -> trace.Tracer:
    global _INITIALIZED
    if not _INITIALIZED:
        endpoint = os.getenv(
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "http://localhost:6006/v1/traces"
        )
        resource = Resource.create(
            {
                "service.name": service_name,
                "service.version": "0.1.0",
                "deployment.environment": os.getenv("ENV", "local"),
            }
        )
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        LangChainInstrumentor().instrument(tracer_provider=provider)
        _INITIALIZED = True

    return trace.get_tracer(service_name)
