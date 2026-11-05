from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Generator
from zoneinfo import ZoneInfo

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import and_, func, select, text
from sqlalchemy.orm import Session

from .config import settings
from .db import create_db_engine, create_session_factory
from .models import DiagnosisAnswer, DiagnosisCase, DiagnosisEvaluation, DiagnosisTrace, RuleProfile
from .rule_catalog import (
    CATALOG_MUNICIPALITY,
    CATALOG_MUNICIPALITY_NAME,
    CATALOG_RULE_VERSION,
    CATALOG_THRESHOLDS,
    EXCEPTION_REASON_OPTIONS,
    SAMPLE_CASES,
    SOURCE_RULE_ITEMS,
)
from .rule_catalog_loader import CatalogExceptionOption
from .rules import RuleInputError, evaluate_answers
from .schemas import (
    AnswerBatchRequest,
    AppConfigResponse,
    DiagnosisCaseResponse,
    DiagnosisEvaluationResponse,
    DiagnosisListResponse,
    DiagnosisTraceResponse,
    ExceptionReasonOptionResponse,
    EvaluateResponse,
    DiagnosisCreateRequest,
    DiagnosisAnswerResponse,
    RuleProfileResponse,
    SampleCaseResponse,
    SourceRuleItemResponse,
)

ALEMBIC_DIR = Path(__file__).resolve().parent.parent / "alembic"
KST = ZoneInfo("Asia/Seoul")
DEMO_MANAGER_NAME = "가상 담당자"
DEMO_ADMIN_PHONE = "000-0000"


def _serialize_source_rule_items(items) -> list[SourceRuleItemResponse]:
    return [
        SourceRuleItemResponse(
            label=item.label,
            group=item.group,
            laws=item.laws,
            transaction=item.transaction,
        )
        for item in items
    ]


def _serialize_exception_reason_options(
    items: list[CatalogExceptionOption],
) -> list[ExceptionReasonOptionResponse]:
    return [
        ExceptionReasonOptionResponse(
            code=item.code,
            label=item.label,
            applies_to=list(item.applies_to),
        )
        for item in items
    ]


