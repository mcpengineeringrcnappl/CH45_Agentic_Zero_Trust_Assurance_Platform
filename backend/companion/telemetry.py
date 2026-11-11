import json
import logging
import os
import time

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource

from .config import PROFILE


class Telemetry:
    def __init__(self):
        endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").rstrip("/")
        resource = Resource.create({"service.name": f"mcp-chapter-{PROFILE['chapter']}"})
        self.traces = TracerProvider(resource=resource)
        self.tracer = self.traces.get_tracer("mcp-companions", "1.0")
        readers = []
        if endpoint:
            from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            self.traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint + "/v1/traces")))
            readers.append(PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=endpoint + "/v1/metrics"), export_interval_millis=1000))
        self.reader = InMemoryMetricReader()
        readers.append(self.reader)
        self.meters = MeterProvider(metric_readers=readers, resource=resource)
        meter = self.meters.get_meter("mcp-companions")
        self.counter = meter.create_counter("companion.http.requests")
        self.latency = meter.create_histogram("companion.http.duration", unit="ms")

    async def observe(self, request, call_next):
        started = time.monotonic()
        with self.tracer.start_as_current_span("http.request") as span:
            request.state.trace_id = format(span.get_span_context().trace_id, "032x")
            response = await call_next(request)
            route = request.scope.get("route")
            labels = {"route": route.path if route else "unmatched", "method": request.method, "status": response.status_code}
            self.counter.add(1, labels)
            self.latency.record((time.monotonic() - started) * 1000, labels)
            response.headers["X-Correlation-ID"] = request.state.trace_id
            response.headers["Cache-Control"] = "no-store"
            logging.getLogger("uvicorn.error").info(json.dumps({"event": "request.complete", **labels, "trace_id": request.state.trace_id}))
            return response

    def metrics(self):
        result = []
        data = self.reader.get_metrics_data()
        for resource in data.resource_metrics if data else []:
            for scope in resource.scope_metrics:
                for metric in scope.metrics:
                    result.append({"name": metric.name, "unit": metric.unit, "points": [{"labels": dict(point.attributes), "value": getattr(point, "value", None), "count": getattr(point, "count", None), "sum": getattr(point, "sum", None)} for point in metric.data.data_points]})
        return result