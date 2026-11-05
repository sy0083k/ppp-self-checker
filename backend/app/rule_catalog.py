from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

from .config import settings
from .rule_catalog_loader import CatalogExceptionOption, CatalogSampleCase, load_catalog

DecisionType = Literal[
    "심의/관리계획 제외",
    "심의 + 관리계획 변경 수립",
    "심의 + 관리계획 수립",
    "심의",
    "심의 생략 가능",
]

RuleGroup = Literal["plan_change", "plan_setup", "deliberation"]
TransactionType = Literal["acquisition", "disposal"]


@dataclass(frozen=True)
class SourceRuleItem:
    label: str
    group: RuleGroup
    laws: list[str]
    transaction: TransactionType | None = None


_catalog = load_catalog(settings.catalog_municipality)
CATALOG_MUNICIPALITY: str = _catalog.municipality_code
CATALOG_MUNICIPALITY_NAME: str = _catalog.municipality_name
CATALOG_RULE_VERSION: str = _catalog.rule_version
CATALOG_THRESHOLDS: dict[str, float] = _catalog.thresholds

SOURCE_RULE_ITEMS: list[SourceRuleItem] = [
    SourceRuleItem(
        label=item.label,
        group=cast(RuleGroup, item.group),
        laws=item.laws,
        transaction=cast("TransactionType | None", item.transaction),
    )
    for item in _catalog.source_rule_items
]

EXCEPTION_REASON_OPTIONS: list[CatalogExceptionOption] = _catalog.exception_reason_options
SAMPLE_CASES: list[CatalogSampleCase] = _catalog.sample_cases

LABEL_TO_ITEM: dict[str, SourceRuleItem] = {item.label: item for item in SOURCE_RULE_ITEMS}
CODE_TO_EXCEPTION: dict[str, CatalogExceptionOption] = {item.code: item for item in EXCEPTION_REASON_OPTIONS}


def decision_for_group(group: RuleGroup) -> DecisionType:
    if group == "plan_change":
        return "심의 + 관리계획 변경 수립"
    if group == "plan_setup":
        return "심의 + 관리계획 수립"
    return "심의"
