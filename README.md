# rubric-eval-lab

루브릭 기반 영어 Writing 평가 파이프라인 — LLM Judge → 스키마·점수 검증 → (실패 시 1회 재생성) → 사람 검수 큐, 프롬프트 버저닝(PromptOps), 트레이싱(Langfuse 어댑터), 골든셋 회귀 게이트, FastAPI 스트리밍 엔드포인트.

> **이 레포는 무엇을 위한 것인가**
> 2026-12-24 크레버스 AI Agent Engineer 포지션 JD(필수·우대 요건)를 하나의 레포에서 증명하기 위해 새로 만든 레포다.
> 기존의 복잡한 레포(rfp-rag, BidMate 등)에 억지로 우겨넣지 않고, JD가 요구하는 요소만 처음부터 쌓는다.
> 모든 essay는 합성 데이터다. 학생 데이터·외부 콘텐츠는 없다.

## 상태 한눈에

- ✅ 있음 (코드 + 테스트 또는 측정)
- 🚧 일부만 있음 / 스텁·로컬에서만 검증
- ⬜ 아직 없음 (TODO)

## JD 요건 체크리스트 — 크레버스 AI Agent Engineer

### 필수 요건

| 요건 | 상태 | 이 레포의 근거 | 남은 일 (TODO) |
| --- | --- | --- | --- |
| Python 실서비스 — FastAPI, 비동기 처리, 응답 스트리밍 | ✅ | `app/main.py`: `POST /v1/evaluate`, `POST /v1/evaluate/stream`(SSE, async), `tests/test_api_service.py` | — |
| LLM 활용 + LLMOps — Langfuse·LangSmith 등 트레이싱 | 🚧 | `app/tracing.py`: Langfuse SDK span 어댑터 + 키 없을 때 `LocalRecorder`(테스트로 span 기록 확인) | **실제 Langfuse 서버로 트레이스 전송 확인**(`LANGFUSE_*` 키 필요). 아직 실서버 검증 없음 |
| LLMOps — 프롬프트 버저닝·라벨 운영 | ✅ | `app/prompts.py`, `prompts/manifest.json`: 버전(v1 prod / v2 dev), `change_class`, JSON-schema 계약, `promote()` 라벨 승격·이전 라벨 archived, sha256 | 승격/롤백 CLI, 변경 이력 문서 |
| AI Agent — 도구 호출·멀티스텝·생성-검증 루프 | 🚧 | `app/judge.py`의 `parse_and_verify()` + `app/service.py`의 생성 → 검증 → 1회 repair 루프 | LangGraph/LangChain 멀티스텝 에이전트, 도구 호출(루브릭 조회·재시도·검수 요청), 상태 관리 |
| 클라우드 배포·운영 — 컨테이너, CI/CD, 스토리지·캐시 | 🚧 | `Dockerfile`, `.github/workflows/ci.yml`(pytest + 골든셋 게이트), SQLite 검수 큐(`app/store.py`) | PostgreSQL + Alembic 마이그레이션, 캐시(Redis 등), 실제 클라우드 배포 |
| 운영 시스템 인수·문서화 | ⬜ | — | 운영 런북(장애·비용·재시도 정책) |

### 우대 요건

| 요건 | 상태 | 이 레포의 근거 | 남은 일 (TODO) |
| --- | --- | --- | --- |
| AI 콘텐츠·문항 자동 생성 + 자동 검증(LLM Judge) + 사람 검수 | 🚧 | LLM Judge 인터페이스 + 검증기, 사람 검수 큐 API(`GET /v1/review/queue`, `POST /v1/review/{id}`) | 문항 자동 생성 파이프라인, 규칙 기반 검사, 저작권 등급 처리 |
| Agent Framework 프로덕션 경험 | ⬜ | — | LangGraph 기반 흐름, 실패·재시도 상태 |
| 멀티 모델 운용 | ⬜ | — | 모델 라우팅·비교표(품질·비용·지연), 모델별 골든셋 결과 |
| Human Annotation·골든셋 기반 평가(P/R/F1 등)·회귀 검증 | ✅ | `golden/writing_golden_v1.jsonl`(12건), `app/metrics.py`(exact/within-1, QWK, pass P/R/F1), `app/gate.py`, CI 게이트 | 골든셋 확대(사람 라벨 100건+), 주석자 간 일치도 |
| K8s, Azure DevOps, PostgreSQL, Alembic, Datadog | ⬜ | — | k8s 매니페스트, Postgres+Alembic, OTel 메트릭 export |
| 에듀테크 — 루브릭 평가, K-12, 저작권 등급 | 🚧 | `rubrics/writing_k12_v1.yaml`(4개 기준·가중치·디스크립터) | Speaking 루브릭, K-12 레벨 캘리브레이션 |

