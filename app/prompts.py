"""PromptOps: versioned prompt files with a manifest (label, change class, JSON-schema contract).

Naming rule: <task>_<role>, version key vN. Label is one of prod / dev / archived,
and only one version per prompt may carry the ``prod`` label.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT_DIR = Path(os.environ.get("PROMPT_DIR", ROOT / "prompts"))
MANIFEST_PATH = PROMPT_DIR / "manifest.json"

CHANGE_CLASSES = {"initial", "minor", "major"}
SCHEMAS = {"judge_output_v1"}


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    label: str
    change_class: str
    schema_name: str
    text: str
    sha256: str

    def meta(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


def _load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _save_manifest(data: dict) -> None:
    MANIFEST_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _build(name: str, version: str, entry: dict, prompt_dir: Path | None = None) -> Prompt:
    base = prompt_dir or PROMPT_DIR
    rel = entry["file"]
    text = (base / rel).read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return Prompt(
        name=name,
        version=version,
        label=entry.get("label", "dev"),
        change_class=entry.get("change_class", "minor"),
        schema_name=entry.get("schema", "judge_output_v1"),
        text=text,
        sha256=sha,
    )


def get_prompt(name: str, version: str | None = None, label: str | None = None) -> Prompt:
    manifest = _load_manifest()
    if name not in manifest.get("prompts", {}):
        raise KeyError(f"unknown prompt: {name}")
    versions = manifest["prompts"][name]["versions"]
    if version is not None:
        if version not in versions:
            raise KeyError(f"unknown version {version} for {name}")
        return _build(name, version, versions[version])
    wanted = label or "prod"
    for v, entry in versions.items():
        if entry.get("label") == wanted:
            return _build(name, v, entry)
    raise KeyError(f"no version of {name} with label {wanted!r}")


def list_prompts() -> list[dict]:
    manifest = _load_manifest()
    out: list[dict] = []
    for name, spec in manifest.get("prompts", {}).items():
        for v, entry in spec["versions"].items():
            out.append({"name": name, "version": v, "label": entry.get("label"),
                        "change_class": entry.get("change_class"), "schema": entry.get("schema")})
    return out


def promote(name: str, version: str, label: str = "prod") -> dict:
    """Move a version to ``label``. Any earlier holder of that label becomes ``archived``.

    Refuses unknown versions, unknown labels, or a version whose change_class is not set
    (a changed prompt must declare whether the change is minor or major before promotion).
    """
    if label not in {"prod", "dev"}:
        raise ValueError("label must be 'prod' or 'dev'")
    manifest = _load_manifest()
    versions = manifest["prompts"][name]["versions"]
    if version not in versions:
        raise KeyError(version)
    entry = versions[version]
    if entry.get("change_class") not in CHANGE_CLASSES:
        raise ValueError("change_class must be declared before promotion")
    if entry.get("schema") not in SCHEMAS:
        raise ValueError("schema contract not registered")
    for v, e in versions.items():
        if v != version and e.get("label") == label:
            e["label"] = "archived"
    entry["label"] = label
    _save_manifest(manifest)
    return {"name": name, "version": version, "label": label}
