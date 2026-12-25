"""Regression gate: a candidate prompt/model run must not fall below the baseline."""

from __future__ import annotations

from typing import Any

DEFAULT_TOLERANCES = {"exact_drop": 0.03, "qwk_drop": 0.05, "within1_drop": 0.02}


def compare(candidate: dict[str, Any], baseline: dict[str, Any], tolerances: dict[str, float] | None = None) -> dict[str, Any]:
    tol = {**DEFAULT_TOLERANCES, **(tolerances or {})}
    reasons: list[str] = []

    def metric(m: dict[str, Any], key: str) -> float | None:
        v = m.get("overall", {}).get(key)
        return None if v is None else float(v)

    for key, tol_key in (("exact", "exact_drop"), ("within1", "within1_drop"), ("qwk", "qwk_drop")):
        c, b = metric(candidate, key), metric(baseline, key)
        if c is None or b is None:
            continue
        if c < b - tol[tol_key]:
            reasons.append(f"{key} dropped {b} -> {c} (tol {tol[tol_key]})")

    return {"passed": not reasons, "reasons": reasons, "candidate": candidate.get("overall"), "baseline": baseline.get("overall")}
