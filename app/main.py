from __future__ import annotations

import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from . import prompts, store
from .rubric import list_rubrics, load_rubric, RubricNotFound
from .schemas import EvaluationRequest, EvaluationResponse, HumanReview
from .service import evaluate

app = FastAPI(title="rubric-eval-lab", version="0.1.0")


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.get("/v1/rubrics")
async def rubrics() -> dict:
    return {"rubrics": list_rubrics()}


@app.get("/v1/rubrics/{rubric_id}")
async def rubric_detail(rubric_id: str) -> dict:
    try:
        return load_rubric(rubric_id).model_dump()
    except RubricNotFound:
        raise HTTPException(status_code=404, detail="rubric not found")


@app.get("/v1/prompts")
async def prompt_list() -> dict:
    return {"prompts": prompts.list_prompts()}


@app.post("/v1/evaluate", response_model=EvaluationResponse)
async def evaluate_endpoint(req: EvaluationRequest) -> EvaluationResponse:
    try:
        return await evaluate(req.essay, req.rubric_id, req.prompt_label, req.prompt_version)
    except RubricNotFound:
        raise HTTPException(status_code=404, detail="rubric not found")
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/v1/evaluate/stream")
async def evaluate_stream(req: EvaluationRequest):
    """Server-Sent Events: start -> one event per criterion -> done (async handler, streamed body)."""

    async def gen():
        yield "event: start\ndata: " + json.dumps({"rubric_id": req.rubric_id}) + "\n\n"
        result = await evaluate(req.essay, req.rubric_id, req.prompt_label, req.prompt_version)
        for c in result.criteria:
            yield "event: criterion\ndata: " + c.model_dump_json() + "\n\n"
        yield "event: done\ndata: " + result.model_dump_json() + "\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/v1/review/queue")
async def review_queue(status: str = "pending", limit: int = 50) -> dict:
    return {"items": store.list_queue(status=status, limit=limit)}


@app.post("/v1/review/{request_id}")
async def review_submit(request_id: str, human: HumanReview) -> dict:
    ok = store.add_review(request_id, human.model_dump())
    if not ok:
        raise HTTPException(status_code=404, detail="request_id not found")
    return {"ok": True, "request_id": request_id, "status": "reviewed"}
