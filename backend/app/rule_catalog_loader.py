from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

import yaml

CATALOG_SCHEMA_VERSION = 1
ALLOWED_GROUPS = {"deliberation", "plan_setup", "plan_change"}
ALLOWED_TRANSACTIONS = ("acquisition", "disposal")
# exclude_all: 관리계획에서 제외되고 심의도 생략 가능. skip_deliberation: 심의만 생략 가능.
ALLOWED_EXCEPTION_EFFECTS = ("exclude_all", "skip_deliberation")
ALLOWED_DECISIONS = {
    "심의/관리계획 제외",
    "심의 + 관리계획 변경 수립",
    "심의 + 관리계획 수립",
    "심의",
    "심의 생략 가능",
}
CATALOGS_DIR = Path(__file__).resolve().parent.parent / "rules" / "catalogs"


@dataclass(frozen=True)
class CatalogRuleItem:
    label: str
    group: str
    laws: list[str]
    transaction: str | None = None


@dataclass(frozen=True)
class CatalogExceptionOption:
    code: str
    label: str
    applies_to: tuple[str, ...] = ALLOWED_TRANSACTIONS
    effect: str = "exclude_all"


@dataclass(frozen=True)
class CatalogSampleCase:
    title: str
    rule_item: str
    exception_reason_code: str
    amount_won: float
    area_sqm: float
    expected_decision: str


@dataclass(frozen=True)
class CatalogData:
    municipality_code: str
    municipality_name: str
    rule_version: str
    thresholds: dict[str, float]
    source_rule_items: list[CatalogRuleItem]
    exception_reason_options: list[CatalogExceptionOption]
    sample_cases: list[CatalogSampleCase]


def load_catalog(municipality_code: str) -> CatalogData:
    code = str(municipality_code).strip()
    if not code:
        raise ValueError("Catalog validation failed: municipality_code must be a non-empty string.")

    path = CATALOGS_DIR / f"{code}.yaml"
    if not path.exists():
        raise ValueError(f"Catalog validation failed: {path} does not exist.")

    raw = path.read_bytes()
    parsed = yaml.safe_load(raw.decode("utf-8"))

    if not isinstance(parsed, dict):
        raise ValueError(f"Catalog validation failed: {path}: root must be a mapping.")

    _validate_schema_version(parsed, path)
    file_code = _require_non_empty_str(parsed, "municipality_code", path)
    if file_code != code:
        raise ValueError(
            f"Catalog validation failed: {path}: municipality_code '{file_code}' does not match requested '{code}'."
        )

    source_rule_items = _validate_source_rule_items(parsed, path)
    exception_reason_options = _validate_exception_reason_options(parsed, path)
    thresholds = _validate_thresholds(parsed, path)
    sample_cases = _validate_sample_cases(parsed, path, source_rule_items, exception_reason_options)

    municipality_name = parsed.get("municipality_name", file_code)
    if not isinstance(municipality_name, str) or not municipality_name.strip():
        raise ValueError(f"Catalog validation failed: {path}: municipality_name must be a non-empty string.")

    return CatalogData(
        municipality_code=file_code,
        municipality_name=municipality_name.strip(),
        rule_version=sha256(raw).hexdigest()[:12],
        thresholds=thresholds,
        source_rule_items=source_rule_items,
        exception_reason_options=exception_reason_options,
        sample_cases=sample_cases,
    )


def _validate_schema_version(parsed: dict[str, Any], path: Path) -> None:
    value = parsed.get("schema_version")
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"Catalog validation failed: {path}: schema_version must be an integer.")
    if value != CATALOG_SCHEMA_VERSION:
        raise ValueError(
            f"Catalog validation failed: {path}: schema_version must be {CATALOG_SCHEMA_VERSION}, got {value}."
        )


def _validate_source_rule_items(parsed: dict[str, Any], path: Path) -> list[CatalogRuleItem]:
    value = parsed.get("source_rule_items")
    if not isinstance(value, list) or not value:
        raise ValueError(f"Catalog validation failed: {path}: source_rule_items must be a non-empty list.")

    result: list[CatalogRuleItem] = []
    labels: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(
                f"Catalog validation failed: {path}: source_rule_items[{index}] must be a mapping."
            )

        label = _require_non_empty_str(item, "label", path, f"source_rule_items[{index}]")
        group = _require_non_empty_str(item, "group", path, f"source_rule_items[{index}]")
        if group not in ALLOWED_GROUPS:
            allowed = ", ".join(sorted(ALLOWED_GROUPS))
            raise ValueError(
                f"Catalog validation failed: {path}: source_rule_items[{index}].group "
                f"must be one of [{allowed}], got '{group}'."
            )

        if label in labels:
            raise ValueError(
                f"Catalog validation failed: {path}: duplicated source_rule_items label '{label}'."
            )
        labels.add(label)
        laws_raw = item.get("laws")
        if not isinstance(laws_raw, list) or not laws_raw:
            raise ValueError(
                f"Catalog validation failed: {path}: source_rule_items[{index}].laws "
                "must be a non-empty list."
            )
        laws: list[str] = []
        for law_index, law in enumerate(laws_raw):
            if not isinstance(law, str) or not law.strip():
                raise ValueError(
                    f"Catalog validation failed: {path}: source_rule_items[{index}].laws[{law_index}] "
                    "must be a non-empty string."
                )
            laws.append(law.strip())

        transaction = item.get("transaction")
        if transaction is not None and transaction not in ALLOWED_TRANSACTIONS:
            allowed = ", ".join(ALLOWED_TRANSACTIONS)
            raise ValueError(
                f"Catalog validation failed: {path}: source_rule_items[{index}].transaction "
                f"must be one of [{allowed}], got '{transaction}'."
            )

        result.append(CatalogRuleItem(label=label, group=group, laws=laws, transaction=transaction))

    return result


