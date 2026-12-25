"""Tracing adapter.

- If LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set, spans go to Langfuse via the
  official SDK (``langfuse`` package, optional dependency).
- Otherwise (no keys, offline CI) spans are kept in an in-process LocalRecorder so the
  same code path is exercised and tests can assert on span names/attributes.

The Langfuse branch has not been verified against a live Langfuse server in this repo yet
(no account key in the build environment). That is listed in the README checklist.
"""

from __future__ import annotations

import contextlib
import os
import time
from typing import Any


class LocalRecorder:
    def __init__(self) -> None:
        self.spans: list[dict[str, Any]] = []

    @contextlib.contextmanager
    def span(self, name: str, **attrs: Any):
        rec: dict[str, Any] = {"name": name, "attrs": dict(attrs), "status": "ok"}
        t0 = time.perf_counter()
        try:
            yield rec
        except Exception as exc:  # record then re-raise
            rec["status"] = "error"
            rec["error"] = repr(exc)
            raise
        finally:
            rec["duration_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            self.spans.append(rec)

    def names(self) -> list[str]:
        return [s["name"] for s in self.spans]


LOCAL = LocalRecorder()
_client: Any = None


def langfuse_enabled() -> bool:
    return bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))


@contextlib.contextmanager
def span(name: str, **attrs: Any):
    if langfuse_enabled():
        try:
            cm = _langfuse_span(name, attrs)
        except Exception:
            cm = None
        if cm is not None:
            with cm as obs:
                yield obs
            return
    with LOCAL.span(name, **attrs) as rec:
        yield rec


def _langfuse_span(name: str, attrs: dict[str, Any]):
    global _client
    from langfuse import Langfuse  # optional dependency

    if _client is None:
        _client = Langfuse()
    return _client.start_as_current_observation(as_type="span", name=name, metadata=attrs)


def flush() -> None:
    global _client
    if _client is not None:
        try:
            _client.flush()
        except Exception:
            pass
