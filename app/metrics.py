"""Agreement metrics for rubric scores: exact / within-1, quadratic weighted kappa, pass F1."""

from __future__ import annotations


def quadratic_weighted_kappa(y_true: list[int], y_pred: list[int], min_rating: int = 0, max_rating: int = 5) -> float:
    n = max_rating - min_rating + 1
    O = [[0] * n for _ in range(n)]
    for a, b in zip(y_true, y_pred):
        O[int(a) - min_rating][int(b) - min_rating] += 1
    total = sum(sum(row) for row in O)
    if total == 0:
        return 0.0
    hist_true = [sum(O[i][j] for j in range(n)) for i in range(n)]
    hist_pred = [sum(O[i][j] for i in range(n)) for j in range(n)]
    num = den = 0.0
    for i in range(n):
        for j in range(n):
            w = ((i - j) ** 2) / ((n - 1) ** 2)
            e = hist_true[i] * hist_pred[j] / total
            num += w * O[i][j]
            den += w * e
    return 1.0 if den == 0 else 1.0 - num / den


def exact_rate(y_true: list[int], y_pred: list[int]) -> float:
    return sum(a == b for a, b in zip(y_true, y_pred)) / len(y_true) if y_true else 0.0


def within_one_rate(y_true: list[int], y_pred: list[int]) -> float:
    return sum(abs(a - b) <= 1 for a, b in zip(y_true, y_pred)) / len(y_true) if y_true else 0.0


def pass_f1(y_true: list[int], y_pred: list[int], threshold: int = 3) -> dict[str, float | int | None]:
    """Binary F1 where pass = score >= threshold."""
    tp = sum(a >= threshold and b >= threshold for a, b in zip(y_true, y_pred))
    fp = sum(a < threshold and b >= threshold for a, b in zip(y_true, y_pred))
    fn = sum(a >= threshold and b < threshold for a, b in zip(y_true, y_pred))
    if tp + fp + fn == 0:
        return {"precision": None, "recall": None, "f1": None, "tp": 0, "fp": 0, "fn": 0}
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn}


def aggregate(pairs: list[tuple[dict[str, int], dict[str, int]]], threshold: int = 3) -> dict:
    """pairs: list of (human_scores_by_criterion, judge_scores_by_criterion)."""
    if not pairs:
        return {"n": 0}
    criteria = sorted(pairs[0][0].keys())
    out: dict = {"n": len(pairs), "criteria": {}}

    h_overall, p_overall = [], []
    for h, p in pairs:
        h_overall.append(round(sum(h.values()) / len(h)))
        p_overall.append(round(sum(p.values()) / len(p)))
    out["overall"] = {
        "exact": round(exact_rate(h_overall, p_overall), 4),
        "within1": round(within_one_rate(h_overall, p_overall), 4),
        "qwk": round(quadratic_weighted_kappa(h_overall, p_overall), 4),
    }
    for cid in criteria:
        yt = [h[cid] for h, _ in pairs]
        yp = [p[cid] for _, p in pairs]
        out["criteria"][cid] = {
            "exact": round(exact_rate(yt, yp), 4),
            "within1": round(within_one_rate(yt, yp), 4),
            "qwk": round(quadratic_weighted_kappa(yt, yp), 4),
            "pass": pass_f1(yt, yp, threshold),
        }
    return out