def _validate_exception_reason_options(parsed: dict[str, Any], path: Path) -> list[CatalogExceptionOption]:
    value = parsed.get("exception_reason_options")
    if not isinstance(value, list):
        raise ValueError(f"Catalog validation failed: {path}: exception_reason_options must be a list.")

    result: list[CatalogExceptionOption] = []
    codes: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(
                f"Catalog validation failed: {path}: exception_reason_options[{index}] must be a mapping."
            )

        code = _require_non_empty_str(item, "code", path, f"exception_reason_options[{index}]")
        label = _require_non_empty_str(item, "label", path, f"exception_reason_options[{index}]")
        if code in codes:
            raise ValueError(
                f"Catalog validation failed: {path}: duplicated exception_reason_options code '{code}'."
            )
        codes.add(code)
        applies_to = _validate_applies_to(item, code, path, index)
        effect = item.get("effect", "exclude_all")
        if effect not in ALLOWED_EXCEPTION_EFFECTS:
            allowed = ", ".join(ALLOWED_EXCEPTION_EFFECTS)
            raise ValueError(
                f"Catalog validation failed: {path}: exception_reason_options[{index}].effect "
                f"must be one of [{allowed}], got '{effect}'."
            )
        result.append(CatalogExceptionOption(code=code, label=label, applies_to=applies_to, effect=effect))

    return result


def _validate_applies_to(item: dict[str, Any], code: str, path: Path, index: int) -> tuple[str, ...]:
    if code == "none":
        return ALLOWED_TRANSACTIONS

    value = item.get("applies_to")
    if (
        not isinstance(value, list)
        or not value
        or any(entry not in ALLOWED_TRANSACTIONS for entry in value)
    ):
        allowed = ", ".join(ALLOWED_TRANSACTIONS)
        raise ValueError(
            f"Catalog validation failed: {path}: exception_reason_options[{index}].applies_to "
            f"must be a non-empty list from [{allowed}]."
        )
    return tuple(value)


def _validate_sample_cases(
    parsed: dict[str, Any],
    path: Path,
    items: list[CatalogRuleItem],
    options: list[CatalogExceptionOption],
) -> list[CatalogSampleCase]:
    value = parsed.get("sample_cases", [])
    if not isinstance(value, list):
        raise ValueError(f"Catalog validation failed: {path}: sample_cases must be a list.")

    labels = {item.label for item in items}
    codes = {option.code for option in options}
    result: list[CatalogSampleCase] = []
    for index, item in enumerate(value):
        prefix = f"sample_cases[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"Catalog validation failed: {path}: {prefix} must be a mapping.")

        title = _require_non_empty_str(item, "title", path, prefix)
        rule_item = _require_non_empty_str(item, "rule_item", path, prefix)
        if rule_item not in labels:
            raise ValueError(f"Catalog validation failed: {path}: {prefix}.rule_item is not a known label.")
        code = str(item.get("exception_reason_code", "none"))
        if code not in codes:
            raise ValueError(f"Catalog validation failed: {path}: {prefix}.exception_reason_code is unknown.")
        expected = _require_non_empty_str(item, "expected_decision", path, prefix)
        if expected not in ALLOWED_DECISIONS:
            raise ValueError(f"Catalog validation failed: {path}: {prefix}.expected_decision is unknown.")

        result.append(
            CatalogSampleCase(
                title=title,
                rule_item=rule_item,
                exception_reason_code=code,
                amount_won=float(item.get("amount_won", 0)),
                area_sqm=float(item.get("area_sqm", 0)),
                expected_decision=expected,
            )
        )

    return result


def _validate_thresholds(parsed: dict[str, Any], path: Path) -> dict[str, float]:
    value = parsed.get("thresholds")
    if not isinstance(value, dict):
        raise ValueError(f"Catalog validation failed: {path}: thresholds must be a mapping.")

    required_keys = (
        "acquisition_amount_threshold",
        "disposal_amount_threshold",
        "acquisition_area_threshold",
        "disposal_area_threshold",
        "deliberation_amount_threshold",
    )

    result: dict[str, float] = {}
    for key in required_keys:
        raw = value.get(key)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(
                f"Catalog validation failed: {path}: thresholds.{key} must be a positive number."
            )
        number = float(raw)
        if number <= 0:
            raise ValueError(
                f"Catalog validation failed: {path}: thresholds.{key} must be a positive number."
            )
        result[key] = number

    return result


def _require_non_empty_str(
    values: dict[str, Any],
    key: str,
    path: Path,
    prefix: str | None = None,
) -> str:
    value = values.get(key)
    if not isinstance(value, str) or not value.strip():
        key_name = f"{prefix}.{key}" if prefix else key
        raise ValueError(f"Catalog validation failed: {path}: {key_name} must be a non-empty string.")
    return value.strip()