def create_app(db_url: str | None = None) -> FastAPI:
    app = FastAPI(title=settings.app_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    engine = create_db_engine(db_url or settings.db_url)
    session_factory = create_session_factory(engine)

    app.state.engine = engine
    app.state.session_factory = session_factory

    _assert_schema_at_head(engine)

    with session_factory() as session:
        _seed_default_rule_profile(session)

    def get_db(request: Request) -> Generator[Session, None, None]:
        db = request.app.state.session_factory()
        try:
            yield db
        finally:
            db.close()

    @app.post("/api/v1/diagnoses", response_model=DiagnosisCaseResponse)
    def create_diagnosis(payload: DiagnosisCreateRequest, db: Session = Depends(get_db)) -> DiagnosisCaseResponse:
        municipality_code = payload.municipality_code or CATALOG_MUNICIPALITY
        if municipality_code != CATALOG_MUNICIPALITY:
            raise HTTPException(status_code=422, detail="이 서버에 등록되지 않은 지자체입니다.")

        case = DiagnosisCase(
            department=payload.department,
            project_name=payload.project_name,
            manager_name=DEMO_MANAGER_NAME if settings.demo_mode else payload.manager_name,
            admin_phone=DEMO_ADMIN_PHONE if settings.demo_mode else payload.admin_phone,
            municipality_code=municipality_code,
        )
        db.add(case)
        db.commit()
        db.refresh(case)
        return _case_to_response(db, case, include_details=True)

    @app.post("/api/v1/diagnoses/{case_id}/answers", response_model=DiagnosisCaseResponse)
    def upsert_answers(case_id: str, payload: AnswerBatchRequest, db: Session = Depends(get_db)) -> DiagnosisCaseResponse:
        case = _get_case_or_404(db, case_id)

        existing_answers = {
            row.question_code: row
            for row in db.scalars(select(DiagnosisAnswer).where(DiagnosisAnswer.case_id == case_id)).all()
        }

        for answer in payload.answers:
            row = existing_answers.get(answer.question_code)
            if row:
                row.value = answer.value
            else:
                db.add(DiagnosisAnswer(case_id=case_id, question_code=answer.question_code, value=answer.value))

        # 답변이 바뀌면 이전 판정은 더 이상 현재 입력의 결과가 아니다. 지난 결과는 판정 이력에 남아 있다.
        case.final_decision = None
        case.final_reason = None
        db.query(DiagnosisTrace).filter(DiagnosisTrace.case_id == case_id).delete()

        db.commit()
        db.refresh(case)
        return _case_to_response(db, case, include_details=True)

    @app.post("/api/v1/diagnoses/{case_id}/evaluate", response_model=EvaluateResponse)
    def evaluate(case_id: str, db: Session = Depends(get_db)) -> EvaluateResponse:
        case = _get_case_or_404(db, case_id)

        answers = db.scalars(select(DiagnosisAnswer).where(DiagnosisAnswer.case_id == case_id)).all()
        answer_map = {a.question_code: a.value for a in answers}

        profile = db.scalar(
            select(RuleProfile).where(
                and_(
                    RuleProfile.municipality_code == case.municipality_code,
                    RuleProfile.is_active.is_(True),
                )
            )
        )
        if profile is None:
            raise HTTPException(status_code=400, detail="활성화된 규칙 프로파일이 없습니다.")

        try:
            result = evaluate_answers(answer_map, profile.config)
        except RuleInputError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

        case.final_decision = result.final_decision
        case.final_reason = result.final_reason

        db.query(DiagnosisTrace).filter(DiagnosisTrace.case_id == case_id).delete()
        for item in result.trace:
            db.add(
                DiagnosisTrace(
                    case_id=case_id,
                    step_key=item["step_key"],
                    prompt=item["prompt"],
                    decision=item["decision"],
                    snapshot=item["snapshot"],
                )
            )

        previous = db.scalar(
            select(func.count()).select_from(DiagnosisEvaluation).where(DiagnosisEvaluation.case_id == case_id)
        )
        db.add(
            DiagnosisEvaluation(
                case_id=case_id,
                sequence=(previous or 0) + 1,
                final_decision=result.final_decision,
                final_reason=result.final_reason,
                answers=answer_map,
                traces=result.trace,
                rule_version=CATALOG_RULE_VERSION,
            )
        )

        db.commit()

        return EvaluateResponse(
            case_id=case_id,
            final_decision=result.final_decision,
            final_reason=result.final_reason,
        )

    @app.get("/api/v1/diagnoses/{case_id}", response_model=DiagnosisCaseResponse)
    def get_diagnosis(case_id: str, db: Session = Depends(get_db)) -> DiagnosisCaseResponse:
        case = _get_case_or_404(db, case_id)
        return _case_to_response(db, case, include_details=True)

    @app.get("/api/v1/diagnoses", response_model=DiagnosisListResponse)
    def list_diagnoses(
        from_date: datetime | None = Query(default=None, alias="from"),
        to_date: datetime | None = Query(default=None, alias="to"),
        department: str | None = None,
        decision: str | None = None,
        db: Session = Depends(get_db),
    ) -> DiagnosisListResponse:
        query = select(DiagnosisCase)

        if from_date is not None:
            query = query.where(DiagnosisCase.created_at >= _to_utc_naive(from_date))
        if to_date is not None:
            query = query.where(DiagnosisCase.created_at <= _to_utc_naive(to_date))
        if department:
            query = query.where(DiagnosisCase.department.contains(department, autoescape=True))
        if decision:
            query = query.where(DiagnosisCase.final_decision == decision)

        query = query.order_by(DiagnosisCase.created_at.desc())
        items = db.scalars(query).all()
        return DiagnosisListResponse(items=[_case_to_response(db, item, include_details=False) for item in items])

    @app.get("/api/v1/rule-profiles", response_model=list[RuleProfileResponse])
    def list_rule_profiles(db: Session = Depends(get_db)) -> list[RuleProfileResponse]:
        rows = db.scalars(select(RuleProfile).order_by(RuleProfile.id.asc())).all()
        return [
            RuleProfileResponse(
                id=row.id,
                municipality_code=row.municipality_code,
                name=row.name,
                is_active=row.is_active,
                config=row.config,
                created_at=row.created_at,
            )
            for row in rows
        ]

    @app.get("/api/v1/source-rule-items", response_model=list[SourceRuleItemResponse])
    def list_source_rule_items() -> list[SourceRuleItemResponse]:
        return _serialize_source_rule_items(SOURCE_RULE_ITEMS)

    @app.get("/api/v1/exception-reason-options", response_model=list[ExceptionReasonOptionResponse])
    def list_exception_reason_options() -> list[ExceptionReasonOptionResponse]:
        return _serialize_exception_reason_options(EXCEPTION_REASON_OPTIONS)

    @app.get("/api/v1/app-config", response_model=AppConfigResponse)
    def get_app_config() -> AppConfigResponse:
        return AppConfigResponse(
            municipality_code=CATALOG_MUNICIPALITY,
            municipality_name=CATALOG_MUNICIPALITY_NAME,
            rule_version=CATALOG_RULE_VERSION,
            demo_mode=settings.demo_mode,
            sample_cases=[
                SampleCaseResponse(
                    title=item.title,
                    rule_item=item.rule_item,
                    exception_reason_code=item.exception_reason_code,
                    amount_won=item.amount_won,
                    area_sqm=item.area_sqm,
                    expected_decision=item.expected_decision,
                )
                for item in SAMPLE_CASES
            ],
        )

    @app.get("/health")
    def health(db: Session = Depends(get_db)) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    frontend_dist = Path(settings.frontend_dist)
    if (frontend_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

    return app


def _seed_default_rule_profile(db: Session) -> None:
    exists = db.scalar(
        select(RuleProfile).where(
            and_(
                RuleProfile.municipality_code == CATALOG_MUNICIPALITY,
                RuleProfile.is_active.is_(True),
            )
        )
    )
    if exists:
        exists.config = dict(CATALOG_THRESHOLDS)
        db.commit()
        return

    db.add(
        RuleProfile(
            municipality_code=CATALOG_MUNICIPALITY,
            name=f"{CATALOG_MUNICIPALITY_NAME} 기본 규칙",
            is_active=True,
            config=dict(CATALOG_THRESHOLDS),
        )
    )
    db.commit()


def _assert_schema_at_head(engine) -> None:
    head = ScriptDirectory(str(ALEMBIC_DIR)).get_current_head()
    with engine.connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    if current != head:
        raise RuntimeError(
            f"DB schema is out of date: current revision {current}, expected {head}. "
            "Run migration first: `cd backend && alembic upgrade head`."
        )


def _get_case_or_404(db: Session, case_id: str) -> DiagnosisCase:
    case = db.get(DiagnosisCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="진단 건을 찾을 수 없습니다.")
    return case


def _case_to_response(db: Session, case: DiagnosisCase, include_details: bool) -> DiagnosisCaseResponse:
    answers: list[DiagnosisAnswerResponse] = []
    traces: list[DiagnosisTraceResponse] = []
    evaluations: list[DiagnosisEvaluationResponse] = []

    if include_details:
        answer_rows = db.scalars(
            select(DiagnosisAnswer).where(DiagnosisAnswer.case_id == case.id).order_by(DiagnosisAnswer.question_code.asc())
        ).all()
        trace_rows = db.scalars(
            select(DiagnosisTrace).where(DiagnosisTrace.case_id == case.id).order_by(DiagnosisTrace.id.asc())
        ).all()

        answers = [DiagnosisAnswerResponse(question_code=row.question_code, value=row.value) for row in answer_rows]
        evaluation_rows = db.scalars(
            select(DiagnosisEvaluation)
            .where(DiagnosisEvaluation.case_id == case.id)
            .order_by(DiagnosisEvaluation.sequence.asc())
        ).all()
        evaluations = [
            DiagnosisEvaluationResponse(
                sequence=row.sequence,
                final_decision=row.final_decision,
                final_reason=row.final_reason,
                answers=row.answers,
                traces=row.traces,
                rule_version=row.rule_version,
                created_at=_to_kst(row.created_at),
            )
            for row in evaluation_rows
        ]
        traces = [
            DiagnosisTraceResponse(
                step_key=row.step_key,
                prompt=row.prompt,
                decision=row.decision,
                snapshot=row.snapshot,
                created_at=_to_kst(row.created_at),
            )
            for row in trace_rows
        ]

    return DiagnosisCaseResponse(
        id=case.id,
        department=case.department,
        project_name=case.project_name,
        manager_name=case.manager_name,
        admin_phone=case.admin_phone,
        municipality_code=case.municipality_code,
        final_decision=case.final_decision,
        final_reason=case.final_reason,
        created_at=_to_kst(case.created_at),
        updated_at=_to_kst(case.updated_at),
        answers=answers,
        traces=traces,
        evaluations=evaluations,
    )


def _to_kst(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(KST)


def _to_utc_naive(value: datetime) -> datetime:
    """조회 조건을 DB 저장 형식(시간대 없는 UTC)으로 바꾼다. 시간대가 없는 입력은 KST로 본다."""
    aware = value if value.tzinfo is not None else value.replace(tzinfo=KST)
    return aware.astimezone(timezone.utc).replace(tzinfo=None)
