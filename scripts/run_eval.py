"""Run the deterministic stub judge over the golden set and compare against a baseline.

Usage:
    python scripts/run_eval.py                # print metrics
    python scripts/run_eval.py --write-baseline baselines/stub_prod.json
    python scripts/run_eval.py --gate baselines/stub_prod.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.gate import compare  # noqa: E402
from app.judge import StubJudge, parse_and_verify  # noqa: E402
from app.metrics import aggregate  # noqa: E402
from app.prompts import get_prompt  # noqa: E402
from app.rubric import load_rubric  # noqa: E402

GOLDEN = ROOT / "golden" / "writing_golden_v1.jsonl"


async def run(label: str) -> tuple[dict, int]:
    rubric = load_rubric("writing_k12_v1")
    prompt = get_prompt("rubric_judge", label=label)
    judge = StubJudge()
    pairs = []
    invalid = 0
    with GOLDEN.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            case = json.loads(line)
            raw = await judge.score(case["essay"], rubric, prompt.text)
            out, flags = parse_and_verify(raw, rubric, case["essay"])
            if out is None:
                invalid += 1
                continue
            pred = {c.criterion_id: c.score for c in out.criteria}
            pairs.append((case["human"], pred))
    m = aggregate(pairs)
    m["schema_invalid"] = invalid
    m["prompt"] = {"name": prompt.name, "version": prompt.version, "label": prompt.label, "sha256": prompt.sha256}
    m["judge"] = judge.name
    return m, invalid


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="prod")
    ap.add_argument("--write-baseline", default="")
    ap.add_argument("--gate", default="")
    args = ap.parse_args()

    m, _ = asyncio.run(run(args.label))
    print(json.dumps(m, ensure_ascii=False, indent=2))
    if args.write_baseline:
        p = ROOT / args.write_baseline if not Path(args.write_baseline).is_absolute() else Path(args.write_baseline)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote baseline", p)
    if args.gate:
        base = json.loads(Path(args.gate).read_text(encoding="utf-8"))
        res = compare(m, base)
        print("GATE", json.dumps(res, ensure_ascii=False))
        if not res["passed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
