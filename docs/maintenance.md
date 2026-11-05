# 유지보수 가이드

프로젝트: Public Property Deliberation Eligibility Checker  
한글 명칭: 공유재산 심의·관리계획 대상 판별 도구  
작성일: 2026-02-11  
최종 수정일: 2026-11-05

## 목적
운영 중인 판별 도구의 실행 방법, 검증 절차, 문서 동기화 기준을 정의한다.

## 환경 변수
### 기본
- `APP_NAME`
- `DB_URL`
- `CORS_ALLOW_ORIGINS`
- `CATALOG_MUNICIPALITY`
- `DEMO_MODE`
- `FRONTEND_DIST`

## 실행 절차
### 백엔드
1. `python3 -m venv .venv`
2. `. .venv/bin/activate`
3. `pip install -r backend/requirements.txt`
4. `cd backend && alembic upgrade head && cd ..`
5. `uvicorn app.main:create_app --factory --reload --app-dir backend`

### 프런트엔드
1. `cd frontend`
2. `npm install`
3. `npm run build` 또는 `npm run dev`

## 배포 전 체크리스트
1. `docs/engineering-guidelines.md` 기준 준수 여부 확인
2. 앱 표시명, README, `docs/*` 제품명이 동일한지 확인
3. `cd backend && alembic upgrade head`
4. `pytest -q backend/tests`
5. `cd frontend && npm run build` (`dist`가 실제로 생성됐는지 확인)
6. 인쇄 미리보기에서 최종 결정, 사유, 단계별 판정, 관련 법령 확인
7. 필요 시 `GET /api/v1/exception-reason-options` 응답이 YAML 카탈로그와 일치하는지 확인

## Railway 시연 배포
공개 호스팅은 가상 데이터 전용이다. 실제 개인정보와 비공개 자료는 입력하지 않는다.

1. Railway에서 GitHub 저장소를 연결해 서비스를 만들고 배포 브랜치를 지정한다. 저장소의 `Dockerfile`과 `railway.toml`을 사용한다.
2. 지역을 Southeast Asia(`asia-southeast1-eqsg3a`)로 지정한다.
3. 서비스에 볼륨을 붙이고 마운트 경로를 `/data`로 지정한다.
4. 환경변수를 지정한다: `DB_URL=sqlite:////data/diagnostic.db`, `DEMO_MODE=true`
5. 공개 도메인을 생성하고 Workspace 사용량 상한을 지정한다.
6. 배포 후 `/health`, 진단 흐름, 인쇄를 확인하고 재배포해도 데이터가 남는지 확인한다.

컨테이너는 시작할 때 `alembic upgrade head`를 먼저 실행한다. SQLite와 볼륨을 쓰므로 복제본은 1개로 유지하며, 재배포 시 잠시 중단될 수 있다.

## 주기적 점검
- `backend/rules/catalogs/SEOSAN.yaml`와 앱 동작이 일치하는지 확인
- 활성 규칙 프로파일의 임계값이 카탈로그와 동기화되는지 확인
- 예외 사유 옵션 API 응답이 카탈로그와 동일한지 확인
- SQLite DB 파일 백업 상태 점검
- `docs/legal-review-checklist.md` 기준으로 법령·조례 개정 여부 확인
- 결과서 출력 시 제목, 최종 결정, 관련 법령, 단계별 이력이 정상 노출되는지 확인
- 문서에 남은 옛 제품명 또는 잘못된 저장소명 잔존 여부 점검

## 장애 대응
### 앱 시작 실패
- 오류 메시지의 리비전을 확인하고 `alembic upgrade head` 적용
- 카탈로그 YAML 스키마 오류 여부 확인
- `DB_URL` 경로 및 파일 권한 확인

### 판정 결과가 비정상
- 선택한 사례 유형이 카탈로그에 존재하는지 확인
- 활성 `rule_profile`의 임계값이 예상과 일치하는지 확인
- `diagnosis_answer`와 `diagnosis_evaluation`의 입력·결과·규칙 버전을 확인

### 프런트 빌드 실패
- Node 의존성 설치 여부 확인
- API 타입 변경 후 `frontend/src/types.ts` 누락 여부 확인

## 운영 메모
- 환경변수와 카탈로그 YAML 변경은 프로세스 재시작 후 반영된다.
- SQLite 기반이므로 초기 운영은 단일 인스턴스를 전제로 한다.
- 브라우저 인쇄 결과는 사용자의 프린터 설정에 따라 여백과 페이지네이션이 달라질 수 있다.

## 코드 변경 가이드
- 기능 또는 정책 변경 시 `README.md`, `docs/architecture.md`, `docs/index.md`를 함께 갱신한다.
- 보안 통제 변경 시 `docs/stride-lite.md`를 함께 갱신한다.
