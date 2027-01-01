"""Keep inference telemetry independent for concurrent job attempts."""

from contextvars import ContextVar

calls = ContextVar("calls", default=None)


def record(name, tokens, seconds):
    rows = calls.get()
    if rows is not None:
        rows.append({"model": name, "tokens": tokens, "seconds": seconds, "provider_usd": 0})
