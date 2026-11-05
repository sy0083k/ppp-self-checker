from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

from .rule_catalog import (
    CODE_TO_EXCEPTION,
    LABEL_TO_ITEM,
    DecisionType,
    SourceRuleItem,
    decision_for_group,
)
from .rule_catalog_loader import CatalogExceptionOption

TRANSACTION_LABELS = {"acquisition": "취득", "disposal": "처분"}


class RuleInputError(ValueError):
    """판정에 필요한 입력이 없거나 잘못되어 결과를 낼 수 없는 경우."""


@dataclass
class RuleResult:
    final_decision: DecisionType
    final_reason: str
    trace: list[dict[str, Any]]


DEFAULT_THRESHOLDS = {
    "acquisition_amount_threshold": 1_000_000_000,
    "disposal_amount_threshold": 1_000_000_000,
    "acquisition_area_threshold": 1000,
    "disposal_area_threshold": 2000,
    "deliberation_amount_threshold": 50_000_000,
}


def _read_number(answers: dict[str, Any], key: str, label: str) -> float:
    value = answers.get(key)
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuleInputError(f"{label}은(는) 숫자로 입력해야 합니다.")
    number = float(value)
    if not isfinite(number) or number < 0:
        raise RuleInputError(f"{label}은(는) 0 이상의 숫자로 입력해야 합니다.")
    return number


def _get_positive_float(config: dict[str, Any], key: str) -> float:
    default = float(DEFAULT_THRESHOLDS[key])
    value = config.get(key, default)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _format_won(value: float) -> str:
    if value >= 100_000_000 and value % 100_000_000 == 0:
        return f"{value / 100_000_000:g}억원"
    if value >= 10_000_000 and value % 10_000_000 == 0:
        return f"{value / 10_000_000:g}천만원"
    return f"{value:,.0f}원"


def _resolve_exception(item: SourceRuleItem, answers: dict[str, Any]) -> CatalogExceptionOption | None:
    """취득·처분 항목의 예외 사유를 검증해 돌려준다. 해당 없음이거나 그 외 항목이면 None이다."""
    if item.transaction is None:
        return None

    code = answers.get("exception_reason_code") or "none"
    option = CODE_TO_EXCEPTION.get(code) if isinstance(code, str) else None
    if option is None:
        raise RuleInputError("등록되지 않은 예외 사유입니다.")
    if item.transaction not in option.applies_to:
        label = TRANSACTION_LABELS[item.transaction]
        raise RuleInputError(f"선택한 예외 사유는 {label}에 적용할 수 없습니다: {option.label}")
    return None if option.code == "none" else option


def _evaluate_transaction(
    item: SourceRuleItem,
    answers: dict[str, Any],
    config: dict[str, Any],
    trace: list[dict[str, Any]],
    deliberation_skip: CatalogExceptionOption | None,
) -> RuleResult:
    transaction = item.transaction
    assert transaction is not None
    label = TRANSACTION_LABELS[transaction]

    amount_won = _read_number(answers, "amount_won", "1건당 기준가격")
    area_sqm = _read_number(answers, "area_sqm", "토지 면적")
    if amount_won == 0 and area_sqm == 0:
        raise RuleInputError("1건당 기준가격 또는 토지 면적 중 하나 이상을 입력해야 합니다.")

    amount_threshold = _get_positive_float(config, f"{transaction}_amount_threshold")
    area_threshold = _get_positive_float(config, f"{transaction}_area_threshold")
    deliberation_threshold = _get_positive_float(config, "deliberation_amount_threshold")

    if amount_won >= amount_threshold or area_sqm >= area_threshold:
        decision: DecisionType = "심의 + 관리계획 수립"
        reason = (
            f"{label} 기준({_format_won(amount_threshold)} 이상 또는 "
            f"{area_threshold:,.0f}㎡ 이상)에 해당합니다."
        )
        if deliberation_skip is not None:
            reason += " 관리계획 대상이므로 선택한 심의 생략 사유는 적용되지 않습니다."
    elif amount_won > deliberation_threshold and deliberation_skip is not None:
        decision = "심의 생략 가능"
        reason = f"선택한 사유에 따라 심의를 생략할 수 있습니다: {deliberation_skip.label}"
    elif amount_won > deliberation_threshold:
        decision = "심의"
        reason = f"{label} 기준({_format_won(deliberation_threshold)} 초과)에 해당합니다."
    else:
        decision = "심의 생략 가능"
        reason = (
            f"{label} 기준가격이 {_format_won(deliberation_threshold)} 이하이고 "
            "관리계획 기준에 해당하지 않아 심의를 생략할 수 있습니다."
        )

    trace.append(
        {
            "step_key": "D2",
            "prompt": f"{label} 수치 판정",
            "decision": decision,
            "snapshot": {
                "amount_won": amount_won,
                "area_sqm": area_sqm,
                f"{transaction}_amount_threshold": amount_threshold,
                f"{transaction}_area_threshold": area_threshold,
                "deliberation_amount_threshold": deliberation_threshold,
            },
        }
    )
    return RuleResult(decision, reason, trace)


def evaluate_answers(answers: dict[str, Any], config: dict[str, Any]) -> RuleResult:
    """저장된 답변으로 최종 결정을 계산한다. 입력이 불완전하면 RuleInputError를 던진다."""
    selected_rule_item = answers.get("selected_rule_item")
    if not selected_rule_item:
        raise RuleInputError("사례 유형을 선택해야 합니다.")
    item = LABEL_TO_ITEM.get(selected_rule_item) if isinstance(selected_rule_item, str) else None
    if item is None:
        raise RuleInputError("등록되지 않은 사례 유형입니다.")

    exception = _resolve_exception(item, answers)
    excluded = exception is not None and exception.effect == "exclude_all"
    deliberation_skip = exception if exception is not None and not excluded else None

    trace: list[dict[str, Any]] = [
        {
            "step_key": "D1",
            "prompt": "예외 적용 여부",
            "decision": "예외 적용" if excluded else "심의 생략 사유 선택" if deliberation_skip else "예외 미적용",
            "snapshot": {
                "selected_rule_item": item.label,
                "transaction": item.transaction,
                "exception_reason_code": exception.code if exception else "none",
            },
        }
    ]

    if excluded:
        return RuleResult(
            "심의/관리계획 제외",
            "예외 사유에 해당하여 관리계획 대상에서 제외되고 심의를 생략할 수 있습니다.",
            trace,
        )

    if item.transaction is not None:
        return _evaluate_transaction(item, answers, config, trace, deliberation_skip)

    final_decision = decision_for_group(item.group)
    trace.append(
        {
            "step_key": "D2",
            "prompt": "사례 유형 해석",
            "decision": final_decision,
            "snapshot": {"selected_rule_item": item.label, "resolved_group": item.group},
        }
    )

    reason_map = {
        "심의 + 관리계획 변경 수립": "사례 유형이 관리계획 변경 수립 대상에 해당합니다.",
        "심의 + 관리계획 수립": "사례 유형이 관리계획 수립 대상에 해당합니다.",
        "심의": "사례 유형이 심의 대상에 해당합니다.",
    }
    return RuleResult(final_decision, reason_map[final_decision], trace)
