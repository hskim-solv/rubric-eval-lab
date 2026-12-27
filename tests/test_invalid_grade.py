"""A failed grade must not look like a real zero, including on the SSE path."""
import asyncio
import json

import pytest

from app import service


def batch():
    return [{"criterion_id": cid, "score": 0, "evidence": ["practice"]}
            for cid in ("task_achievement", "grammar", "coherence", "vocabulary")]


class Judge:
    name = "fake"

    def __init__(self, *frames):
        self.frames = frames
        self.calls = 0

    async def score(self, *_):
        rows = self.frames[min(self.calls, len(self.frames) - 1)]
        self.calls += 1
        return json.dumps({"criteria": rows})


def play(judge):
    return asyncio.run(service.evaluate("A short practice essay.", judge=judge, save_review=False))


@pytest.mark.parametrize("change", [
    {"score": True}, {"score": 6}, {"criterion_id": None},
    {"criterion_id": ["grammar"]}, {"evidence": 3},
    {"evidence": ["invented quote"]}, {"evidence": []},
])
def test_invalid_stays_ungraded(change):
    rows = batch()
    rows[1].update(change)
    judge = Judge(rows)
    result = play(judge)
    assert result.overall is None and result.criteria == []
    assert result.flags and result.needs_human_review and judge.calls == 2


@pytest.mark.parametrize("rev", [True, False])
def test_conflicting_duplicates_fail_in_any_order(rev):
    rows = batch()
    rows.append(dict(rows[0], score=5))
    result = play(Judge(rows[::-1] if rev else rows))
    assert result.overall is None and "duplicate_criterion" in result.flags


def test_repair_can_give_a_real_zero():
    judge = Judge(batch()[:-1], batch())
    result = play(judge)
    assert judge.calls == 2 and result.overall == 0 and not result.flags
    assert len(result.criteria) == 4


def test_api_and_stream_withhold_after_repair(client, monkeypatch):
    monkeypatch.setattr(service, "default_judge", lambda: Judge([]))
    req = {"essay": "A short practice essay for the class."}
    normal = client.post("/v1/evaluate", json=req).raise_for_status().json()
    sse = client.post("/v1/evaluate/stream", json=req).raise_for_status().text
    assert "event: criterion" not in sse
    end = json.loads(sse.split("event: done\ndata: ")[1])
    for record in (normal, end):
        assert record["overall"] is None and record["needs_human_review"]
    queue = client.get("/v1/review/queue").json()["items"]
    assert {normal["request_id"], end["request_id"]} <= {r["request_id"] for r in queue}


@pytest.mark.parametrize("mutation", [
    {"n": 0}, {"n": 1}, {"schema_invalid": 1}, {"overall": {}},
    {"overall": {"exact": 1, "within1": 1, "qwk": float("nan")}},
])
def test_excluding_bad_grades_does_not_pass_the_gate(mutation):
    from app.gate import compare
    baseline = {"overall": {"exact": 1, "within1": 1, "qwk": 1}, "n": 2}
    assert not compare({**baseline, **mutation}, baseline)["passed"]
