from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
RUBRIC_DIR = Path(os.environ.get("RUBRIC_DIR", ROOT / "rubrics"))


class Criterion(BaseModel):
    id: str
    name: str
    weight: float = Field(gt=0)
    description: str = ""
    descriptors: dict[int, str] = Field(default_factory=dict)


class Rubric(BaseModel):
    id: str
    task_type: str = "writing"
    title: str
    version: int = 1
    min_score: int = 0
    max_score: int = 5
    pass_threshold: int = 3
    criteria: list[Criterion]


class RubricNotFound(KeyError):
    pass


def load_rubric(rubric_id: str) -> Rubric:
    path = RUBRIC_DIR / f"{rubric_id}.yaml"
    if not path.exists():
        raise RubricNotFound(rubric_id)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    rubric = Rubric.model_validate(data)
    if rubric.id != rubric_id:
        raise ValueError(f"rubric id mismatch: file {path.name} has {rubric.id!r}")
    return rubric


def list_rubrics() -> list[str]:
    return sorted(p.stem for p in RUBRIC_DIR.glob("*.yaml"))
