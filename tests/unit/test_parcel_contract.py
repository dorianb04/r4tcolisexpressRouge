"""DEC-001 at pickup and contractual tower alerts wired into the parcel demonstrator."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from mobility.maps import parse_distance_km, route_distance_km
from operations.main import build_app as operations_app
from parcel_core.auth import demo_token
from parcel_core.contract import apply_at_pickup, country_code
from parcel_core.database import Parcel, ParcelEvent, engine_for, now, sessions_for
from parcel_core.journey import delay_basis
from parcel_core.manage import migrate, seed
from parcel_core.settings import Settings
from r4t_rules import default_policy
from r4t_rules.calendar import local_day
from tracking.main import build_app as tracking_app

FRANCE = {"pickup_country": "France", "delivery_country": "France"}


def utc(*parts):
    return datetime(*parts, tzinfo=UTC)


def pickup(pickup_at, **facts):
    parcel = SimpleNamespace(id="COLIS-TEST", contract_due=None)
    return parcel, apply_at_pickup(parcel, pickup_at, **facts)


@pytest.fixture
def tower(tmp_path):
    settings = Settings(
        auth_mode="demo", demo_secret="s" * 48, maps_mode="fixture",
        database_url="sqlite:///:memory:", proof_directory=str(tmp_path),
    )
    engine = engine_for(settings)
    migrate(engine)
    decisions = seed(engine, settings)
    app = operations_app(settings, engine)
    app.router.routes.extend(
        r for r in tracking_app(settings, engine).router.routes if r.path.startswith("/tracking/")
    )
    with TestClient(app) as client:
        def get(path, actor="superviseur"):
            token = demo_token(settings, actor)
            return client.get(path, headers={"Authorization": f"Bearer {token}"})

        def post(parcel_id, body, actor="atelier"):
            token = demo_token(settings, actor)
            return client.post(f"/operations/parcels/{parcel_id}/commands", json=body,
                               headers={"Authorization": f"Bearer {token}"})

        def receive(parcel_id, actor="atelier"):
            version = get(f"/tracking/parcels/{parcel_id}").json()["version"]
            body = {
                "event_id": str(uuid.uuid4()), "expected_version": version,
                "action": "receive", "occurred_at": datetime.now(UTC).isoformat(),
            }
            return post(parcel_id, body, actor), body

        yield SimpleNamespace(engine=engine, decisions=decisions, get=get, post=post,
                              receive=receive, sessions=sessions_for(engine))
    engine.dispose()


def test_ac001_deadline_is_computed_at_pickup_and_stored_end_of_paris_day_in_utc():
    parcel, record = pickup(utc(2026, 12, 14, 9), measured=(30, 20, 10), distance_km=150,
                            **FRANCE)
    assert record["decision_id"] == "DEC-001" and record["outcome"]["deadline"] == "2026-12-16"
    assert record["inputs"]["pickup_country"] == "FR"
    assert parcel.contract_due == datetime(2026, 12, 16, 22, 59, 59)
    tz = default_policy().calendar.tz
    assert local_day(parcel.contract_due.replace(tzinfo=UTC), tz)[0].isoformat() == "2026-12-16"


def test_ac005_big_parcel_from_tours_to_lyon_gets_15_working_days():
    parcel, record = pickup(utc(2026, 12, 14, 9), measured=(50, 40, 30), **FRANCE)
    assert record["outcome"]["category"] == "big" and record["thresholds"]["working_days"] == 15
    assert parcel.contract_due == datetime(2027, 1, 6, 22, 59, 59)


def test_ac002_pickup_after_1700_is_deemed_next_working_day_through_the_wiring():
    parcel, record = pickup(utc(2026, 12, 18, 16, 30), measured=(30, 20, 10), distance_km=450,
                            **FRANCE)
    assert record["outcome"]["after_cutoff"] is True
    assert record["outcome"]["deemed_pickup_date"] == "2026-12-21"
    assert parcel.contract_due == datetime(2026, 12, 24, 22, 59, 59)


def test_ac004_pickup_at_exactly_1700_stays_on_the_same_day():
    _, record = pickup(utc(2026, 12, 14, 16), measured=(30, 20, 10), distance_km=150, **FRANCE)
    assert record["outcome"]["deemed_pickup_date"] == "2026-12-14"
    assert "HYP-007" in record["hypotheses"]


def test_summer_deadline_uses_paris_summer_offset():
    parcel, _ = pickup(utc(2027, 6, 28, 8), measured=(30, 20, 10), distance_km=150, **FRANCE)
    assert parcel.contract_due == datetime(2027, 6, 30, 21, 59, 59)


def test_pickup_is_idempotent_and_only_the_first_pickup_counts():
    parcel, _ = pickup(utc(2026, 12, 14, 9), measured=(30, 20, 10), distance_km=150, **FRANCE)
    stored = parcel.contract_due
    assert apply_at_pickup(parcel, utc(2026, 12, 21, 9), measured=(60, 40, 20)) is None
    assert parcel.contract_due == stored
    later = SimpleNamespace(id="COLIS-TRANSFERT", contract_due=None)
    assert apply_at_pickup(later, utc(2026, 12, 14, 9), first_pickup=False) is None
    assert later.contract_due is None


@pytest.mark.parametrize("facts,missing", [
    ({"measured": (30, 20, 10), **FRANCE}, ["distance_km"]),
    ({"measured": (30, 20, 10), "distance_km": 150, "pickup_country": "France",
      "delivery_country": "Atlantide"}, ["delivery_country"]),
    ({}, ["dimensions", "pickup_country", "delivery_country", "distance_km"]),
])
def test_unknown_fact_leaves_contract_due_empty_and_journals_non_calculable(facts, missing):
    parcel, record = pickup(utc(2026, 12, 14, 9), **facts)
    assert parcel.contract_due is None
    assert record["outcome"]["status"] == "not_computable" and record["requires_human"]
    assert record["outcome"]["missing"] == missing


def test_legacy_french_country_names_map_to_iso_codes_without_guessing():
    assert [country_code(name) for name in ["France", "Allemagne", " pays bas ", "Suède", "be"]] \
        == ["FR", "DE", "NL", "SE", "BE"]
    assert country_code("Atlantide") is None and country_code("") is None


def test_end_of_day_convention_keeps_a_last_day_presentation_on_time():
    parcel, _ = pickup(utc(2026, 12, 14, 9), measured=(30, 20, 10), distance_km=150, **FRANCE)
    delivered = SimpleNamespace(action="deliver", occurred_at=datetime(2026, 12, 16, 21, 30))
    assert delay_basis(parcel, None, [delivered]) is None
    late = SimpleNamespace(action="deliver", occurred_at=datetime(2026, 12, 16, 23, 0))
    assert delay_basis(parcel, None, [late]) == "Livraison après l'échéance contractuelle"


def test_road_distance_comes_from_azure_maps_and_is_never_invented(monkeypatch):
    body = {"features": [{"properties": {"type": "RoutePath", "distanceInMeters": 452_300}}]}
    assert parse_distance_km(body) == 452.3
    with pytest.raises(ValueError, match="distance"):
        parse_distance_km({"features": [{"properties": {"type": "RoutePath",
                                                        "distanceInMeters": 0}}]})
    waypoints = [(0.68, 47.39), (4.83, 45.76)]
    assert route_distance_km(Settings(maps_mode="fixture"), waypoints) is None
    assert route_distance_km(Settings(maps_mode="azure"), waypoints) is None
    azure = Settings(maps_mode="azure", maps_client_id="maps-client")
    monkeypatch.setattr("mobility.maps.directions", lambda *_: body)
    assert route_distance_km(azure, waypoints) == 452.3

    def unavailable(*_):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("mobility.maps.directions", unavailable)
    assert route_distance_km(azure, waypoints) is None


def test_seed_computes_demo_deadlines_from_realistic_facts(tower, monkeypatch):
    lea = tower.decisions["DEMO-001"]
    assert lea["outcome"]["category"] == "big" and lea["thresholds"]["working_days"] == 15
    assert lea["inputs"]["distance_km"] == 450 and lea["inputs"]["delivery_country"] == "FR"
    assert tower.decisions["DEMO-002"]["outcome"]["service_code"] == "small_national_lt_200km"
    assert tower.decisions["DEMO-003"]["outcome"]["route"] == "international"
    tz = default_policy().calendar.tz
    with tower.sessions() as session:
        for key, record in tower.decisions.items():
            stored = session.get(Parcel, key).contract_due
            assert local_day(stored.replace(tzinfo=UTC), tz)[0].isoformat() == (
                record["outcome"]["deadline"]
            )
            assert stored > now() + timedelta(days=1)
    monkeypatch.setattr("mobility.maps.route_distance_km", lambda *_: 452.3)
    with tower.sessions() as session:
        session.delete(session.get(Parcel, "DEMO-002"))
        session.commit()
    again = seed(tower.engine, Settings(maps_mode="fixture"))
    assert list(again) == ["DEMO-002"] and again["DEMO-002"]["inputs"]["distance_km"] == 452.3
    assert again["DEMO-002"]["outcome"]["service_code"] == "small_national_ge_200km"


def test_first_receipt_journals_dec001_without_inventing_a_deadline(tower):
    with tower.sessions() as session:
        session.add(Parcel(id="NEW-001", warehouse="DEMO-TOURS"))
        session.commit()
    response, body = tower.receive("NEW-001")
    assert response.status_code == 200, response.text
    with tower.sessions() as session:
        assert session.get(Parcel, "NEW-001").contract_due is None
        decision = session.get(ParcelEvent, body["event_id"]).data["_contract"]
    assert decision["decision_id"] == "DEC-001" and decision["outcome"]["status"] == (
        "not_computable"
    )
    assert decision["inputs"]["pickup_at_utc"] == datetime.fromisoformat(
        body["occurred_at"]).isoformat()
    assert "dimensions" in decision["outcome"]["missing"]
    replay = tower.post("NEW-001", body)
    assert replay.status_code == 200 and replay.json()["duplicate"] is True
    risks = tower.get("/tracking/network").json()["alerts"]["deadline_risks"]
    flagged = next(risk for risk in risks if risk["parcel_id"] == "NEW-001")
    assert flagged["status"] == "unknown" and flagged["proposed_decision"] == "complete_data"


def test_receipt_keeps_the_deadline_already_recorded(tower):
    with tower.sessions() as session:
        before = session.get(Parcel, "DEMO-001").contract_due
    response, body = tower.receive("DEMO-001")
    assert response.status_code == 200, response.text
    with tower.sessions() as session:
        assert session.get(Parcel, "DEMO-001").contract_due == before
        assert "_contract" not in session.get(ParcelEvent, body["event_id"]).data


def test_ac006_tower_sees_parcel_registered_over_24h_without_pickup(tower):
    with tower.sessions() as session:
        for key, hours in [("WAIT-025", 25), ("WAIT-023", 23)]:
            session.add(Parcel(id=key, warehouse="DEMO-TOURS"))
            session.flush()
            session.add(ParcelEvent(
                id=f"registered-{key}", parcel_id=key, action="demo-created",
                actor="maintenance-demo", occurred_at=now() - timedelta(hours=hours), data={},
            ))
        session.commit()
    unpicked = tower.get("/tracking/network").json()["alerts"]["unpicked"]
    assert [alert["parcel_id"] for alert in unpicked["parcels"]] == ["WAIT-025"]
    alert = unpicked["parcels"][0]
    assert alert["warehouse"] == "DEMO-TOURS" and alert["age_hours"] >= 25
    assert "24 heures" in alert["explanation"] and unpicked["threshold_hours"] == 24
    assert unpicked["not_evaluated"] == 3
    assert tower.receive("WAIT-025")[0].status_code == 200
    unpicked = tower.get("/tracking/network").json()["alerts"]["unpicked"]
    assert unpicked["parcels"] == []


def test_ac024_tower_sees_parcel_whose_forecast_exceeds_its_deadline(tower):
    with tower.sessions() as session:
        parcel = session.get(Parcel, "DEMO-002")
        parcel.contract_due = datetime(2026, 12, 16, 22, 59, 59)
        parcel.reference_eta = datetime(2026, 12, 18, 9)
        session.commit()
    risks = tower.get("/tracking/network").json()["alerts"]["deadline_risks"]
    assert [risk["parcel_id"] for risk in risks] == ["DEMO-002"]
    risk = risks[0]
    assert risk["status"] == "at_risk" and risk["status_label"] == "à risque de dépassement"
    assert risk["gap_working_days"] == 2 and risk["deadline"] == "2026-12-16"
    assert risk["proposed_decision"] == "replan_priority_and_notify" and risk["requires_human"]
    assert "après la date limite contractuelle" in risk["explanation"]


@pytest.mark.parametrize("actor", ["client", "expediteur", "atelier", "chauffeur"])
def test_contract_alerts_are_reserved_to_the_tower_roles(tower, actor):
    assert tower.get("/tracking/network", actor).status_code == 403
    assert "alerts" in tower.get("/tracking/network", "support").json()
