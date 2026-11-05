from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import make_app, migrate
from sqlalchemy import create_engine, text

from app.config import settings
from app.main import create_app

ACQUISITION = "공유재산의 취득"
CASE = {"department": "재산관리과", "project_name": "가상 사업", "manager_name": "가상", "admin_phone": "0000"}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(make_app(f"sqlite+pysqlite:///{tmp_path / 'api.db'}"), raise_server_exceptions=False)


def _create(client: TestClient, **overrides: Any) -> str:
    return client.post("/api/v1/diagnoses", json={**CASE, **overrides}).json()["id"]


def _answer(client: TestClient, case_id: str, **answers: Any) -> Any:
    return client.post(
        f"/api/v1/diagnoses/{case_id}/answers",
        json={"answers": [{"question_code": key, "value": value} for key, value in answers.items()]},
    )


def _evaluate(client: TestClient, case_id: str) -> Any:
    return client.post(f"/api/v1/diagnoses/{case_id}/evaluate")


def test_evaluate_without_answers_is_rejected(client: TestClient) -> None:
    case_id = _create(client)

    response = _evaluate(client, case_id)

    assert response.status_code == 422
    assert client.get(f"/api/v1/diagnoses/{case_id}").json()["final_decision"] is None


def test_evaluate_with_empty_numbers_returns_message(client: TestClient) -> None:
    case_id = _create(client)
    _answer(client, case_id, selected_rule_item=ACQUISITION, amount_won=0, area_sqm=0)

    response = _evaluate(client, case_id)

    assert response.status_code == 422
    assert "하나 이상을 입력" in response.json()["detail"]


def test_duplicate_question_code_is_rejected_not_500(client: TestClient) -> None:
    case_id = _create(client)

    response = client.post(
        f"/api/v1/diagnoses/{case_id}/answers",
        json={"answers": [{"question_code": "amount_won", "value": 1}, {"question_code": "amount_won", "value": 2}]},
    )

    assert response.status_code == 422


def test_unknown_question_code_is_rejected(client: TestClient) -> None:
    case_id = _create(client)

    assert _answer(client, case_id, whatever=1).status_code == 422


def test_unknown_municipality_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/diagnoses", json={**CASE, "municipality_code": "BUSAN"})

    assert response.status_code == 422


def test_changing_answers_clears_stale_decision(client: TestClient) -> None:
    case_id = _create(client)
    _answer(client, case_id, selected_rule_item=ACQUISITION, amount_won=2_000_000_000)
    _evaluate(client, case_id)

    _answer(client, case_id, amount_won=1)

    body = client.get(f"/api/v1/diagnoses/{case_id}").json()
    assert body["final_decision"] is None
    assert body["final_reason"] is None
    assert body["traces"] == []
    assert len(body["evaluations"]) == 1


def test_reevaluation_keeps_previous_results(client: TestClient) -> None:
    case_id = _create(client)
    _answer(client, case_id, selected_rule_item=ACQUISITION, amount_won=2_000_000_000)
    _evaluate(client, case_id)
    _answer(client, case_id, amount_won=60_000_000)
    _evaluate(client, case_id)

    body = client.get(f"/api/v1/diagnoses/{case_id}").json()

    assert body["final_decision"] == "심의"
    first, second = body["evaluations"]
    assert (first["sequence"], first["final_decision"]) == (1, "심의 + 관리계획 수립")
    assert first["answers"]["amount_won"] == 2_000_000_000
    assert first["traces"][1]["snapshot"]["amount_won"] == 2_000_000_000
    assert (second["sequence"], second["final_decision"]) == (2, "심의")
    assert second["answers"]["amount_won"] == 60_000_000
    assert len(first["rule_version"]) == 12
    assert first["created_at"].endswith("+09:00")


def test_list_excludes_details_but_date_filter_uses_kst(client: TestClient) -> None:
    _create(client)
    kst = timezone(timedelta(hours=9))
    now = datetime.now(timezone.utc)

    def count(**params: str) -> int:
        return len(client.get("/api/v1/diagnoses", params=params).json()["items"])

    assert count(**{"from": (now.astimezone(kst) - timedelta(minutes=1)).isoformat()}) == 1
    assert count(**{"from": (now.astimezone(kst) + timedelta(minutes=1)).isoformat()}) == 0
    assert count(to=(now.astimezone(kst) + timedelta(minutes=1)).isoformat()) == 1
    assert count(to=(now.astimezone(kst) - timedelta(minutes=1)).isoformat()) == 0
    assert count(**{"from": (now - timedelta(minutes=1)).isoformat()}) == 1


def test_department_filter_matches_partially(client: TestClient) -> None:
    _create(client)

    def count(department: str) -> int:
        return len(client.get("/api/v1/diagnoses", params={"department": department}).json()["items"])

    assert count("재산") == 1
    assert count("%") == 0


def test_demo_mode_replaces_personal_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "demo_mode", True)

    body = client.post(
        "/api/v1/diagnoses", json={**CASE, "manager_name": "실명", "admin_phone": "010-1234-5678"}
    ).json()

    assert body["manager_name"] == "가상 담당자"
    assert body["admin_phone"] == "000-0000"
    assert client.get("/api/v1/app-config").json()["demo_mode"] is True


def test_app_config_and_health(client: TestClient) -> None:
    config = client.get("/api/v1/app-config").json()

    assert config["municipality_code"] == "SEOSAN"
    assert config["municipality_name"] == "서산시"
    assert config["demo_mode"] is False
    assert len(config["sample_cases"]) >= 1
    assert client.get("/health").json() == {"status": "ok"}


def test_frontend_is_served_when_built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>판별 도구</title>", encoding="utf-8")
    monkeypatch.setattr(settings, "frontend_dist", str(dist))

    app: FastAPI = make_app(f"sqlite+pysqlite:///{tmp_path / 'static.db'}")
    client = TestClient(app)

    assert "판별 도구" in client.get("/").text
    assert client.get("/api/v1/app-config").status_code == 200


def test_startup_fails_explicitly_when_not_migrated(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        create_app(f"sqlite+pysqlite:///{tmp_path / 'empty.db'}")


def test_app_restarts_on_migrated_db(tmp_path: Path) -> None:
    url = f"sqlite+pysqlite:///{tmp_path / 'again.db'}"
    migrate(url)
    migrate(url)

    assert create_app(url).state.engine is not None


def test_decision_rename_updates_current_values_but_not_history(tmp_path: Path) -> None:
    url = f"sqlite+pysqlite:///{tmp_path / 'rename.db'}"
    migrate(url, "0003_diagnosis_evaluation")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO diagnosis_case (id, department, project_name, manager_name, admin_phone, "
                "municipality_code, final_decision) VALUES ('c1', 'd', 'p', 'm', '0', 'SEOSAN', '심의 비대상')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO diagnosis_trace (case_id, step_key, prompt, decision, snapshot) "
                "VALUES ('c1', 'D2', 'q', '심의 비대상', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO diagnosis_evaluation (case_id, sequence, final_decision, final_reason, answers, "
                "traces, rule_version) VALUES ('c1', 1, '심의 비대상', 'r', '{}', '[]', 'v')"
            )
        )

    migrate(url)

    with engine.connect() as connection:
        assert connection.scalar(text("SELECT final_decision FROM diagnosis_case")) == "심의 생략 가능"
        assert connection.scalar(text("SELECT decision FROM diagnosis_trace")) == "심의 생략 가능"
        assert connection.scalar(text("SELECT final_decision FROM diagnosis_evaluation")) == "심의 비대상"
    engine.dispose()
