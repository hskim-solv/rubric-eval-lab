"""Regression gate: a candidate prompt/model run must not fall below the baseline."""

from __future__ import annotations

from math import isfinite
from typing import Any

DEFAULT_TOLERANCES = {"exact_drop": 0.03, "qwk_drop": 0.05, "within1_drop": 0.02}


def compare(candidate: dict[str, Any], baseline: dict[str, Any], tolerances: dict[str, float] | None = None) -> dict[str, Any]:
    tol = {**DEFAULT_TOLERANCES, **(tolerances or {})}
    reasons: list[str] = []

    for tag, run in (("candidate", candidate), ("baseline", baseline)):
        if type(run.get("n")) is not int or run["n"] <= 0:
            reasons.append(f"{tag} has no verified sample count")
        if run.get("schema_invalid", 0) != 0:
            reasons.append(f"{tag} contains ungraded examples")
    if candidate.get("n") != baseline.get("n"):
        reasons.append("different numbers of scored examples")

    def metric(m: dict[str, Any], key: str) -> float | None:
        overall = m.get("overall")
        v = overall.get(key) if isinstance(overall, dict) else None
        lower = -1 if key == "qwk" else 0
        if type(v) not in (float, int) or not lower <= v <= 1 or not isfinite(v):
            return None
        return float(v)

    for key, tol_key in (("exact", "exact_drop"), ("within1", "within1_drop"), ("qwk", "qwk_drop")):
        c, b = metric(candidate, key), metric(baseline, key)
        if c is None or b is None:
            reasons.append(f"missing or invalid {key}")
            continue
        if c < b - tol[tol_key]:
            reasons.append(f"{key} dropped {b} -> {c} (tol {tol[tol_key]})")

    return {"passed": not reasons, "reasons": reasons, "candidate": candidate.get("overall"), "baseline": baseline.get("overall")}
