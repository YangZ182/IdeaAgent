"""Per-request API call metrics and persistence."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

CALL_METRICS = ContextVar("ideaagent_call_metrics", default=None)
CALL_PURPOSE = ContextVar("ideaagent_call_purpose", default="planning")


@contextmanager
def track_calls(folder, read_json, replace_json):
    records = []
    token = CALL_METRICS.set(records)
    purpose = CALL_PURPOSE.set("planning")
    try:
        yield
    finally:
        CALL_METRICS.reset(token)
        CALL_PURPOSE.reset(purpose)
        path = folder / "api_usage.json"
        previous = read_json(path, {"runs": []})
        previous["runs"].append({"at": datetime.now(timezone.utc).isoformat(), "requests": records})
        replace_json(path, previous)
