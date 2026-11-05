from pathlib import Path

import pytest

from app import rule_catalog_loader as loader


def _write_catalog(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


def _base_yaml(source_rule_items: str) -> str:
    return f"""
schema_version: 1
municipality_code: SEOSAN
thresholds:
  acquisition_amount_threshold: 1000000000
  disposal_amount_threshold: 1000000000
  acquisition_area_threshold: 1000
  disposal_area_threshold: 2000
  deliberation_amount_threshold: 50000000
source_rule_items:
{source_rule_items}
exception_reason_options:
  - code: none
    label: 해당 없음
""".strip()


def test_load_catalog_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        _base_yaml(
            """
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
""".rstrip()
        ),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    catalog = loader.load_catalog("SEOSAN")

    assert catalog.municipality_code == "SEOSAN"
    assert catalog.source_rule_items[0].group == "deliberation"
    assert catalog.source_rule_items[0].laws == ["공유재산 및 물품 관리법 제16조"]
    assert catalog.exception_reason_options[0].code == "none"
    assert catalog.exception_reason_options[0].label == "해당 없음"
    assert catalog.exception_reason_options[0].applies_to == ("acquisition", "disposal")
    assert len(catalog.rule_version) == 12
    assert catalog.municipality_name == "SEOSAN"


def test_load_catalog_rejects_invalid_group(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        _base_yaml(
            """
  - label: 공유재산의 취득
    group: wrong_group
    laws:
      - 공유재산 및 물품 관리법 제16조
""".rstrip()
        ),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="group"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_duplicated_label(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        _base_yaml(
            """
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
  - label: 공유재산의 취득
    group: plan_change
    laws:
      - 공유재산 및 물품 관리법 시행령 제7조의2
""".rstrip()
        ),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="duplicated source_rule_items label"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_missing_required_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        """
schema_version: 1
municipality_code: SEOSAN
thresholds:
  acquisition_amount_threshold: 1000000000
  disposal_amount_threshold: 1000000000
  acquisition_area_threshold: 1000
  disposal_area_threshold: 2000
  deliberation_amount_threshold: 50000000
exception_reason_options:
  - code: none
    label: 해당 없음
""".strip(),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="source_rule_items"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_duplicated_exception_code(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        """
schema_version: 1
municipality_code: SEOSAN
thresholds:
  acquisition_amount_threshold: 1000000000
  disposal_amount_threshold: 1000000000
  acquisition_area_threshold: 1000
  disposal_area_threshold: 2000
  deliberation_amount_threshold: 50000000
source_rule_items:
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
exception_reason_options:
  - code: none
    label: 해당 없음
  - code: none
    label: 중복
""".strip(),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="duplicated exception_reason_options code"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_wrong_schema_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        """
schema_version: 2
municipality_code: SEOSAN
thresholds:
  acquisition_amount_threshold: 1000000000
  disposal_amount_threshold: 1000000000
  acquisition_area_threshold: 1000
  disposal_area_threshold: 2000
  deliberation_amount_threshold: 50000000
source_rule_items:
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
exception_reason_options:
  - code: none
    label: 해당 없음
""".strip(),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="schema_version"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="does not exist"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_missing_thresholds(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        """
schema_version: 1
municipality_code: SEOSAN
source_rule_items:
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
exception_reason_options:
  - code: none
    label: 해당 없음
""".strip(),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="thresholds"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_invalid_threshold_value(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        """
schema_version: 1
municipality_code: SEOSAN
thresholds:
  acquisition_amount_threshold: 0
  disposal_amount_threshold: 1000000000
  acquisition_area_threshold: 1000
  disposal_area_threshold: 2000
  deliberation_amount_threshold: 50000000
source_rule_items:
  - label: 공유재산의 취득
    group: deliberation
    laws:
      - 공유재산 및 물품 관리법 제16조
exception_reason_options:
  - code: none
    label: 해당 없음
""".strip(),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="thresholds.acquisition_amount_threshold"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_missing_laws(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        _base_yaml(
            """
  - label: 공유재산의 취득
    group: deliberation
""".rstrip()
        ),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="laws"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_empty_laws(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(
        tmp_path / "SEOSAN.yaml",
        _base_yaml(
            """
  - label: 공유재산의 취득
    group: deliberation
    laws: []
""".rstrip()
        ),
    )
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="laws"):
        loader.load_catalog("SEOSAN")


_ITEM = """
  - label: 공유재산의 취득
    group: deliberation
    transaction: acquisition
    laws:
      - 법령
""".rstrip()


def test_load_catalog_rejects_unknown_transaction(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _write_catalog(tmp_path / "SEOSAN.yaml", _base_yaml(_ITEM.replace("acquisition", "lease")))
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="transaction"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_requires_applies_to_for_exception(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = _base_yaml(_ITEM) + "\n  - code: court\n    label: 판결\n"
    _write_catalog(tmp_path / "SEOSAN.yaml", body)
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="applies_to"):
        loader.load_catalog("SEOSAN")


def test_load_catalog_rejects_sample_with_unknown_item(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = _base_yaml(_ITEM) + """
sample_cases:
  - title: 예시
    rule_item: 없는 항목
    expected_decision: 심의
"""
    _write_catalog(tmp_path / "SEOSAN.yaml", body)
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="rule_item"):
        loader.load_catalog("SEOSAN")


def test_seosan_catalog_marks_transactions_and_exception_scope() -> None:
    catalog = loader.load_catalog("SEOSAN")

    transactions = {item.label: item.transaction for item in catalog.source_rule_items if item.transaction}
    assert transactions == {"공유재산의 취득": "acquisition", "공유재산의 처분": "disposal"}
    scope = {option.code: option.applies_to for option in catalog.exception_reason_options}
    assert scope["tax_payment_in_kind"] == ("acquisition",)
    assert scope["factory_site_sale_sme"] == ("disposal",)


def test_load_catalog_rejects_unknown_exception_effect(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    body = _base_yaml(_ITEM) + "\n  - code: court\n    label: 판결\n    applies_to: [acquisition]\n    effect: wrong\n"
    _write_catalog(tmp_path / "SEOSAN.yaml", body)
    monkeypatch.setattr(loader, "CATALOGS_DIR", tmp_path)

    with pytest.raises(ValueError, match="effect"):
        loader.load_catalog("SEOSAN")


def test_seosan_catalog_cites_ordinance_articles() -> None:
    catalog = loader.load_catalog("SEOSAN")
    laws = {item.label: item.laws for item in catalog.source_rule_items}

    assert "서산시 공유재산 관리 조례 제5조제1항제5호" in laws["행정재산의 관리위탁 기간의 갱신"]
    assert "서산시 공유재산 관리 조례 제12조제3항(관리계획 대상)" in laws["공유재산의 취득"]
    assert catalog.thresholds["disposal_amount_threshold"] == 1_000_000_000
    effects = {option.code: option.effect for option in catalog.exception_reason_options}
    assert effects["below_minimum_lot_area"] == "skip_deliberation"
    assert effects["court_judgment"] == "exclude_all"


def test_seosan_catalog_follows_act_article_16() -> None:
    catalog = loader.load_catalog("SEOSAN")
    laws = {item.label: item.laws for item in catalog.source_rule_items}

    assert not any("감면" in label for label in laws)
    fee_item = next(label for label in laws if label.startswith("사용료(대부료) 면제"))
    assert laws[fee_item] == ["공유재산 및 물품 관리법 제16조제2항제5호"]
    plan_ground = "공유재산 및 물품 관리법 제16조제2항제1호(관리계획 대상인 경우)"
    assert plan_ground in laws["공유재산의 취득"]
    assert plan_ground in laws["공유재산의 처분"]
    plan_change_items = [item for item in catalog.source_rule_items if item.group == "plan_change"]
    assert all("공유재산 및 물품 관리법 제16조제2항제1호" in item.laws for item in plan_change_items)
    assert not any("제16조제2항제3호" in law for item in catalog.source_rule_items for law in item.laws)
