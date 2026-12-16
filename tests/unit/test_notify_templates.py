import json
from datetime import UTC, date, datetime, timedelta

from r4t_notify import (
    Party,
    attempt_from_parcel_event,
    default_policy,
    eta_change_from_tracking,
    forecast_changes_from_route_approved,
    handle_choice,
    plan_attempt,
    plan_eta_change,
    plan_forecast_change,
)
from r4t_notify.templates import MESSAGE_PLACEHOLDERS, fold

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)
DRIVER = "Jean Martin"
LEA = Party("recipient", email="lea@example.invalid")
JEANNE = Party("sender", email="jeanne@example.invalid")
DATES = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]
LABELS = {"absent": "Absent", "refus": "Refus", "acces_impossible": "Accès impossible",
          "adresse_incorrecte": "Adresse incorrecte", "colis_endommage": "Colis endommagé",
          "autre": "Autre"}


def every_message():
    messages = []
    changes = forecast_changes_from_route_approved(
        {"tour": "DEMO-TOUR", "proposal": "p1", "actor": DRIVER},
        [{"parcel_id": "DEMO-001", "previous_date": "2026-12-22", "new_date": "2026-12-23"}],
        occurred_at=NOW, incident_id="INC-1", reason="meteo",
    )
    messages += plan_forecast_change(changes[0], recipient=LEA, sender=JEANNE, now=NOW,
                                     candidate_dates=DATES, warehouse="Marseille").messages
    view = {"id": "DEMO-001", "eta": "2026-12-23T14:00:00Z", "reference_eta":
            "2026-12-23T13:00:00Z", "eta_status": "Estimation actualisée", "truck": "GA-001-AA",
            "driver": DRIVER, "position": [0.6848, 47.3941]}
    messages += plan_eta_change(eta_change_from_tracking(view, observed_at=NOW),
                                recipient=LEA, now=NOW).messages
    for code, label in LABELS.items():
        event = {"id": f"evt-{code}", "parcel_id": "DEMO-001", "action": "fail",
                 "actor": DRIVER, "occurred_at": "2026-12-21T08:30:00Z",
                 "data": {"note": label, "truck": "GA-001-AA", "tour": "DEMO-TOUR"}}
        plan = plan_attempt(attempt_from_parcel_event(event, warehouse="Bourges"),
                            recipient=LEA, sender=JEANNE, now=NOW, candidate_dates=DATES)
        messages += plan.messages
        if plan.offer is not None and code == "absent":
            for option in ("date-2026-12-23", "relay-RP-BOU-01"):
                _, confirmation = handle_choice(plan.offer, option, recipient=LEA,
                                                sender=JEANNE, now=NOW + timedelta(hours=1))
                messages += confirmation.messages
    return messages


def test_every_template_kind_is_rendered_by_the_rules():
    assert {m.kind for m in every_message()} == set(MESSAGE_PLACEHOLDERS)


def test_rendered_messages_never_contain_the_driver_the_truck_or_positions():
    text = json.dumps([m.to_dict() for m in every_message()], ensure_ascii=False)
    for secret in (DRIVER, "Martin", "GA-001-AA", "DEMO-TOUR\"", "47.39", "0.68"):
        assert secret not in text


def test_rendered_messages_promise_no_refund_and_stay_plain_accessible_text():
    footer = default_policy().templates.footer
    for message in every_message():
        folded = fold(message.subject + message.body)
        assert not any(term in folded for term in ("rembours", "indemn", "dedommag"))
        assert message.body.startswith("Bonjour,") and message.body.endswith(footer)
        assert message.simulated is True and "\n\n\n" not in message.body
        assert all(ord(char) < 0x2190 for char in message.body)
        assert all(len(line) <= 220 for line in message.body.splitlines())


def test_options_are_listed_as_numbered_text_not_only_as_structured_data():
    plan = plan_attempt(
        attempt_from_parcel_event(
            {"id": "evt-x", "parcel_id": "DEMO-001", "action": "fail",
             "occurred_at": NOW, "data": {"note": "Absent"}}, warehouse="Paris"),
        recipient=LEA, now=NOW, candidate_dates=DATES,
    )
    message = plan.messages[0]
    for number, option in enumerate(message.options, 1):
        assert option["number"] == number
        assert f"Option {number} : " in message.body
        assert option["label"] in message.body
