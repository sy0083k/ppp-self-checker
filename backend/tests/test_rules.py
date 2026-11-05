import pytest

from app.rule_catalog import SAMPLE_CASES
from app.rules import RuleInputError, evaluate_answers


def test_exception_applies_for_property_related_item() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "court_judgment",
            "amount_won": 1_000,
            "area_sqm": 1,
        },
        {},
    )
    assert result.final_decision == "심의/관리계획 제외"


def test_exception_ignored_for_non_property_related_item() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "행정재산의 용도변경·폐지",
            "exception_reason_code": "court_judgment",
        },
        {},
    )
    assert result.final_decision == "심의"


def test_exception_disabled_for_plan_change_item() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산관리계획 수립 후 취득·처분 대상 공유재산의 위치 변경",
            "exception_reason_code": "court_judgment",
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 변경 수립"


def test_acquisition_plan_setup_by_amount() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 1_000_000_000,
            "area_sqm": 100,
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_acquisition_plan_setup_by_area() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 10_000_000,
            "area_sqm": 1000,
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_acquisition_deliberation_by_amount() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 50_000_001,
            "area_sqm": 999,
        },
        {},
    )
    assert result.final_decision == "심의"


def test_acquisition_non_target() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 50_000_000,
            "area_sqm": 999,
        },
        {},
    )
    assert result.final_decision == "심의 생략 가능"


def test_disposal_plan_setup_by_area() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 처분",
            "exception_reason_code": "none",
            "amount_won": 10_000_000,
            "area_sqm": 2000,
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_plan_change_item() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산관리계획 수립 후 취득·처분 대상 공유재산의 위치 변경",
            "exception_reason_code": "none",
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 변경 수립"


def test_unknown_item_is_rejected() -> None:
    with pytest.raises(RuleInputError, match="등록되지 않은 사례 유형"):
        evaluate_answers({"selected_rule_item": "알 수 없는 항목"}, {})


def test_missing_item_is_rejected() -> None:
    with pytest.raises(RuleInputError, match="사례 유형을 선택"):
        evaluate_answers({}, {})


@pytest.mark.parametrize("answers", [{}, {"amount_won": 0, "area_sqm": 0}, {"amount_won": None}])
def test_transaction_without_numbers_is_rejected(answers: dict) -> None:
    with pytest.raises(RuleInputError, match="하나 이상을 입력"):
        evaluate_answers({"selected_rule_item": "공유재산의 취득", **answers}, {})


@pytest.mark.parametrize("value", ["abc", "1,500,000,000", True, -5, float("inf"), float("nan")])
def test_invalid_number_is_rejected(value: object) -> None:
    with pytest.raises(RuleInputError):
        evaluate_answers({"selected_rule_item": "공유재산의 취득", "amount_won": value}, {})


def test_unknown_exception_code_is_rejected() -> None:
    with pytest.raises(RuleInputError, match="등록되지 않은 예외 사유"):
        evaluate_answers(
            {"selected_rule_item": "공유재산의 취득", "amount_won": 2_000_000_000, "exception_reason_code": "made_up"},
            {},
        )


@pytest.mark.parametrize(
    ("item", "code"),
    [
        ("공유재산의 처분", "tax_payment_in_kind"),
        ("공유재산의 처분", "same_purpose_scale_replacement"),
        ("공유재산의 취득", "factory_site_sale_sme"),
        ("공유재산의 취득", "urban_renewal_free_grant"),
    ],
)
def test_exception_for_other_transaction_is_rejected(item: str, code: str) -> None:
    with pytest.raises(RuleInputError, match="적용할 수 없습니다"):
        evaluate_answers(
            {"selected_rule_item": item, "amount_won": 2_000_000_000, "exception_reason_code": code},
            {},
        )


def test_reason_text_follows_configured_thresholds() -> None:
    result = evaluate_answers(
        {"selected_rule_item": "공유재산의 취득", "amount_won": 2_000_000_000},
        {"acquisition_amount_threshold": 2_000_000_000, "acquisition_area_threshold": 6000},
    )
    assert result.final_reason == "취득 기준(20억원 이상 또는 6,000㎡ 이상)에 해당합니다."


def test_amount_equal_to_deliberation_threshold_is_not_deliberation() -> None:
    result = evaluate_answers({"selected_rule_item": "공유재산의 취득", "amount_won": 50_000_000}, {})
    assert result.final_decision == "심의 생략 가능"


def test_trace_records_korean_decision_for_print() -> None:
    result = evaluate_answers({"selected_rule_item": "공유재산의 취득", "amount_won": 60_000_000}, {})
    assert [step["decision"] for step in result.trace] == ["예외 미적용", "심의"]


