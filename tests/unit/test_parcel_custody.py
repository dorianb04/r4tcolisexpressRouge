"""Custody-gap alerts in the control tower through GET /tracking/network (FR-004, extension)."""

import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select

from operations.main import build_app as operations_app
from parcel_core.auth import demo_token
from parcel_core.database import Parcel, ParcelEvent, Route, engine_for, now, sessions_for
from parcel_core.manage import migrate, seed
from parcel_core.settings import Settings
from tracking.main import build_app as tracking_app

buffer = io.BytesIO()
Image.new("RGB", (2, 2), "white").save(buffer, format="PNG")
PHOTO = buffer.getvalue()


class Tower:
    def __init__(self, client, settings, engine):
        self.client, self.settings = client, settings
        self.sessions = sessions_for(engine)

    def headers(self, actor):
        return {"Authorization": f"Bearer {demo_token(self.settings, actor)}"}

    def get(self, path, actor="superviseur"):
        return self.client.get(path, headers=self.headers(actor))

    def command(self, parcel, action, actor="atelier", ago=timedelta(0), **fields):
        version = self.get(f"/tracking/parcels/{parcel}").json()["version"]
        body = {
            "event_id": str(uuid.uuid4()), "expected_version": version, "action": action,
            "occurred_at": (datetime.now(UTC) - ago).isoformat(), **fields,
        }
        response = self.client.post(f"/operations/parcels/{parcel}/commands", json=body,
                                    headers=self.headers(actor))
        assert response.status_code == 200, response.text

    def proof(self, parcel, purpose):
        response = self.client.post(
            f"/operations/parcels/{parcel}/proofs?purpose={purpose}",
            files={"file": ("preuve.png", PHOTO, "image/png")}, headers=self.headers("chauffeur"),
        )
        assert response.status_code == 200, response.text
        return response.json()["id"]

    def prepare(self, parcel, ago=timedelta(0)):
        self.command(parcel, "receive", ago=ago)
        self.command(parcel, "inspect", ago=ago)

    def release(self, parcel, ago=timedelta(0)):
        self.command(parcel, "release", destination="DEMO-T12", tour="DEMO-TOUR", ago=ago)

    def load(self, parcel):
        self.command(parcel, "load", "chauffeur", truck="DEMO-T12", tour="DEMO-TOUR")

    def custody(self, actor="superviseur"):
        response = self.get("/tracking/network", actor)
        assert response.status_code == 200, response.text
        return response.json()["alerts"]["custody"]

    def flagged(self):
        return {alert["parcel_id"]: alert for alert in self.custody()["parcels"]}


@pytest.fixture
def tower(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///:memory:", proof_directory=str(tmp_path),
    )
    engine = engine_for(settings)
    migrate(engine)
    seed(engine, settings)
    app = operations_app(settings, engine)
    app.router.routes.extend(
        r for r in tracking_app(settings, engine).router.routes if r.path.startswith("/tracking/")
    )
    with TestClient(app) as client:
        yield Tower(client, settings, engine)
    engine.dispose()


def test_tower_sees_an_unconfirmed_handover_until_the_truck_confirms_it(tower):
    """FR-004 (extension) : une remise ouverte depuis plus de 4 h apparaît dans la tour."""
    tower.prepare("DEMO-001", ago=timedelta(hours=6))
    tower.release("DEMO-001", ago=timedelta(hours=5))
    alert = tower.flagged()["DEMO-001"]
    assert (alert["pattern"], alert["severity"], alert["severity_label"]) == (
        "handover_unconfirmed", "high", "élevée",
    )
    assert (alert["sender"], alert["destination"], alert["tour"]) == (
        "DEMO-TOURS", "DEMO-T12", "DEMO-TOUR",
    )
    expected = "Remise non confirmée : DEMO-TOURS l'a cédé à DEMO-T12 il y a 5 h"
    assert expected in alert["explanation"]
    assert alert["last_event"] == "Sortie validée" and alert["age_hours"] >= 5
    assert tower.custody()["thresholds"]["handover_ack_hours"] == 4
    tower.load("DEMO-001")
    assert "DEMO-001" not in tower.flagged()


def test_parcel_left_on_the_truck_after_its_tour_until_an_attempt_is_recorded(tower):
    """FR-004 (extension) : colis resté dans le camion après la fin de sa tournée."""
    tower.prepare("DEMO-001")
    tower.release("DEMO-001")
    tower.load("DEMO-001")
    assert "DEMO-001" not in tower.flagged()
    with tower.sessions() as session:
        session.get(Route, "DEMO-TOUR").completed_at = now() - timedelta(minutes=31)
        session.commit()
    alert = tower.flagged()["DEMO-001"]
    assert (alert["pattern"], alert["truck"], alert["holder"]) == (
        "left_on_truck", "DEMO-T12", "DEMO-T12",
    )
    assert "la tournée DEMO-TOUR du camion DEMO-T12 est terminée" in alert["explanation"]
    tower.command("DEMO-001", "fail", "chauffeur", note="Absent",
                  proof_id=tower.proof("DEMO-001", "fail"))
    assert "DEMO-001" not in tower.flagged()


def test_silent_parcel_at_the_depot_is_flagged_and_its_next_event_clears_it(tower):
    """FR-004 (extension) : transit muet au-delà de 6 h sans événement de garde."""
    tower.command("DEMO-002", "receive", ago=timedelta(hours=7))
    tower.command("DEMO-003", "receive", ago=timedelta(hours=5))
    with tower.sessions() as session:
        session.add(Parcel(id="NO-EVENT", warehouse="DEMO-TOURS", stage="Préparation",
                           holder="DEMO-TOURS"))
        session.commit()
    custody = tower.custody()
    assert [alert["parcel_id"] for alert in custody["parcels"]] == ["DEMO-002"]
    alert = custody["parcels"][0]
    assert (alert["pattern"], alert["severity"], alert["holder"], alert["place"]) == (
        "silent_transit", "medium", "DEMO-TOURS", "DEMO-TOURS",
    )
    assert alert["last_event"] == "Réception confirmée"
    assert custody["not_evaluated"] == 1
    tower.command("DEMO-002", "inspect")
    assert tower.custody()["parcels"] == []


def test_reading_custody_alerts_never_declares_a_loss_and_stays_with_tower_roles(tower):
    """FR-004 (extension) : la lecture ne modifie rien et la décision reste humaine."""
    tower.command("DEMO-002", "receive", ago=timedelta(hours=30))
    with tower.sessions() as session:
        before = session.get(Parcel, "DEMO-002")
        state = (before.stage, before.holder, before.version)
        events = session.scalar(select(func.count()).select_from(ParcelEvent))
    for actor in ("superviseur", "support"):
        [alert] = tower.custody(actor)["parcels"]
        assert alert["proposed_decision"] == "contact_last_holder" and alert["requires_human"]
        assert "la règle ne déclare jamais un colis perdu" in alert["actions"][-1]
    with tower.sessions() as session:
        after = session.get(Parcel, "DEMO-002")
        assert (after.stage, after.holder, after.version) == state
        assert session.scalar(select(func.count()).select_from(ParcelEvent)) == events
    assert tower.get("/tracking/network", "chauffeur").status_code == 403
