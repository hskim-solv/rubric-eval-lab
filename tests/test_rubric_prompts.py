import json
import shutil

import pytest

from app import prompts
from app.prompts import get_prompt, promote
from app.rubric import RubricNotFound, list_rubrics, load_rubric


def test_rubric_loads_and_weights_sum_to_one():
    r = load_rubric("writing_k12_v1")
    assert r.id == "writing_k12_v1"
    assert len(r.criteria) == 4
    assert abs(sum(c.weight for c in r.criteria) - 1.0) < 1e-9
    assert "writing_k12_v1" in list_rubrics()
    with pytest.raises(RubricNotFound):
        load_rubric("nope")


def test_prompt_label_resolution_and_sha():
    prod = get_prompt("rubric_judge", label="prod")
    dev = get_prompt("rubric_judge", label="dev")
    assert prod.version == "v1" and dev.version == "v2"
    assert len(prod.sha256) == 64 and prod.sha256 != dev.sha256
    assert "{{essay}}" in prod.text
    meta = prod.meta()
    assert "text" not in meta and meta["schema_name"] == "judge_output_v1"


def test_promote_moves_label_and_archives_previous(tmp_path, monkeypatch):
    dst = tmp_path / "prompts"
    shutil.copytree(prompts.PROMPT_DIR if hasattr(prompts, "PROMPT_DIR") else prompts.ROOT / "prompts", dst)
    monkeypatch.setattr(prompts, "PROMPT_DIR", dst)
    monkeypatch.setattr(prompts, "MANIFEST_PATH", dst / "manifest.json")

    promote("rubric_judge", "v2", "prod")
    assert get_prompt("rubric_judge", label="prod").version == "v2"
    manifest = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["prompts"]["rubric_judge"]["versions"]["v1"]["label"] == "archived"
    with pytest.raises(KeyError):
        promote("rubric_judge", "v9")
