from app.gate import compare
from app.metrics import aggregate, exact_rate, pass_f1, quadratic_weighted_kappa, within_one_rate


def test_qwk_identical_is_one():
    y = [0, 1, 2, 3, 4, 5]
    assert quadratic_weighted_kappa(y, y) == 1.0
    assert exact_rate(y, y) == 1.0
    assert within_one_rate(y, y) == 1.0


def test_qwk_and_rates_simple():
    yt = [1, 2, 3, 4, 5]
    yp = [1, 2, 3, 4, 5]
    assert exact_rate(yt, yp) == 1.0
    yp2 = [1, 2, 3, 4, 4]
    assert exact_rate(yt, yp2) == 0.8
    assert within_one_rate(yt, yp2) == 1.0
    assert quadratic_weighted_kappa(yt, yp2) > 0.9


def test_pass_f1():
    yt = [3, 4, 2, 1, 5]
    yp = [3, 4, 3, 2, 5]
    out = pass_f1(yt, yp, 3)
    # tp=3, fp=1, fn=0
    assert out["tp"] == 3 and out["fp"] == 1 and out["fn"] == 0
    assert round(out["precision"], 2) == 0.75
    assert out["recall"] == 1.0


def test_aggregate_and_gate():
    pairs = [
        ({"a": 3, "b": 3}, {"a": 3, "b": 3}),
        ({"a": 4, "b": 2}, {"a": 4, "b": 2}),
        ({"a": 2, "b": 5}, {"a": 2, "b": 4}),
    ]
    m = aggregate(pairs)
    assert m["n"] == 3
    assert 0.0 <= m["overall"]["qwk"] <= 1.0
    assert "pass" in m["criteria"]["a"]

    same = compare(m, m)
    assert same["passed"] is True

    worse = {"overall": {"exact": 0.0, "within1": 0.0, "qwk": 0.0}}
    res = compare(worse, m)
    assert res["passed"] is False and len(res["reasons"]) >= 1
