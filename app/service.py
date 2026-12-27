from __future__ import annotations

import uuid

from . import store, tracing
from .judge import Judge, default_judge, parse_and_verify
from .prompts import get_prompt
from .rubric import load_rubric
from .schemas import CriterionScore, EvaluationResponse


def _weighted_overall(rubric, criteria: list[CriterionScore]) -> float:
    by_id = {c.criterion_id: c.score for c in criteria}
    weights = {c.id: c.weight for c in rubric.criteria}
    used = [cid for cid in by_id if cid in weights]
    total_w = sum(weights[cid] for cid in used)
    if not total_w:
        return 0.0
    return round(sum(by_id[cid] * weights[cid] for cid in used) / total_w, 2)


async def evaluate(
    essay: str,
    rubric_id: str = "writing_k12_v1",
    prompt_label: str = "prod",
    prompt_version: str | None = None,
    judge: Judge | None = None,
    request_id: str | None = None,
    save_review: bool = True,
) -> EvaluationResponse:
    request_id = request_id or uuid.uuid4().hex[:12]
    rubric = load_rubric(rubric_id)
    prompt = get_prompt("rubric_judge", version=prompt_version, label=prompt_label)
    judge = judge or default_judge()

    flags: list[str] = []
    output = None
    with tracing.span("evaluate", request_id=request_id, rubric_id=rubric_id,
                      prompt_version=prompt.version, prompt_label=prompt.label):
        with tracing.span("judge.generate", model=judge.name):
            raw = await judge.score(essay, rubric, prompt.text)
        with tracing.span("judge.verify"):
            output, flags = parse_and_verify(raw, rubric, essay)
        if output is None:
            # one repair attempt: ask again with an explicit reminder about the JSON contract
            with tracing.span("judge.repair"):
                raw = await judge.score(essay, rubric, prompt.text + "\n\nReturn each criterion exactly once, with 1-5 verbatim essay excerpts (1-200 characters each). Return valid JSON only.")
                output, flags = parse_and_verify(raw, rubric, essay)

    if output is None:
        result = EvaluationResponse(
            request_id=request_id, rubric_id=rubric_id, prompt_name=prompt.name,
            prompt_version=prompt.version, prompt_sha256=prompt.sha256, prompt_label=prompt.label,
            change_class=prompt.change_class, model=judge.name, criteria=[],
            overall=None, flags=flags or ["judge_failed"], needs_human_review=True,
        )
    else:
        borderline = any(c.score == rubric.pass_threshold - 1 for c in output.criteria)
        result = EvaluationResponse(
            request_id=request_id, rubric_id=rubric_id, prompt_name=prompt.name,
            prompt_version=prompt.version, prompt_sha256=prompt.sha256, prompt_label=prompt.label,
            change_class=prompt.change_class, model=judge.name,
            criteria=output.criteria,
            overall=_weighted_overall(rubric, output.criteria),
            flags=flags,
            needs_human_review=bool(flags) or borderline,
        )

    if save_review:
        store.save_pending(request_id, essay, result.model_dump())
    tracing.flush()
    return result
