"""Which metrics each resource type has, read from files on each start."""
from dataclasses import dataclass
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, is_text, read_json, read_numbers

ABNORMAL = ("high", "low", "both")
SHOWS = ("condition", "demand", "state", "alarm", "report", "measure", "load")  # a measure raises no alert and explains none
SETTINGS = ("clock_ahead_s", "retention_days.metric", "retention_days.log", "retention_days.trace",
            "retention_days.event", "retention_days.forecast")


@dataclass(frozen=True)
class Metric:
    name: object  # text, or one text for each language
    unit: str
    interval: int  # seconds between two readings
    abnormal: str
    smallest_change: float
    shows: str
    limit: float | None  # for one resource, after its own fields have been used
    wear: dict | None = None  # rise_share, and the metrics load and running that the normal value depends on
    fixed: bool = False  # only the limit counts, not the usual values
    calculated: bool = False  # ACO calculates it, nobody sends it
    safety_limit: dict | None = None  # low and high, or one of them, and advice about what to do then

    def unsafe(self, value):
        found = self.safety_limit or {}
        return value < found.get("low", value) or value > found.get("high", value)


class Metrics:
    """types: resource type -> metric -> definition as in the file."""

    def __init__(self, folder, graph):
        problems = []
        self.types = {}
        for path in sorted((Path(folder) / "metrics").glob("*.json")):
            content = read_json(path, problems)
            if content is None:
                continue
            wrong = self._wrong(path.stem, content, graph.types.resources)
            problems += [problem("refused.bad_type_file", file=path.name, item=item) for item in wrong]
            self.types[path.stem] = content
        self.settings = read_numbers(Path(folder) / "analysis.json", SETTINGS, problems)
        if problems:
            raise Refused(*problems)

    @staticmethod
    def _wrong(kind, content, types):
        if kind not in types or not isinstance(content, dict):
            return [kind]
        wrong = []
        for name, metric in content.items():
            if not isinstance(metric, dict):
                wrong.append(name)
                continue
            limit = metric.get("limit", 0)
            if isinstance(limit, dict):
                field = types[kind]["fields"].get(limit.get("field"), {})
                fits = field.get("kind") == "number" and is_number(limit.get("share"))
            else:
                fits = is_number(limit)
            checks = {"name": is_text(metric.get("name")), "unit": is_text(metric.get("unit")),
                      "interval_s": isinstance(metric.get("interval_s"), int) and metric["interval_s"] > 0,
                      "abnormal": metric.get("abnormal") in ABNORMAL, "limit": fits,
                      "shows": metric.get("shows", "condition") in SHOWS,
                      "smallest_change": is_number(metric.get("smallest_change")) and metric["smallest_change"] >= 0}
            only = types[kind]["fields"].get(metric.get("only_with"), {})
            checks["only_with"] = "only_with" not in metric or only.get("kind") == "boolean"
            checks["calculated"] = isinstance(metric.get("calculated", False), bool)
            checks["wear"] = "wear" not in metric or Metrics._wears(metric, content)
            safety = metric.get("safety_limit", {"low": 0})
            checks["safety_limit"] = isinstance(safety, dict) and bool({"low", "high"} & set(safety)) \
                and set(safety) <= {"low", "high", "advice"} and is_text(safety.get("advice", "–")) \
                and all(is_number(safety[name]) for name in ("low", "high") if name in safety)
            checks["fixed"] = isinstance(metric.get("fixed", False), bool) and not (
                metric.get("fixed") and ("limit" not in metric or "wear" in metric))
            wrong += [f"{name}.{item}" for item, right in checks.items() if not right]
        return wrong

    @staticmethod
    def _wears(metric, others):
        """Wear needs a limit in one direction. Load and running are other metrics of the same type."""
        wear = metric["wear"]
        if not isinstance(wear, dict) or not set(wear) <= {"rise_share", "load", "running"}:
            return False
        running = wear.get("running", {"metric": wear.get("load"), "above": 0})
        return (is_number(wear.get("rise_share")) and wear["rise_share"] > 0 and "limit" in metric
                and metric.get("abnormal") in ("high", "low") and metric.get("shows", "condition") == "condition"
                and isinstance(running, dict) and is_number(running.get("above"))
                and all(name is None or name in others for name in (wear.get("load"), running.get("metric"))))

    def of(self, resource):
        """The metrics of a resource, as Graph.show gives it."""
        return {name: self._metric(metric, resource["fields"])
                for name, metric in self.types.get(resource["type"], {}).items()
                if "only_with" not in metric or resource["fields"].get(metric["only_with"])}

    @staticmethod
    def _metric(metric, fields):
        limit = metric.get("limit")
        if isinstance(limit, dict):
            limit = fields[limit["field"]] * limit["share"] if fields.get(limit["field"]) is not None else None
        return Metric(metric["name"], metric["unit"], metric["interval_s"], metric["abnormal"],
                      metric["smallest_change"], metric.get("shows", "condition"), limit, metric.get("wear"),
                      metric.get("fixed", False), metric.get("calculated", False), metric.get("safety_limit"))
