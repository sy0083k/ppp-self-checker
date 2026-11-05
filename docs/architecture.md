# 아키텍처 및 흐름

프로젝트: Public Property Deliberation Eligibility Checker  
한글 명칭: 공유재산 심의·관리계획 대상 판별 도구  
작성일: 2026-02-11  
최종 수정일: 2026-11-05

## 시스템 개요
이 애플리케이션은 공유재산 안건의 심의 및 관리계획 대상 여부를 판별하는 FastAPI + React 웹앱이다. 사용자가 사례 정보를 생성한 뒤 사례 유형, 예외 사유, 금액, 면적을 입력하면 서버가 입력을 검증하고 규칙 카탈로그와 활성 규칙 프로파일을 기준으로 최종 결정을 계산한다. 결과는 SQLite에 저장하며, 판정할 때마다 입력·결과·규칙 버전을 누적한다.

## 레이어 구성
- 백엔드
  - `backend/app/main.py`: FastAPI 앱 팩토리(`create_app`), API 라우트 정의, 스키마 리비전 검증, 초기 시드, 빌드된 화면 제공
  - `backend/app/config.py`: 환경변수 기반 설정 로딩
  - `backend/app/db.py`: SQLAlchemy 엔진/세션 생성
  - `backend/app/models.py`: `diagnosis_case`, `diagnosis_answer`, `diagnosis_trace`, `diagnosis_evaluation`, `rule_profile`
  - `backend/app/schemas.py`: 공개 API 계약
  - `backend/app/rules.py`: 입력 검증과 판정 로직
  - `backend/app/rule_catalog.py`: 카탈로그 노출용 상수 및 그룹 매핑
  - `backend/app/rule_catalog_loader.py`: YAML 로더/검증
- 프런트엔드
  - `frontend/src/App.tsx`: 단일 화면 UI, 입력/조회/출력 오케스트레이션
  - `frontend/src/api.ts`: 백엔드 API 호출 유틸
  - `frontend/src/types.ts`: API 응답 타입

## 데이터 모델
### `diagnosis_case`
- 사례 메타데이터와 최종 판정 결과 저장
- 주요 필드: `department`, `project_name`, `manager_name`, `admin_phone`, `municipality_code`, `final_decision`, `final_reason`

### `diagnosis_answer`
- 사례별 답변 저장
- 고유 제약: `(case_id, question_code)`
- 허용 질문 코드: `selected_rule_item`, `exception_reason_code`, `amount_won`, `area_sqm`

### `diagnosis_trace`
- 현재 판정의 단계별 근거 저장. 답변이 바뀌면 최종 결정과 함께 비운다.
- 주요 필드: `step_key`, `prompt`, `decision`, `snapshot`

### `diagnosis_evaluation`
- 판정 1회마다 추가만 하는 감사 이력
- 고유 제약: `(case_id, sequence)`
- 주요 필드: `sequence`, `final_decision`, `final_reason`, `answers`, `traces`, `rule_version`(카탈로그 파일 해시)
- `0003` 이전 판정은 이 표로 옮기지 않았다.

### `rule_profile`
- 지자체별 활성 규칙 프로파일 저장
- 기본값: `SEOSAN` 활성 프로파일 1건

## 공개 엔드포인트
- `POST /api/v1/diagnoses`
- `POST /api/v1/diagnoses/{case_id}/answers`
- `POST /api/v1/diagnoses/{case_id}/evaluate`
- `GET /api/v1/diagnoses/{case_id}`
- `GET /api/v1/diagnoses`
- `GET /api/v1/rule-profiles`
- `GET /api/v1/source-rule-items`
- `GET /api/v1/exception-reason-options`
- `GET /api/v1/app-config`
- `GET /health`

## 핵심 데이터 흐름
### 1. 사례 생성
1. 프런트가 `POST /api/v1/diagnoses`로 기초정보를 전송한다.
2. 서버가 `diagnosis_case`를 생성하고 상세 응답을 반환한다.

