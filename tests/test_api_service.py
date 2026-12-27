import json

from fastapi.testclient import TestClient

from app import store, tracing
from app.main import app
from app.schemas import CriterionScore, JudgeOutput
from app.service import evaluate

ESSAY = (
    "I think every student should learn how to use AI wisely. First, AI helps us find ideas quickly. "
    "However, we must check if the answer is correct, because AI sometimes makes mistakes. "
    "Therefore, teachers should ask us to explain our own thinking. In conclusion, AI is a tool for thinking, not a replacement."
)


class SequencedJudge:
    def __init__(self, outputs):
        self.outputs = outputs
        self.calls = 0
        self.name = "test-sequence"

    async def score(self, essay, rubric, prompt_text):
        out = self.outputs[min(self.calls, len(self.outputs) - 1)]
        self.calls += 1
        return out


def _valid_json(scores=None):
    scores = scores or {"task_achievement": 4, "grammar": 3, "coherence": 4, "vocabulary": 3}
    return json.dumps({"criteria": [{"criterion_id": cid, "score": v, "rationale": "r", "evidence": ["student"]}
                                      for cid, v in scores.items()]})


def test_health_and_prompts(client):
    assert client.get("/health").json() == {"ok": True}
    ps = client.get("/v1/prompts").json()["prompts"]
    assert any(p["name"] == "rubric_judge" and p["label"] == "prod" for p in ps)


def test_evaluate_endpoint(client, tmp_path, monkeypatch):
    r = client.post("/v1/evaluate", json={"essay": ESSAY})
    assert r.status_code == 200
    body = r.json()
    assert body["prompt_version"] == "v1"
    assert body["prompt_label"] == "prod"
    assert len(body["criteria"]) == 4
    assert 0 <= body["overall"] <= 5
    assert body["prompt_sha256"]

    q = client.get("/v1/review/queue").json()["items"]
    assert any(it["request_id"] == body["request_id"] for it in q)

    rv = client.post(f"/v1/review/{body['request_id']}",
                     json={"reviewer": "kim", "criteria": {"task_achievement": 4}, "note": "ok"})
    assert rv.status_code == 200
    assert rv.json()["status"] == "reviewed"
    assert client.post("/v1/review/nope", json={"criteria": {}}).status_code == 404


def test_evaluate_stream_sse(client):
    with client.stream("POST", "/v1/evaluate/stream", json={"essay": ESSAY}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        text = "".join(resp.iter_text())
    assert text.count("event: criterion") == 4
    assert "event: done" in text


def test_invalid_then_repair_succeeds():
    judge = SequencedJudge(["not json", _valid_json()])
    res = __import__("asyncio").run(evaluate(ESSAY, judge=judge, save_review=False))
    assert judge.calls == 2
    assert res.flags == []
    assert len(res.criteria) == 4


def test_invalid_twice_goes_to_human_review():
    judge = SequencedJudge(["not json"])
    res = __import__("asyncio").run(evaluate(ESSAY, judge=judge, save_review=False))
    assert judge.calls == 2
    assert res.needs_human_review is True
    assert "json_parse_error" in res.flags
    assert res.criteria == []


def test_tracing_records_spans():
    tracing.LOCAL.spans.clear()
    judge = SequencedJudge([_valid_json()])
    __import__("asyncio").run(evaluate(ESSAY, judge=judge, save_review=False))
    names = tracing.LOCAL.names()
    assert "evaluate" in names and "judge.generate" in names and "judge.verify" in names
    assert all("duration_ms" in s for s in tracing.LOCAL.spans)


def test_rubric_404(client):
    assert client.post("/v1/evaluate", json={"essay": ESSAY, "rubric_id": "nope"}).status_code == 404
