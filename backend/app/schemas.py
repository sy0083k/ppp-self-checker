from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .rule_catalog import DecisionType, RuleGroup, TransactionType

AnswerCode = Literal["selected_rule_item", "exception_reason_code", "amount_won", "area_sqm"]


class DiagnosisCreateRequest(BaseModel):
    department: str = Field(min_length=1, max_length=100)
    project_name: str = Field(min_length=1, max_length=200)
    manager_name: str = Field(min_length=1, max_length=100)
    admin_phone: str = Field(min_length=1, max_length=30)
    municipality_code: str | None = Field(default=None, min_length=1, max_length=30)


class AnswerInput(BaseModel):
    question_code: AnswerCode
    value: Any


class AnswerBatchRequest(BaseModel):
    answers: list[AnswerInput]

    @field_validator("answers")
    @classmethod
    def reject_duplicate_codes(cls, answers: list[AnswerInput]) -> list[AnswerInput]:
        codes = [answer.question_code for answer in answers]
        if len(codes) != len(set(codes)):
            raise ValueError("question_code는 한 요청에서 중복될 수 없습니다.")
        return answers


class DiagnosisAnswerResponse(BaseModel):
    question_code: str
    value: Any


class DiagnosisTraceResponse(BaseModel):
    step_key: str
    prompt: str
    decision: str
    snapshot: dict[str, Any]
    created_at: datetime


class DiagnosisEvaluationResponse(BaseModel):
    sequence: int
    final_decision: str
    final_reason: str
    answers: dict[str, Any]
    traces: list[dict[str, Any]]
    rule_version: str
    created_at: datetime


class DiagnosisCaseResponse(BaseModel):
    id: str
    department: str
    project_name: str
    manager_name: str
    admin_phone: str
    municipality_code: str
    final_decision: str | None
    final_reason: str | None
    created_at: datetime
    updated_at: datetime
    answers: list[DiagnosisAnswerResponse] = []
    traces: list[DiagnosisTraceResponse] = []
    evaluations: list[DiagnosisEvaluationResponse] = []


class EvaluateResponse(BaseModel):
    case_id: str
    final_decision: DecisionType
    final_reason: str


class DiagnosisListResponse(BaseModel):
    items: list[DiagnosisCaseResponse]


class RuleProfileResponse(BaseModel):
    id: int
    municipality_code: str
    name: str
    is_active: bool
    config: dict[str, Any]
    created_at: datetime


class SourceRuleItemResponse(BaseModel):
    label: str
    group: RuleGroup
    laws: list[str]
    transaction: TransactionType | None


class ExceptionReasonOptionResponse(BaseModel):
    code: str
    label: str
    applies_to: list[TransactionType]


class SampleCaseResponse(BaseModel):
    title: str
    rule_item: str
    exception_reason_code: str
    amount_won: float
    area_sqm: float
    expected_decision: DecisionType


class AppConfigResponse(BaseModel):
    municipality_code: str
    municipality_name: str
    rule_version: str
    demo_mode: bool
    sample_cases: list[SampleCaseResponse]
