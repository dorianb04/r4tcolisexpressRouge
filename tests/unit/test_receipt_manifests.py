"""P06 bounded reconciliation using real commands and synthetic, file-backed data."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects import mssql
from sqlalchemy.exc import OperationalError

from operations.main import build_app
from operations.receipts import CreateManifest, receipt_query
from parcel_core.app import create_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    Access,
    Base,
    Constraint,
    Outbox,
    Parcel,
    ParcelEvent,
    ReceiptManifest,
    ReceiptManifestCommand,
    Transfer,
    engine_for,
    now,
    sessions_for,
)
from parcel_core.manage import grant_sql_permissions, migrate, prepare_receipt_schema
from parcel_core.settings import Settings

ROOT = "/operations/receipts/manifests"


@pytest.fixture
def receipts(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///" + str(tmp_path / "receipts.db"),
    )
    engine = engine_for(settings)
    migrate(engine)
    with sessions_for(engine)() as session:
        session.add_all([
            Parcel(id=key, warehouse="DEPOT-A") for key in ["A", "B", "C"]
        ] + [
            Parcel(id="D", warehouse="DEPOT-B"),
            Access(subject="demo-workshop", kind="warehouse", resource="DEPOT-A"),
            Access(subject="demo-tour", kind="warehouse", resource="DEPOT-A"),
        ])
        session.commit()
    with TestClient(build_app(settings, engine)) as client:
        env = SimpleNamespace(client=client, engine=engine, settings=settings)
        env.headers = lambda actor="atelier": {
            "Authorization": "Bearer " + demo_token(settings, actor),
        }
        env.post = lambda path, body, actor="atelier": client.post(
            path, json=body, headers=env.headers(actor),
        )
        env.get = lambda path, actor="atelier": client.get(path, headers=env.headers(actor))
        yield env


def manifest_body(**overrides):
    return {
        "event_id": str(uuid.uuid4()), "expected_version": 0, "warehouse": "DEPOT-A",
        "window_start": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        "window_end": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        "expected": ["A", "B"], **overrides,
    }


def create(env, **overrides):
    response = env.post(ROOT, manifest_body(**overrides))
    assert response.status_code == 200, response.text
    return ROOT + "/" + response.json()["id"]


def receive(env, parcel, **overrides):
    with sessions_for(env.engine)() as session:
        version = session.get(Parcel, parcel).version
    body = {
        "event_id": str(uuid.uuid4()), "expected_version": version, "action": "receive",
        "occurred_at": (datetime.now(UTC) - timedelta(minutes=2)).isoformat(),
        **overrides,
    }
    return env.post(f"/operations/parcels/{parcel}/commands", body), body


def close(env, path, **overrides):
    return env.post(path + "/close", {
        "event_id": str(uuid.uuid4()), "expected_version": 1, **overrides,
    })


def test_a_b_expected_a_c_received_closed_without_any_custody_side_effect(receipts):
    path = create(receipts)
    assert receipts.get(path).json()["reconciliation"]["expected_received"] == []
    assert receive(receipts, "A")[0].status_code == 200
    assert receive(receipts, "C")[0].status_code == 200
    with sessions_for(receipts.engine)() as session:
        before = {p.id: (p.stage, p.version, p.holder) for p in session.scalars(select(Parcel))}
        event_count = session.scalar(select(func.count()).select_from(ParcelEvent))
        outbox_count = session.scalar(select(func.count()).select_from(Outbox))
    assert close(receipts, path).status_code == 200
    result = receipts.get(path)
    assert result.headers["cache-control"] == "no-store"
    view = result.json()
    assert view["version"] == 2 and view["status"] == "Clôturé" and not view["stale"]
    snapshot = view["reconciliation"]
    assert snapshot["expected_received"] == ["A"]
    assert snapshot["expected_absent"] == ["B"]
    assert snapshot["unexpected_received"] == ["C"]
    assert snapshot["measured_weight"] is None
    assert "Inconnus" in snapshot["controls"]
    assert "Inconnues" in snapshot["measurements_status"]
    assert {r["parcel_id"] for r in snapshot["receipts"]} == {"A", "C"}
    with sessions_for(receipts.engine)() as session:
        assert before == {p.id: (p.stage, p.version, p.holder) for p in session.scalars(select(Parcel))}
        assert session.scalar(select(func.count()).select_from(ParcelEvent)) == event_count
        assert session.scalar(select(func.count()).select_from(Outbox)) == outbox_count
        assert session.scalar(select(func.count()).select_from(Transfer)) == 0
        assert session.scalar(select(func.count()).select_from(ReceiptManifestCommand)) == 2


@pytest.mark.parametrize("inside_window", [True, False])
def test_late_receipt_marks_closed_snapshot_stale_without_rewriting_or_rejecting_receipt(receipts, inside_window):
    path = create(receipts)
    assert close(receipts, path).status_code == 200
    frozen = receipts.get(path).json()["reconciliation"]
    occurred = datetime.now(UTC) - timedelta(minutes=2 if inside_window else 0)
    assert receive(receipts, "B", occurred_at=occurred.isoformat())[0].status_code == 200
    view = receipts.get(path).json()
    assert view["stale"] is True
    assert view["reconciliation"] == frozen
    assert "B" in frozen["expected_absent"]
    assert "nouveau manifeste" in view["next_action"]
    new_path = create(receipts, window_end=(datetime.now(UTC) + timedelta(seconds=1)).isoformat())
    assert receipts.get(new_path).json()["reconciliation"]["expected_received"] == ["B"]
    assert close(receipts, path).status_code == 409


def test_commands_are_idempotent_versioned_and_durable(receipts):
    body = manifest_body()
    first = receipts.post(ROOT, body)
    path = ROOT + "/" + first.json()["id"]
    for _ in range(10):
        replay = receipts.post(ROOT, body)
        assert replay.status_code == 200 and replay.json()["duplicate"] is True
    assert receipts.post(ROOT, {**body, "expected": ["A"]}).status_code == 409
    assert receipts.post(ROOT, body, "superviseur").status_code == 409
    closing = {"event_id": str(uuid.uuid4()), "expected_version": 1}
    assert receipts.post(path + "/close", closing).json()["version"] == 2
    assert receipts.post(path + "/close", closing).json() == {
        "id": body["event_id"], "version": 2, "duplicate": True,
    }
    assert receipts.post(path + "/close", {**closing, "expected_version": 2}).status_code == 409
    assert receipts.post(ROOT, body).json()["version"] == 1
    with sessions_for(receipts.engine)() as session:
        commands = session.scalars(select(ReceiptManifestCommand).order_by(
            ReceiptManifestCommand.recorded_at,
        )).all()
        assert len(commands) == 2 and all(c.actor == "demo-workshop" for c in commands)
        assert commands[0].payload == CreateManifest.model_validate(body).model_dump(mode="json")
        assert session.get(ReceiptManifest, body["event_id"]).version == 2


def test_receipt_metadata_is_server_set_and_replay_stays_idempotent(receipts):
    result, body = receive(receipts, "A")
    assert result.status_code == 200
    replay = receipts.post("/operations/parcels/A/commands", body)
    assert replay.status_code == 200 and replay.json()["duplicate"] is True
    with sessions_for(receipts.engine)() as session:
        event = session.get(ParcelEvent, body["event_id"])
        assert event.data["_receipt_warehouse"] == "DEPOT-A"
    assert receipts.post("/operations/parcels/B/commands", {
        **body, "event_id": str(uuid.uuid4()), "_receipt_warehouse": "DEPOT-B",
    }).status_code == 422


def test_received_transfer_uses_destination_not_the_previous_warehouse(receipts):
    with sessions_for(receipts.engine)() as session:
        session.get(Parcel, "A").warehouse = "DEPOT-B"
        session.get(Parcel, "A").stage = "Préparation"
        session.add(Transfer(id=str(uuid.uuid4()), parcel_id="A", sender="DEPOT-B",
                             destination="DEPOT-A"))
        session.commit()
    path = create(receipts)
    assert receive(receipts, "A")[0].status_code == 200
    result = receipts.get(path).json()["reconciliation"]
    assert result["expected_received"] == ["A"]
    assert result["expected_absent"] == ["B"]


def test_legacy_or_planned_events_are_not_silently_counted_as_receipts(receipts):
    with sessions_for(receipts.engine)() as session:
        session.add_all([
            ParcelEvent(id="legacy", parcel_id="A", action="receive", actor="old",
                        occurred_at=now() - timedelta(minutes=3), data={}),
            ParcelEvent(id="planned", parcel_id="B", action="release", actor="old",
                        occurred_at=now() - timedelta(minutes=2),
                        data={"_receipt_warehouse": "DEPOT-A"}),
        ])
        session.commit()
    view = receipts.get(create(receipts)).json()
    assert view["reconciliation"]["expected_absent"] == ["A", "B"]
    assert "historique antérieur" in view["limits"]


@pytest.mark.parametrize("actor", ["client", "expediteur", "chauffeur", "support"])
def test_operational_role_is_required_even_with_a_warehouse_grant(receipts, actor):
    with sessions_for(receipts.engine)() as session:
        subject = {"client": "demo-client", "expediteur": "demo-sender",
                   "chauffeur": "demo-driver", "support": "demo-support"}[actor]
        session.add(Access(subject=subject, kind="warehouse", resource="DEPOT-A"))
        session.commit()
    path = create(receipts)
    assert receipts.get(ROOT, actor).status_code == 403
    assert receipts.get(path, actor).status_code == 403
    assert receipts.post(ROOT, manifest_body(), actor).status_code == 403
    assert receipts.post(path + "/close", {
        "event_id": str(uuid.uuid4()), "expected_version": 1,
    }, actor).status_code == 403


@pytest.mark.parametrize("actor,subject", [("atelier", "demo-workshop"), ("superviseur", "demo-tour")])
def test_zero_grants_never_exposes_manifests_even_for_tour(receipts, actor, subject):
    path = create(receipts)
    with sessions_for(receipts.engine)() as session:
        session.delete(session.get(Access, (subject, "warehouse", "DEPOT-A")))
        session.commit()
    assert receipts.get(ROOT, actor).json()["items"] == []
    assert receipts.get(path, actor).status_code == 404
    assert receipts.post(ROOT, manifest_body(), actor).status_code == 404
    assert receipts.post(path + "/close", {
        "event_id": str(uuid.uuid4()), "expected_version": 1,
    }, actor).status_code == 404


def test_depot_and_all_parcel_grants_are_rechecked_without_partial_leak(receipts):
    path = create(receipts)
    with sessions_for(receipts.engine)() as session:
        session.get(Parcel, "B").warehouse = "DEPOT-B"
        session.add(Access(subject="demo-workshop", kind="parcel", resource="B"))
        session.commit()
    assert receipts.get(path).status_code == 200
    assert receipts.get(ROOT, "superviseur").json()["items"] == []
    assert receipts.get(path, "superviseur").status_code == 404
    assert receipts.post(path + "/close", {
        "event_id": str(uuid.uuid4()), "expected_version": 1,
    }, "superviseur").status_code == 404
    # A parcel grant cannot turn a foreign depot into an authorized manifest target.
    assert receipts.post(ROOT, manifest_body(expected=["B"])).status_code == 422
    assert receipts.post(ROOT, manifest_body(warehouse="DEPOT-B", expected=["B"])).status_code == 404


def test_new_hidden_unexpected_receipt_denies_detail_and_close_without_disclosing_id(receipts):
    path = create(receipts)
    with sessions_for(receipts.engine)() as session:
        session.add(ParcelEvent(
            id="hidden-receipt", parcel_id="D", action="receive", actor="synthetic",
            occurred_at=now() - timedelta(minutes=2), data={"_receipt_warehouse": "DEPOT-A"},
        ))
        session.commit()
    response = receipts.get(path)
    assert response.status_code == 404 and "hidden-receipt" not in response.text
    assert close(receipts, path).status_code == 404


def test_reconciliation_and_conform_inspection_never_lift_a_constraint(receipts):
    path = create(receipts)
    assert receive(receipts, "A")[0].status_code == 200
    with sessions_for(receipts.engine)() as session:
        session.add(Constraint(id="recall", parcel_id="A", reason="Rappel", source="Synthétique"))
        session.commit()
    for action in ["inspect", "release"]:
        with sessions_for(receipts.engine)() as session:
            version = session.get(Parcel, "A").version
        response = receipts.post("/operations/parcels/A/commands", {
            "event_id": str(uuid.uuid4()), "expected_version": version, "action": action,
            "occurred_at": datetime.now(UTC).isoformat(), "destination": "DEPOT-A",
        })
        assert response.status_code == (200 if action == "inspect" else 409)
    assert close(receipts, path).status_code == 200
    with sessions_for(receipts.engine)() as session:
        assert session.get(Constraint, ("recall", "A")).active is True


@pytest.mark.parametrize("overrides", [
    {"expected": ["A", "A"]}, {"expected": ["not-a-known-parcel"]},
    {"expected": [" D "]}, {"expected": []}, {"expected": ["A"] * 201},
    {"window_start": "2026-12-01T10:00:00"},
    {"window_end": "2026-11-01T10:00:00Z"},
    {"window_start": "2026-01-01T10:00:00Z"},
    {"expected_version": 1}, {"quarantine": True},
])
def test_invalid_or_unknown_input_has_explicit_errors_and_no_partial_write(receipts, overrides):
    response = receipts.post(ROOT, manifest_body(**overrides))
    assert response.status_code in {404, 422}
    with sessions_for(receipts.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ReceiptManifest)) == 0
        assert session.scalar(select(func.count()).select_from(ReceiptManifestCommand)) == 0


def test_future_window_cannot_be_closed_and_query_bounds_are_enforced(receipts):
    path = create(receipts, window_end=(datetime.now(UTC) + timedelta(hours=1)).isoformat())
    assert close(receipts, path).status_code == 409
    assert close(receipts, path, expected_version=9).status_code == 409
    for query in ["limit=101", "limit=0", "offset=-1", "offset=10001"]:
        assert receipts.get(ROOT + "?" + query).status_code == 422


def test_receipt_window_is_bounded_but_closed_history_remains_readable(receipts):
    path = create(receipts)
    assert close(receipts, path).status_code == 200
    with sessions_for(receipts.engine)() as session:
        session.add_all([
            ParcelEvent(
                id=f"synthetic-receipt-{index:04}", parcel_id="A", action="receive",
                actor="synthetic", occurred_at=now() - timedelta(minutes=2),
                data={"_receipt_warehouse": "DEPOT-A"},
            ) for index in range(501)
        ])
        session.commit()
    view = receipts.get(path)
    assert view.status_code == 200 and view.json()["stale"]
    assert view.json()["reconciliation"]["expected_absent"] == ["A", "B"]
    open_path = create(receipts)
    assert receipts.get(open_path).status_code == 409
    assert close(receipts, open_path).status_code == 409


def test_manifest_list_pagination_is_stable_and_empty_page_stays_explicit(receipts):
    paths = [create(receipts, expected=["A"]) for _ in range(3)]
    first = receipts.get(ROOT + "?limit=2&offset=0")
    assert first.headers["cache-control"] == "no-store"
    first = first.json()
    second = receipts.get(ROOT + f"?limit=2&offset={first['next_offset']}").json()
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    ids = {item["id"] for page in [first, second] for item in page["items"]}
    assert ids == {path.rsplit("/", 1)[-1] for path in paths}
    assert receipts.get(ROOT + "?limit=2&offset=4").json()["items"] == []


def test_targeted_schema_preparation_creates_no_authentication_or_custody_tables():
    from sqlalchemy import create_engine, inspect

    engine = create_engine("sqlite:///:memory:")
    try:
        prepare_receipt_schema(engine)
        prepare_receipt_schema(engine)
        assert set(inspect(engine).get_table_names()) == {
            "r4t_receipt_manifest", "r4t_receipt_command",
        }
    finally:
        engine.dispose()


def test_concurrent_close_has_one_durable_winner(receipts):
    path = create(receipts)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: close(receipts, path), range(2)))
    assert sorted(response.status_code for response in responses) == [200, 409]
    with sessions_for(receipts.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ReceiptManifestCommand)) == 2
        assert session.scalar(select(ReceiptManifest.version)) == 2


def test_missing_audit_persistence_rolls_back_creation(receipts, monkeypatch):
    from sqlalchemy.orm import Session

    original = Session.commit

    def fail_command_commit(session):
        if any(isinstance(item, ReceiptManifestCommand) for item in session.new):
            raise OperationalError("synthetic", {}, Exception("unavailable"))
        return original(session)

    monkeypatch.setattr(Session, "commit", fail_command_commit)
    assert receipts.post(ROOT, manifest_body()).status_code == 503
    with sessions_for(receipts.engine)() as session:
        assert session.scalar(select(func.count()).select_from(ReceiptManifest)) == 0


def test_minimal_sql_permissions_readiness_and_sql_server_json_contract(receipts):
    engine = MagicMock()
    engine.dialect.name = "mssql"
    connection = engine.begin.return_value.__enter__.return_value
    connection.scalar.return_value = None
    grant_sql_permissions(engine, {
        name: str(uuid.uuid4()) for name in
        ["operations", "mobility", "tracking", "collector", "simulator"]
    })
    statements = [str(call.args[0]) for call in connection.execute.call_args_list]
    receipt_grants = [s for s in statements if "r4t_receipt_" in s]
    assert len(receipt_grants) == 2
    assert all("TO [r4t-operations]" in s and "DELETE" not in s for s in receipt_grants)
    assert any("SELECT, INSERT, UPDATE" in s and "r4t_receipt_manifest" in s for s in receipt_grants)
    assert any("SELECT, INSERT ON" in s and "r4t_receipt_command" in s for s in receipt_grants)
    sql = str(receipt_query(SimpleNamespace(
        warehouse="DEPOT-A", window_start=now(), window_end=now(),
    )).compile(dialect=mssql.dialect()))
    assert "JSON_VALUE" in sql and "r4t_event.action" in sql
    with receipts.engine.begin() as connection:
        Base.metadata.tables["r4t_receipt_command"].drop(connection)
    for component in ["tracking", "mobility", "identity"]:
        with TestClient(create_app(component, receipts.settings, receipts.engine)) as client:
            assert client.get("/readyz").status_code == 200
    assert receipts.get("/readyz").status_code == 503
