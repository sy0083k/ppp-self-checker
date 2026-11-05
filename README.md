# Public Property Deliberation Eligibility Checker

공식 한글 명칭은 `공유재산 심의·관리계획 대상 판별 도구`입니다. 원격 저장소 권장 명칭은 `public-property-deliberation-checker`입니다.

공유재산 관련 안건이 심의 또는 관리계획 수립 대상인지 판별하고 감사 이력을 저장하는 웹앱입니다. 기본은 내부용이며, 공개 호스팅은 가상 데이터 전용 시연 모드(`DEMO_MODE=true`)로만 운영합니다.

## 구조
- `backend`: FastAPI + Pydantic + SQLAlchemy + Alembic + SQLite3
- `frontend`: React + TypeScript (Vite)

## 주요 기능
- 규칙 카탈로그 기반 대상 판별
- API 구현
  - `POST /api/v1/diagnoses`
  - `POST /api/v1/diagnoses/{id}/answers`
  - `POST /api/v1/diagnoses/{id}/evaluate`
  - `GET /api/v1/diagnoses/{id}`
  - `GET /api/v1/diagnoses?from=&to=&department=&decision=`
  - `GET /api/v1/rule-profiles`
  - `GET /api/v1/source-rule-items`
  - `GET /api/v1/exception-reason-options`
  - `GET /api/v1/app-config`
  - `GET /health`
- SQLite 운영 기준 반영
  - WAL 모드
  - Foreign Key 강제
- 감사 이력 저장
  - 현재 판정의 단계별 흔적(`diagnosis_trace`)
  - 판정 차수별 입력·결과·규칙 버전을 누적하는 이력(`diagnosis_evaluation`)

## 데이터 모델
- `diagnosis_case`
- `diagnosis_answer`
- `diagnosis_trace`
- `diagnosis_evaluation`
- `rule_profile`

## 실행 방법
네트워크가 가능한 환경에서 의존성 설치 후 실행하세요.

### 백엔드
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
alembic upgrade head
cd ..
uvicorn app.main:create_app --factory --reload --app-dir backend
```

앱과 Alembic은 같은 DB를 사용합니다. 기본 경로는 저장소 루트의 `diagnostic.db`이고 `DB_URL`로 바꿀 수 있습니다. 마이그레이션이 최신이 아니면 앱은 시작 단계에서 실패합니다.

주요 환경변수(변경 후 재시작 필요):
| 변수 | 기본값 | 설명 |
|---|---|---|
| `DB_URL` | 저장소 루트 `diagnostic.db` | SQLite 연결 문자열 |
| `CATALOG_MUNICIPALITY` | `SEOSAN` | 사용할 규칙 카탈로그(`backend/rules/catalogs/<코드>.yaml`) |
| `DEMO_MODE` | 꺼짐 | 켜면 담당자·연락처를 가상 값으로 저장하고 안내 배너를 표시 |
| `FRONTEND_DIST` | `frontend/dist` | 값이 가리키는 빌드가 있으면 FastAPI가 화면을 함께 제공 |
| `CORS_ALLOW_ORIGINS` | 로컬 개발 주소 | 다른 출처에서 API를 호출할 때만 필요(쉼표 구분) |
| `VITE_API_BASE` | 같은 출처 | 프런트 빌드 시점 값. API가 다른 주소일 때만 지정 |

### 프론트엔드
```bash
cd frontend
npm install
npm run dev
```

기본 연결 주소:
- Backend: `http://localhost:8000`
- Frontend: `http://localhost:5173` (`/api`를 백엔드로 프록시)

## 테스트
```bash
pytest -q backend/tests
```

## 결과 문서 출력
- `2) 문답 입력` 영역에서 `진단` 버튼을 누르면 답변 저장과 평가 실행이 일괄 처리됩니다.
- `2) 문답 입력` 영역의 `초기화` 버튼을 누르면 사례 유형/예외 사유/기준가격/토지 면적 입력값이 기본 상태로 초기화됩니다.
- 대상 판별 결과(최종 결정) 생성 후 `3) 결과 및 감사 이력` 영역의 `문서 출력` 버튼을 사용하세요.
- 브라우저 인쇄 창에서 프린터를 선택하거나 `PDF로 저장`을 선택할 수 있습니다.
- 인쇄 결과서에는 최종 결정/사유, 선택 항목의 `관련 법령`, `단계별 판정`, 판정 차수와 규칙 버전이 표시됩니다.
- 인쇄 결과서에는 사용자가 입력한 `사례 유형`이 표시되며, 취득/처분 관련 항목인 경우 `1건당 기준가격`, `토지 면적`, `예외 사유`(한글 라벨)도 함께 표시됩니다.
- 예외 사유 콤보 상자 목록은 백엔드가 YAML 카탈로그 기반으로 제공하는 `GET /api/v1/exception-reason-options` 응답을 사용합니다.

## 규칙 카탈로그 수정
- 규칙 원본 파일: `backend/rules/catalogs/SEOSAN.yaml`
- 개발자는 YAML에서 항목을 수정/추가/삭제한 뒤 테스트를 실행하면 됩니다.
- 웹 화면의 `사례 유형` 콤보 상자 순서는 YAML `source_rule_items` 입력 순서를 그대로 따릅니다.
- 예외 사유 콤보 상자는 `transaction`이 지정된 사례 유형에서만 활성화되고, 해당 거래에 `applies_to`가 맞는 사유만 표시합니다.
- 필수 필드:
  - `schema_version: 1`
  - `municipality_code`
  - `thresholds` (`acquisition_amount_threshold`, `disposal_amount_threshold`, `acquisition_area_threshold`, `disposal_area_threshold`, `deliberation_amount_threshold`)
  - `source_rule_items` (`label`, `group`, `laws`, 취득·처분 항목은 `transaction`)
  - `exception_reason_options` (`code`, `label`, `none` 외에는 `applies_to`). 선택 필드 `effect`는 `exclude_all`(기본, 관리계획 제외·심의 생략 가능) 또는 `skip_deliberation`(심의만 생략 가능)
- 선택 필드: `municipality_name`, `sample_cases`(예시 사례, 기대 결정을 테스트로 검증)
- `group` 허용값: `deliberation`, `plan_setup`, `plan_change`
- 앱 시작 시 활성 규칙 프로파일의 임계값(`config`)은 YAML `thresholds` 값으로 동기화됩니다.
- 다른 시군은 같은 형식의 YAML을 추가하고 `CATALOG_MUNICIPALITY`를 지정합니다. 금액·면적·근거 조문은 해당 시군 조례로 확인해야 합니다.
- 로딩/검증 실패 시 앱 시작 시점에 에러가 발생합니다.

## 마이그레이션 주의사항
- 백엔드 코드가 갱신되면 서버 실행 전 Alembic 마이그레이션을 먼저 적용하세요.
- 스키마가 오래된 상태에서는 앱이 시작되지 않고 실행할 명령을 오류로 안내합니다.

## 배포
Railway 배포 절차는 [`docs/maintenance.md`](docs/maintenance.md#railway-시연-배포)를 참고하세요. 판정 기준과 근거 조문 확인 항목은 [`docs/legal-review-checklist.md`](docs/legal-review-checklist.md)에 있습니다.
