"""Metrics that applications send by themselves with OpenTelemetry (OTLP over HTTP, as JSON). An address is service/metric.

Nothing is asked: the question is empty, and the answer is the JSON list of everything received since the last one."""
from . import web
from .answers import BadAnswer

NAME, KIND, NUMBERS = "OTLP", "push", 256
PATH = "/v1/metrics"
CUMULATIVE = (2, "AGGREGATION_TEMPORALITY_CUMULATIVE")


def cells(point):
    service, sign, metric = str(point.get("address")).partition("/")
    return [(service, metric)] if service and metric and "form" not in point else None


def questions(points):
    return [(None, points)]


def frame(number, unit, request):
    return b""


def only_reads(sent):
    return sent == b""


def fits(content):
    """Whether it is a request with metrics."""
    try:
        list(_numbers(content))
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    return isinstance(content, dict) and "resourceMetrics" in content


def _numbers(content):
    """((service, metric), time, value) of every gauge and every running total."""
    for resource in content.get("resourceMetrics", []):
        service = next((item["value"].get("stringValue") for item in resource.get("resource", {}).get("attributes", [])
                        if item["key"] == "service.name"), None)
        for scope in resource.get("scopeMetrics", []):
            for metric in scope.get("metrics", []):
                data = metric.get("gauge") or metric.get("sum") or {}
                if "sum" in metric and data.get("aggregationTemporality") not in CUMULATIVE:
                    continue
                for item in data.get("dataPoints", []):
                    value = item.get("asDouble", item.get("asInt"))  # whole numbers are sent as text
                    if value is not None:
                        yield (service, metric["name"]), int(item["timeUnixNano"]), float(value)


def values(answer, sent, points):
    newest = {}
    try:
        for content in web.read_json(answer):
            for key, at, value in _numbers(content):
                if at >= newest.get(key, (0, 0))[0]:
                    newest[key] = at, value
    except (AttributeError, KeyError, TypeError, ValueError):
        raise BadAnswer() from None
    return [newest.get(cells(point)[0], (0, None))[1] for point in points]