### 2. 답변 저장 및 판정
1. 프런트가 `GET /api/v1/source-rule-items`와 `GET /api/v1/exception-reason-options`로 입력 옵션을 조회한다.
2. 프런트가 `selected_rule_item`, `exception_reason_code`, `amount_won`, `area_sqm`를 `POST /api/v1/diagnoses/{case_id}/answers`로 전송한다.
3. 서버는 질문 코드를 검증해 기존 답변을 upsert하고, 이전 최종 결정과 현재 판정 흔적을 비운다.
4. 프런트가 `POST /api/v1/diagnoses/{case_id}/evaluate`를 호출한다.
5. 서버는 활성 `rule_profile`을 조회하고 `rules.evaluate_answers()`로 최종 결정을 계산한다. 필수값 누락, 미등록 항목·예외, 거래 유형에 맞지 않는 예외는 `422`로 거부하고 저장하지 않는다.
6. `diagnosis_trace`를 갱신하고 `diagnosis_evaluation`에 새 차수를 추가한 뒤 결과를 반환한다.

### 3. 결과 조회 및 출력
1. 프런트가 `GET /api/v1/diagnoses/{case_id}`로 상세 정보를 조회한다.
2. 화면은 최종 결정, 사유, 관련 법령, 단계별 판정, 차수별 판정 이력을 렌더링한다.
3. 사용자는 브라우저 인쇄 기능으로 결과서를 출력하거나 PDF로 저장한다.

### 4. 목록 조회
1. 프런트가 `GET /api/v1/diagnoses?from=&to=&department=&decision=`를 호출한다.
2. 서버가 필터 조건에 맞는 `diagnosis_case`를 생성일시 역순으로 반환한다. `from`/`to`는 UTC로 변환해 비교하고 시간대가 없으면 KST로 본다. `department`는 부분 일치다.
3. 목록의 `열기`로 과거 건을 불러와 재판정하거나 출력한다.

## 규칙 처리 원칙
- 카탈로그 원본은 `backend/rules/catalogs/SEOSAN.yaml`이다.
- 원문 항목의 그룹이 `deliberation`, `plan_setup`, `plan_change` 중 무엇인지에 따라 기본 판정이 결정된다.
- `transaction`이 지정된 항목(취득·처분)은 금액 임계값과 면적 임계값을 각각 계산한다. 금액과 면적이 모두 0이면 판정하지 않는다.
- 예외 사유는 `transaction`이 지정된 항목에만 적용되며, `applies_to`에 해당 거래가 있어야 한다.
- `effect: exclude_all` 사유는 관리계획에서 제외하고 심의를 생략할 수 있게 한다. `effect: skip_deliberation` 사유는 심의만 생략 가능하게 하며 관리계획 기준은 그대로 적용한다.
- 관리계획 대상이면 기준가격이 5천만원 이하이거나 심의 생략 사유가 있어도 `심의 + 관리계획 수립`으로 판정한다.
- 결정값 `심의 생략 가능`은 조례의 재량 규정을 따른 표기다. `diagnosis_evaluation`에는 판정 당시의 표기가 남는다.
- 판정 사유 문구의 기준값은 카탈로그 임계값에서 만든다.
- 판정 결과는 참고 자료이며 근거 조문 확인 항목은 `docs/legal-review-checklist.md`로 관리한다.
- 카탈로그 검증 실패 시 앱 시작은 중단된다.

## 설정
### 환경변수
- `APP_NAME`: FastAPI title 기본값
- `DB_URL`: SQLite 연결 문자열(앱과 Alembic 공통, 기본값은 저장소 루트의 절대경로)
- `CORS_ALLOW_ORIGINS`: 쉼표 구분 허용 출처 목록
- `CATALOG_MUNICIPALITY`: 사용할 카탈로그 코드
- `DEMO_MODE`: 공개 시연 모드
- `FRONTEND_DIST`: FastAPI가 제공할 프런트 빌드 경로

## 운영 참고
- 앱 시작 시 DB 리비전이 Alembic head인지 검증한다. 앱은 테이블을 만들지 않으며 스키마는 Alembic만 관리한다.
- 앱 시작 시 활성 규칙 프로파일이 없으면 카탈로그 기준 기본 프로파일을 생성한다.
- 배포 이미지는 FastAPI 하나로 화면과 API를 함께 제공한다.
- 날짜/시간 응답은 KST로 직렬화된다.
