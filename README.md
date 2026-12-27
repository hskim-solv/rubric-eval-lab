# rubric-eval-lab

루브릭 기반 영어 Writing 평가 파이프라인 — LLM Judge → 스키마·점수 검증 → (실패 시 1회 repair) → 사람 검수 큐, 프롬프트 버저닝, 트레이싱 어댑터, 골든셋 회귀 게이트, FastAPI SSE.

모든 essay는 합성 데이터다. 학생 데이터·외부 콘텐츠는 없다.

## 구현된 것

| 구성 | 내용 | 위치 |
| --- | --- | --- |
| 평가 API | `POST /v1/evaluate` (비동기), `POST /v1/evaluate/stream` (SSE), `GET /v1/rubrics`, `GET /v1/prompts` | `app/main.py` |
| 평가 흐름 | 루브릭 → 프롬프트 해석 → judge → 스키마·점수 검증 → 1회 repair → 경계 점수 사람 검수 플래그 | `app/service.py` |
| LLM Judge | OpenAI 호환 호출, 오프라인 테스트용 결정론 `StubJudge` | `app/judge.py` |
| 프롬프트 레지스트리 | v1(prod) / v2(dev), `change_class`, JSON schema 계약, sha256, `promote()` 라벨 승격 | `app/prompts.py`, `prompts/` |
| 트레이싱 | Langfuse SDK span 어댑터(키가 있을 때), 없으면 `LocalRecorder` | `app/tracing.py` |
| 평가 지표 | exact / within-1, QWK, pass P/R/F1 | `app/metrics.py` |
| 회귀 게이트 | 기준선 대비 하락 시 실패 | `app/gate.py`, `scripts/run_eval.py` |
| 사람 검수 큐 | SQLite 대기/완료 API | `app/store.py`, `/v1/review/*` |
| 배포·CI | Dockerfile, GitHub Actions (pytest + 골든셋 게이트) | `Dockerfile`, `.github/workflows/ci.yml` |

## 구조

```text
app/
  main.py      FastAPI 엔드포인트 (평가, SSE 스트림, 프롬프트 목록, 검수 큐)
  service.py   평가 흐름
  judge.py     LLM Judge 인터페이스(OpenAI 호환), StubJudge, parse_and_verify
  prompts.py   프롬프트 레지스트리 (버전·라벨·해시·change_class·promote)
  rubric.py    루브릭 YAML 로더
  tracing.py   Langfuse 어댑터 + LocalRecorder
  metrics.py   exact/within-1, QWK, pass P/R/F1
  gate.py      기준선 대비 회귀 게이트
  store.py     사람 검수 큐 (SQLite)
rubrics/writing_k12_v1.yaml
prompts/manifest.json · prompts/rubric_judge/v1.md (prod) · v2.md (dev)
golden/writing_golden_v1.jsonl
baselines/stub_prod.json
scripts/run_eval.py
tests/ (14 tests)
Dockerfile · .github/workflows/ci.yml
```

## 실행

```bash
pip install -e ".[dev]"
pytest -q
python scripts/run_eval.py --gate baselines/stub_prod.json

uvicorn app.main:app --port 8000

curl -X POST localhost:8000/v1/evaluate \
  -H 'content-type: application/json' \
  -d '{"essay":"I think every student should learn how to use AI wisely."}'

curl -N -X POST localhost:8000/v1/evaluate/stream \
  -H 'content-type: application/json' \
  -d '{"essay":"..."}'
```

Langfuse로 트레이스를 보내려면 `pip install -e ".[langfuse]"` 후 `LANGFUSE_PUBLIC_KEY`·`LANGFUSE_SECRET_KEY`를 설정한다. 키가 없으면 같은 코드가 `LocalRecorder`로 기록한다.

골든셋 지표는 오프라인 `StubJudge` 기준선이다(`baselines/stub_prod.json`). CI는 `pytest`와 이 기준선 대비 회귀 게이트를 실행한다.

### 채점 실패와 실제 0점 구분

`/v1/evaluate`와 스트림의 마지막 `done`에서 `overall`은 숫자 또는 null입니다.
모델이 잘못된 점수, 중복 항목, 답안에 없는 인용을 두 번 내면 전체 점수를 보류하고
`criteria=[]`, `needs_human_review=true`로 검수 큐에 남깁니다.
기존 클라이언트는 평균을 낼 때 null을 분모에서 빼고 미채점 건수를 따로 세세요.
실제 0점은 유효합니다. 인용은 항목별 1~5개, 각 1~200자, 원문 그대로여야 합니다.
문구가 존재해도 판정과 관련 있는지는 사람이 확인해야 합니다.

`python -m pytest -q tests`로 순서가 다른 중복, 재시도, API와 SSE의 결과를 비교하고
`python scripts/run_eval.py --gate baselines/stub_prod.json`으로 합성 기준셋을 점검합니다.
외부 모델 키가 없는 로컬 환경에서 실행하세요. 외부 서비스의 전송 장애는 별도 처리 대상입니다.
