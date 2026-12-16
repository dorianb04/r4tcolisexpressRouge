"""Custody-gap alerts « où est le colis ? » (r4t_rules.custody)."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from r4t_rules import (
    CustodyParcel,
    Handover,
    PolicyError,
    custody_gaps,
    default_policy,
    parse_policy,
)

NOW = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)


def at_depot(parcel_id="C-1", hours=1, **facts):
    return CustodyParcel(
        parcel_id=parcel_id, last_event_at=NOW - timedelta(hours=hours), holder="DEPOT-TOURS",
        place="DEPOT-TOURS", last_event="Réception confirmée", **facts,
    )


def released(parcel_id="C-1", age=timedelta(hours=1), **facts):
    return CustodyParcel(
        parcel_id=parcel_id, last_event_at=NOW - age, holder="DEPOT-TOURS",
        place="DEPOT-TOURS", last_event="Sortie validée",
        handover=Handover("DEPOT-TOURS", "T12", NOW - age, "TOUR-1"), **facts,
    )


def on_truck(parcel_id="C-1", ended=timedelta(minutes=10), loaded_hours=2, **facts):
    return CustodyParcel(
        parcel_id=parcel_id, last_event_at=NOW - timedelta(hours=loaded_hours), holder="T12",
        place="T12", last_event="Chargement confirmé", truck="T12", tour="TOUR-1",
        tour_ended_at=NOW - ended, **facts,
    )


def patterns(*parcels, as_of=NOW, policy=None):
    report = custody_gaps(parcels, as_of, policy)
    return [(alert.parcel_id, alert.pattern) for alert in report.alerts]


def with_custody(**values):
    document = default_policy().document()
    document["alerts"]["custody"].update(values)
    return parse_policy(document)


def test_open_handover_alerts_strictly_after_the_acknowledgement_window():
    """FR-004 (extension) : remise non confirmée strictement au-delà de 4 h."""
    assert patterns(released(age=timedelta(hours=4))) == []
    report = custody_gaps([released(age=timedelta(hours=4) + SECOND)], NOW)
    [alert] = report.alerts
    assert (alert.pattern, alert.severity, alert.holder) == (
        "handover_unconfirmed", "high", "DEPOT-TOURS",
    )
    data = alert.to_dict()
    assert (data["sender"], data["destination"], data["tour"]) == ("DEPOT-TOURS", "T12", "TOUR-1")
    assert data["threshold_seconds"] == 4 * 3600 and data["age_seconds"] == 4 * 3600 + 1
    assert alert.explanation.startswith(
        "Remise non confirmée : DEPOT-TOURS l'a cédé à T12 il y a 4 h 00 min"
    )


def test_an_open_handover_is_judged_on_its_own_window_not_on_silence():
    old_receipt = CustodyParcel(
        parcel_id="C-1", last_event_at=NOW - timedelta(hours=9), holder="DEPOT-TOURS",
        handover=Handover("DEPOT-TOURS", "T12", NOW - timedelta(hours=3)),
    )
    assert patterns(old_receipt) == []
    assert patterns(released(age=timedelta(hours=7))) == [("C-1", "handover_unconfirmed")]


def test_parcel_left_on_a_truck_after_the_grace_period_of_its_finished_tour():
    """FR-004 (extension) : colis resté dans le camion au-delà de 30 min après la tournée."""
    assert patterns(on_truck(ended=timedelta(minutes=30))) == []
    [alert] = custody_gaps([on_truck(ended=timedelta(minutes=30) + SECOND)], NOW).alerts
    assert (alert.pattern, alert.severity) == ("left_on_truck", "high")
    ended = NOW - timedelta(minutes=30, seconds=1)
    assert alert.to_dict()["tour_ended_at_utc"] == ended.isoformat()
    assert "Colis resté dans le camion : la tournée TOUR-1 du camion T12" in alert.explanation
    assert any("camion T12" in action for action in alert.actions)


def test_recorded_attempt_or_unfinished_tour_is_not_left_on_truck():
    attempted = on_truck(ended=timedelta(hours=2), loaded_hours=3, outcome_recorded=True)
    assert patterns(attempted) == []
    silent = on_truck(ended=timedelta(hours=2), loaded_hours=7, outcome_recorded=True)
    assert patterns(silent) == [("C-1", "silent_transit")]
    future_end = on_truck(ended=-timedelta(minutes=45))
    assert patterns(future_end) == []


def test_silent_transit_alerts_strictly_after_its_threshold():
    """FR-004 (extension) : transit muet strictement au-delà de 6 h."""
    assert patterns(at_depot(hours=6)) == []
    exact = at_depot(hours=6)
    [alert] = custody_gaps([exact], NOW + SECOND).alerts
    assert (alert.pattern, alert.severity) == ("silent_transit", "medium")
    assert alert.place == "DEPOT-TOURS"
    assert alert.explanation == (
        "Transit muet : aucun événement de garde depuis 6 h 00 min (Réception confirmée le "
        "mercredi 16/12/2026 à 05:00, chez DEPOT-TOURS), au-delà du seuil de 6 heures "
        "(FR-004, extension)."
    )
    assert "manifeste de réception du dépôt DEPOT-TOURS" in alert.actions[1]
    later = custody_gaps([exact], NOW + timedelta(hours=1, microseconds=250))
    assert "rupture de garde le mercredi 16/12/2026 à 12:00 : 1 transit muet." in later.explanation


def test_silent_transit_is_measured_on_utc_instants_across_the_autumn_clock_change():
    last = datetime(2026, 10, 25, 1, 30)
    exactly_six_hours = datetime(2026, 10, 25, 6, 30)
    parcel = CustodyParcel(parcel_id="C-1", last_event_at=last, holder="DEPOT-TOURS")
    assert custody_gaps([parcel], exactly_six_hours).alerts == ()
    report = custody_gaps([parcel], exactly_six_hours + SECOND)
    assert [alert.age_seconds for alert in report.alerts] == [6 * 3600 + 1]
    assert "HYP-006" in report.hypotheses


def test_the_rule_never_declares_a_parcel_lost_and_always_hands_over_to_a_human():
    report = custody_gaps([
        released("A", age=timedelta(days=3)), on_truck("B", ended=timedelta(days=3)),
        at_depot("C", hours=72),
        CustodyParcel(parcel_id="D", last_event_at=NOW - timedelta(days=9)),
    ], NOW)
    assert len(report.alerts) == 4 and report.requires_human
    for alert in report.alerts:
        data = alert.to_dict()
        assert data["proposed_decision"] == "contact_last_holder" and data["requires_human"]
        assert "la règle ne déclare jamais un colis perdu (NFR-013)" in data["actions"][-1]
    record = report.to_record()
    assert record["decider"] == "rule" and record["requires_human"]
    assert "lost" not in json.dumps(record["outcome"]) and "Perdu" not in json.dumps(record)
    unknown = next(alert for alert in report.alerts if alert.parcel_id == "D")
    assert unknown.holder is None and unknown.actions[0].startswith("Identifier le dernier")


def test_report_is_idempotent_and_sorted_by_severity_then_age():
    parcels = [
        at_depot("SILENT-OLD", hours=30), at_depot("SILENT-NEW", hours=7),
        released("HANDOVER", age=timedelta(hours=5)), on_truck("TRUCK", ended=timedelta(hours=2)),
        at_depot("FINE", hours=1),
    ]
    first = custody_gaps(parcels, NOW).to_record()
    again = custody_gaps(list(reversed(parcels)), NOW).to_record()
    assert first == again
    assert [item["parcel_id"] for item in first["outcome"]["alerts"]] == [
        "HANDOVER", "TRUCK", "SILENT-OLD", "SILENT-NEW",
    ]
    assert first["outcome"]["by_pattern"] == {
        "handover_unconfirmed": 1, "left_on_truck": 1, "silent_transit": 2,
    }
    assert first["inputs"]["examined"] == 5 and first["hypotheses"] == ["HYP-R09"]
    assert first["explanation"].startswith(
        "4 colis sur 5 présentent une rupture de garde le mercredi 16/12/2026 à 11:00 : "
        "1 remise non confirmée, 1 colis resté dans le camion, 2 transits muets."
    )


def test_thresholds_come_from_the_versioned_policy():
    policy = with_custody(handover_ack_hours=8, left_on_truck_grace_minutes=0,
                          silent_transit_hours=12)
    parcels = [released("H", age=timedelta(hours=5)), on_truck("T", ended=SECOND),
               at_depot("S", hours=7)]
    assert patterns(*parcels, policy=policy) == [("T", "left_on_truck")]
    record = custody_gaps(parcels, NOW, policy).to_record()
    assert record["thresholds"] == {
        "handover_ack_hours": 8, "left_on_truck_grace_minutes": 0, "silent_transit_hours": 12,
    }
    quiet = custody_gaps([at_depot(hours=1)], NOW, policy)
    assert quiet.explanation.startswith("Aucune rupture de garde le mercredi 16/12/2026 à 11:00")
    assert not quiet.requires_human


@pytest.mark.parametrize("mutate, message", [
    (lambda c: c.pop("silent_transit_hours"), "manquantes"),
    (lambda c: c.update(lost_after_hours=24), "inconnues"),
    (lambda c: c.update(handover_ack_hours=0), "entier"),
    (lambda c: c.update(silent_transit_hours=True), "entier"),
    (lambda c: c.update(left_on_truck_grace_minutes=1441), "entier"),
])
def test_invalid_custody_thresholds_are_refused(mutate, message):
    document = default_policy().document()
    mutate(document["alerts"]["custody"])
    with pytest.raises(PolicyError, match=message):
        parse_policy(document)


def test_custody_inputs_are_validated():
    with pytest.raises(TypeError, match="CustodyParcel"):
        custody_gaps([{"parcel_id": "C-1"}], NOW)
    with pytest.raises(ValueError, match="parcel_id"):
        CustodyParcel(parcel_id=" ", last_event_at=NOW)
    with pytest.raises(TypeError, match="last_event_at"):
        CustodyParcel(parcel_id="C-1", last_event_at="2026-12-16")
    with pytest.raises(ValueError, match="destination"):
        Handover("DEPOT-TOURS", "", NOW)
    with pytest.raises(TypeError, match="outcome_recorded"):
        CustodyParcel(parcel_id="C-1", last_event_at=NOW, outcome_recorded="non")
