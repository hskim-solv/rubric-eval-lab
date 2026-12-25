"""LLM judge adapters and output verification (generation -> verify -> repair loop helpers)."""

from __future__ import annotations

import json
import os
import re
from typing import Protocol

from .rubric import Rubric
from .schemas import CriterionScore, JudgeOutput


class Judge(Protocol):
    name: str

    async def score(self, essay: str, rubric: Rubric, prompt_text: str) -> str: ...


def render_prompt(prompt_text: str, rubric: Rubric, essay: str) -> str:
    rubric_json = json.dumps(
        {"id": rubric.id, "min_score": rubric.min_score, "max_score": rubric.max_score,
         "criteria": [c.model_dump() for c in rubric.criteria]},
        ensure_ascii=False,
    )
    return (
        prompt_text.replace("{{rubric_json}}", rubric_json)
        .replace("{{min_score}}", str(rubric.min_score))
        .replace("{{max_score}}", str(rubric.max_score))
        .replace("{{essay}}", essay)
    )


class OpenAICompatibleJudge:
    """Calls an OpenAI-compatible /chat/completions endpoint (OPENAI_BASE_URL, OPENAI_API_KEY, LLM_MODEL).

    Kept opt-in: without OPENAI_API_KEY the app never calls a paid endpoint.
    """

    def __init__(self, model: str | None = None, base_url: str | None = None, api_key: str | None = None):
        self.model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.name = f"openai-compatible:{self.model}"

    async def score(self, essay: str, rubric: Rubric, prompt_text: str) -> str:
        import httpx

        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "user", "content": render_prompt(prompt_text, rubric, essay)}],
        }
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]


class StubJudge:
    """Deterministic, offline judge used in tests and in the golden-set CI run.

    It is a stand-in for the LLM call: the same essay always gets the same JSON string,
    shaped exactly like a real judge output, so the verifier / metrics / gate can be tested
    without network or API keys.
    """

    name = "stub-deterministic-v1"

    async def score(self, essay: str, rubric: Rubric, prompt_text: str) -> str:
        words = re.findall(r"[A-Za-z']+", essay)
        n_words = len(words)
        sentences = [s for s in re.split(r"[.!?]+", essay) if s.strip()]
        unique_ratio = len({w.lower() for w in words}) / n_words if n_words else 0.0
        connectors = sum(1 for w in ("however", "because", "although", "first", "then", "finally", "also", "but", "so")
                         if f" {w} " in f" {essay.lower()} ")
        lower_i = len(re.findall(r"\bi\b", essay))

        def clamp(x: float) -> int:
            return max(0, min(5, int(round(x))))

        ta = 1 if n_words < 25 else 2 if n_words < 45 else 3 if n_words < 75 else 4 if n_words < 120 else 5
        gram = 4 - (1 if lower_i > 0 else 0) - (1 if any("  " in s for s in sentences) else 0)
        coh = 1 if len(sentences) < 2 else min(5, 1 + len(sentences) // 3 + connectors)
        voc = clamp(1 + unique_ratio * 6)
        scores = {"task_achievement": clamp(ta), "grammar": clamp(gram), "coherence": clamp(coh), "vocabulary": clamp(voc)}
        out = {"criteria": [
            {"criterion_id": c.id, "score": scores.get(c.id, 2),
             "rationale": f"stub heuristic score for {c.id}", "evidence": [w for w in essay.split()[:3]]}
            for c in rubric.criteria
        ]}
        return json.dumps(out, ensure_ascii=False)


def parse_and_verify(raw: str, rubric: Rubric) -> tuple[JudgeOutput | None, list[str]]:
    """Parse the judge's JSON and check it against the rubric contract.

    Returns (output, flags). ``output`` is None when the output cannot be used at all.
    """
    flags: list[str] = []
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", text).strip()
    try:
        data = json.loads(text)
    except Exception:
        return None, ["json_parse_error"]
    if not isinstance(data, dict) or not isinstance(data.get("criteria"), list):
        return None, ["schema_violation"]

    expected = [c.id for c in rubric.criteria]
    got = [c.get("criterion_id") for c in data["criteria"] if isinstance(c, dict)]
    missing = [cid for cid in expected if cid not in got]
    extra = [cid for cid in got if cid not in expected]
    if missing:
        flags.append("missing_criterion:" + ",".join(missing))
    if extra:
        flags.append("unknown_criterion:" + ",".join(extra))

    clean: list[CriterionScore] = []
    for c in data["criteria"]:
        if not isinstance(c, dict):
            flags.append("criterion_not_object")
            continue
        cid = c.get("criterion_id")
        if cid not in expected:
            continue
        score = c.get("score")
        if not isinstance(score, int) or isinstance(score, bool) or not (rubric.min_score <= score <= rubric.max_score):
            flags.append(f"score_out_of_range:{cid}")
            continue
        clean.append(CriterionScore(
            criterion_id=cid,
            score=score,
            rationale=str(c.get("rationale", ""))[:500],
            evidence=[str(e)[:200] for e in (c.get("evidence") or [])][:5],
        ))
    if missing:
        return None, flags
    return JudgeOutput(criteria=clean), flags


def default_judge() -> Judge:
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAICompatibleJudge()
    return StubJudge()