def test_amount_at_or_below_deliberation_threshold_can_skip_deliberation() -> None:
    result = evaluate_answers({"selected_rule_item": "공유재산의 처분", "amount_won": 50_000_000, "area_sqm": 10}, {})
    assert result.final_decision == "심의 생략 가능"
    assert "심의를 생략할 수 있습니다" in result.final_reason


def test_cheap_land_over_area_threshold_still_needs_plan() -> None:
    result = evaluate_answers({"selected_rule_item": "공유재산의 취득", "amount_won": 40_000_000, "area_sqm": 1000}, {})
    assert result.final_decision == "심의 + 관리계획 수립"


def test_minimum_lot_skips_deliberation_when_not_plan_target() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 처분",
            "amount_won": 80_000_000,
            "area_sqm": 50,
            "exception_reason_code": "below_minimum_lot_area",
        },
        {},
    )
    assert result.final_decision == "심의 생략 가능"
    assert "최소 분할면적" in result.final_reason
    assert result.trace[0]["decision"] == "심의 생략 사유 선택"


def test_minimum_lot_does_not_remove_plan_requirement() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "amount_won": 1_000_000_000,
            "area_sqm": 50,
            "exception_reason_code": "below_minimum_lot_area",
        },
        {},
    )
    assert result.final_decision == "심의 + 관리계획 수립"
    assert "적용되지 않습니다" in result.final_reason


def test_minimum_lot_still_requires_numbers() -> None:
    with pytest.raises(RuleInputError, match="하나 이상을 입력"):
        evaluate_answers(
            {"selected_rule_item": "공유재산의 취득", "exception_reason_code": "below_minimum_lot_area"},
            {},
        )


@pytest.mark.parametrize("sample", SAMPLE_CASES, ids=lambda sample: sample.title)
def test_sample_cases_produce_expected_decision(sample) -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": sample.rule_item,
            "exception_reason_code": sample.exception_reason_code,
            "amount_won": sample.amount_won,
            "area_sqm": sample.area_sqm,
        },
        {},
    )
    assert result.final_decision == sample.expected_decision


def test_acquisition_amount_threshold_override_changes_decision() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 100_000_000,
            "area_sqm": 100,
        },
        {
            "acquisition_amount_threshold": 100_000_000,
            "disposal_amount_threshold": 1_000_000_000,
            "acquisition_area_threshold": 1000,
            "disposal_area_threshold": 2000,
            "deliberation_amount_threshold": 50_000_000,
        },
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_disposal_area_threshold_override_changes_decision() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 처분",
            "exception_reason_code": "none",
            "amount_won": 10_000_000,
            "area_sqm": 1500,
        },
        {
            "acquisition_amount_threshold": 1_000_000_000,
            "disposal_amount_threshold": 1_000_000_000,
            "acquisition_area_threshold": 1000,
            "disposal_area_threshold": 1500,
            "deliberation_amount_threshold": 50_000_000,
        },
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_disposal_amount_threshold_override_changes_decision() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 처분",
            "exception_reason_code": "none",
            "amount_won": 100_000_000,
            "area_sqm": 100,
        },
        {
            "acquisition_amount_threshold": 1_000_000_000,
            "disposal_amount_threshold": 100_000_000,
            "acquisition_area_threshold": 1000,
            "disposal_area_threshold": 2000,
            "deliberation_amount_threshold": 50_000_000,
        },
    )
    assert result.final_decision == "심의 + 관리계획 수립"


def test_private_sale_threshold_override_changes_decision() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 10_000_001,
            "area_sqm": 10,
        },
        {
            "acquisition_amount_threshold": 1_000_000_000,
            "disposal_amount_threshold": 1_000_000_000,
            "acquisition_area_threshold": 1000,
            "disposal_area_threshold": 2000,
            "deliberation_amount_threshold": 10_000_000,
        },
    )
    assert result.final_decision == "심의"


def test_invalid_config_values_fall_back_to_defaults() -> None:
    result = evaluate_answers(
        {
            "selected_rule_item": "공유재산의 취득",
            "exception_reason_code": "none",
            "amount_won": 50_000_000,
            "area_sqm": 999,
        },
        {
            "acquisition_amount_threshold": "bad",
            "disposal_amount_threshold": None,
            "acquisition_area_threshold": -1,
            "disposal_area_threshold": None,
            "deliberation_amount_threshold": 0,
        },
    )
    assert result.final_decision == "심의 생략 가능"