## 이 레포가 주장하지 않는 것

- **실제 LLM 점수 없음** — 지금 골든셋 수치는 모두 오프라인 `StubJudge` 기준선이다. 실제 LLM 호출로 측정한 결과가 아니다.
- **Langfuse 실서버 미검증** — SDK 어댑터를 붙이고 로컬 레코더로 경로를 테스트했지만, Langfuse 서버로 실제 전송해 본 기록은 아직 없다.
- **SQLite** — 검수 큐는 SQLite다. JD의 PostgreSQL·Alembic은 아직 없다.
- **합성 데이터** — 골든셋 essay 12건은 모두 이 레포를 위해 새로 쓴 것이다.

## 구조

```text
app/
  main.py      FastAPI 엔드포인트 (평가, SSE 스트림, 프롬프트 목록, 검수 큐)
  service.py   평가 흐름: 프롬프트 해석 → judge → verify → repair → 사람 검수 플래그
  judge.py     LLM Judge 인터페이스(OpenAI 호환), StubJudge, parse_and_verify
  prompts.py   프롬프트 레지스트리(버전·라벨·해시·change_class·promote)
  rubric.py    루브릭 YAML 로더
  tracing.py   Langfuse 어댑터 + LocalRecorder(키 없을 때)
  metrics.py   exact/within-1, QWK, pass P/R/F1
  gate.py      기준선 대비 회귀 게이트
  store.py     사람 검수 큐(SQLite)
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
curl -N -X POST localhost:8000/v1/evaluate/stream -H 'content-type: application/json' -d '{"essay":"..."}'
```

Langfuse로 트레이스를 보내려면 `pip install -e ".[langfuse]"` 후 `LANGFUSE_PUBLIC_KEY`·`LANGFUSE_SECRET_KEY`를 설정한다. 키가 없으면 같은 코드가 `LocalRecorder`로 기록한다.

## TODO (다음에 할 일, 우선순위 순)

- [ ] **1. Langfuse 실서버 전송 확인** — `LANGFUSE_*` 키를 받아 `evaluate` span·`judge.generate` span이 실제로 Langfuse에 찍히는지 확인하고 스크린샷·trace URL을 README에 남긴다.
- [ ] **2. 실제 LLM으로 골든셋 측정** — OpenAI 호환 모델로 `writing_golden_v1` 12건을 돌려 `baselines/llm_prod.json` 생성, stub 기준선과 비교.
- [ ] **3. LangGraph 멀티스텝 에이전트** — 루브릭 조회 → 채점 → 검증 → (실패 시) 재시도/검수 요청 도구 호출, 상태 저장.
- [ ] **4. PostgreSQL + Alembic** — 검수 큐를 SQLite에서 옮기고 마이그레이션 추가.
- [ ] **5. 멀티 모델 비교·라우팅** — 품질·비용·지연 표.
- [ ] **6. Speaking 루브릭** — 발음·유창성·과제 수행 평가.
- [ ] **7. 문항 자동 생성 + 저작권 등급** — 생성 → 규칙 검사 → LLM Judge → 사람 검수.
- [ ] **8. 배포·관측** — k8s 매니페스트, OTel/Datadog 메트릭.
- [ ] **9. 운영 런북** — 재시도·비용·장애 대응 문서.
