import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select

from operations.main import build_app
from parcel_core.auth import demo_token
from parcel_core.database import (
    Constraint,
    Parcel,
    ParcelEvent,
    Proof,
    QualityCase,
    ReceiptManifest,
    Transfer,
    engine_for,
    sessions_for,
)
from parcel_core.demo_data import PARCELS, check_consistency, key, seed_global
from parcel_core.manage import migrate
from parcel_core.settings import Settings
from tracking.main import build_app as tracking_app


@pytest.fixture
def dataset(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///:memory:", proof_directory=str(tmp_path),
    )
    engine = engine_for(settings)
    migrate(engine)
    with sessions_for(engine)() as session:
        session.add(Parcel(id="EXISTING", warehouse="OTHER", stage="À réconcilier"))
        session.commit()
    yield engine, settings
    engine.dispose()


def test_global_seed_covers_valid_journeys_and_never_resets_existing_data(dataset):
    engine, settings = dataset
    assert seed_global(engine, settings)["created"]
    with sessions_for(engine)() as session:
        assert session.get(Parcel, "EXISTING").stage == "À réconcilier"
        assert session.get(Parcel, "GLOBAL-001").stage == "Acheminement"
        assert session.get(Parcel, "GLOBAL-003").stage == "Prise en charge"
        assert session.get(Parcel, "GLOBAL-012").stage == "Expédition"
        assert session.get(Parcel, "GLOBAL-007").stage == "Livré"
        assert session.get(Parcel, "GLOBAL-009").stage == "Retourné"
        claim_event = session.get(ParcelEvent, "claim-delay-GLOBAL-011")
        assert claim_event.data["basis"] and claim_event.data["advisory_only"]
        assert session.scalar(select(func.count()).select_from(QualityCase)) == 1
        assert session.scalar(select(func.count()).select_from(ReceiptManifest)) == 1
        assert session.scalar(select(func.count()).select_from(Constraint)) == 3
        assert len(session.scalars(select(Transfer).where(
            Transfer.received_at.is_(None),
        )).all()) == 2
        before = {p.id: p.version for p in session.scalars(select(Parcel))}
        event_count = session.scalar(select(func.count()).select_from(ParcelEvent))
        for proof in session.scalars(select(Proof)):
            from pathlib import Path

            data = (Path(settings.proof_directory) / proof.id).read_bytes()
            assert hashlib.sha256(data).hexdigest() == proof.digest
    assert not seed_global(engine, settings)["created"]
    with sessions_for(engine)() as session:
        assert before == {p.id: p.version for p in session.scalars(select(Parcel))}
        assert event_count == session.scalar(select(func.count()).select_from(ParcelEvent))
    assert check_consistency(engine)["foreign_key_or_custody_errors"] == {}
    assert not any(name.startswith("r4t_login_") for name in inspect(engine).get_table_names())


def test_global_seed_receipt_permissions_and_client_projection(dataset):
    engine, settings = dataset
    seed_global(engine, settings)
    app = build_app(settings, engine)
    app.router.routes.extend(tracking_app(settings, engine).router.routes)
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer " + demo_token(settings, "atelier")}
        for parcel_id in PARCELS:
            response = client.get("/tracking/parcels/" + parcel_id, headers=headers)
            assert response.status_code == 200
            assert response.json()["can_receive"] == (parcel_id in {"GLOBAL-003", "GLOBAL-005"})
        client_headers = {"Authorization": "Bearer " + demo_token(settings, "client")}
        detail = client.get("/tracking/parcels/GLOBAL-001", headers=client_headers).json()
        assert detail["transport"]["fresh"] and len(detail["transport"]["trace"]) == 3
        assert "can_receive" not in detail
        assert detail["delay_claim"]["available"]


def test_customer_recall_keeps_reminder_without_internal_constraint_notes(dataset):
    engine, settings = dataset
    seed_global(engine, settings)
    with TestClient(tracking_app(settings, engine)) as client:
        for actor in ("client", "expediteur"):
            headers = {"Authorization": "Bearer " + demo_token(settings, actor)}
            detail = client.get("/tracking/parcels/GLOBAL-010", headers=headers).json()
            assert detail["blocked"] and detail["constraints"] == []
            assert any(case["kind"] == "Rappel" for case in detail["exceptions"])
            assert all(
                parcel["constraints"] == []
                for parcel in client.get("/tracking/parcels", headers=headers).json()
            )
        headers = {"Authorization": "Bearer " + demo_token(settings, "support")}
        internal = client.get("/tracking/parcels/GLOBAL-010", headers=headers).json()
        assert "SYNTHETIQUE" in internal["constraints"][0]["reason"]


def test_global_seed_refuses_reserved_references_without_ownership(dataset):
    engine, settings = dataset
    with sessions_for(engine)() as session:
        session.add(Parcel(id="GLOBAL-001", warehouse="OTHER"))
        session.commit()
    with pytest.raises(ValueError, match="already exist"):
        seed_global(engine, settings)


def test_global_seed_resumes_after_proof_storage_failure_without_replaying_movements(
    dataset, monkeypatch,
):
    engine, settings = dataset

    def unavailable(case):
        raise OSError("Proof storage unavailable")

    with monkeypatch.context() as patch:
        patch.setattr("parcel_core.demo_data.fixture_image", unavailable)
        with pytest.raises(OSError, match="Proof storage unavailable"):
            seed_global(engine, settings)
    with sessions_for(engine)() as session:
        movement = session.get(ParcelEvent, key("GLOBAL-001:load"))
        version = session.get(Parcel, "GLOBAL-001").version
        occurred_at = movement.occurred_at
        assert not session.get(ParcelEvent, key("ready"))
    assert seed_global(engine, settings)["created"]
    with sessions_for(engine)() as session:
        assert session.get(Parcel, "GLOBAL-001").version == version
        assert session.get(ParcelEvent, key("GLOBAL-001:load")).occurred_at == occurred_at
        assert session.get(Parcel, "GLOBAL-007").stage == "Livré"
    assert check_consistency(engine)["foreign_key_or_custody_errors"] == {}


def test_consistency_reports_transport_and_consumed_proof_mismatches(dataset):
    engine, settings = dataset
    seed_global(engine, settings)
    with sessions_for(engine)() as session:
        session.get(Parcel, "GLOBAL-007").truck = "UNEXPECTED"
        session.get(Proof, key("GLOBAL-007:proof:deliver")).used_by = key("GLOBAL-001:load")
        session.commit()
    errors = check_consistency(engine)["foreign_key_or_custody_errors"]
    assert errors["stage_transport_mismatch"] == 1
    assert errors["consumed_proof_event_mismatch"] == 1
