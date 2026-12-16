"""Moteur de croyance (r4t_belief) : contrat Belief v1 sur de petits cas synthétiques."""

import importlib.util
import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from r4t_belief import (
    SCHEMA,
    Event,
    Params,
    account_stake,
    believe,
    default_params,
    eta_cdf,
    fit,
    legacy_events,
    parcel_core_events,
)
from r4t_belief.questions import TEMPLATES
from r4t_belief.survival import SCHEMA as PARAMS_SCHEMA

ROOT = Path(__file__).resolve().parents[2]
T0 = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
PARAMS = Params({
    "schema": PARAMS_SCHEMA,
    "settings": {"ask": {"anomaly_p": 0.1, "entropy_bits": 2.0, "max_questions": 3}},
    "states": {
        "transit@depot": {
            "n": 100, "prior": 0.05, "tail_half_life_h": 2.0,
            "survival": [[2.0, 0.8], [6.0, 0.3], [12.0, 0.05]],
        },
        "delivery@vehicle": {
            "n": 100, "prior": 0.01, "tail_half_life_h": 4.0,
            "survival": [[4.0, 0.5], [8.0, 0.1]],
        },
    },
})


def h(hours):
    return T0 + timedelta(hours=hours)


def journey(*extra):
    return [
        Event("P1", "registered", h(-2), place_kind="sender", place_id="EXP-1"),
        Event("P1", "picked_up", h(0), place_kind="depot", place_id="Entrepôt Lyon"),
        *extra,
    ]


def released():
    return journey(Event("P1", "transfer_released", h(1), place_kind="depot",
                         place_id="Entrepôt Lyon", to_kind="vehicle", to_id="VAN-07"))


def test_confirmed_holder_gives_high_certainty():
    belief = believe(journey(), h(0.1), PARAMS)
    assert belief.holder_confirmed == {
        "kind": "depot", "id": "Entrepôt Lyon", "since": "2026-12-16T08:00:00Z",
    }
    assert belief.locations[0][:2] == ("depot", "Entrepôt Lyon")
    assert belief.locations[0][2] > 0.99
    assert belief.open_transfer is None and belief.questions == ()


def test_open_transfer_splits_mass_and_unknown_grows():
    early, late = believe(released(), h(1.2), PARAMS), believe(released(), h(4), PARAMS)
    assert early.open_transfer == {
        "from": {"kind": "depot", "id": "Entrepôt Lyon"},
        "to": {"kind": "vehicle", "id": "VAN-07"},
        "released_at": "2026-12-16T09:00:00Z",
    }
    mass = {(k, i): p for k, i, p in early.locations}
    assert mass[("vehicle", "VAN-07")] == pytest.approx(
        mass[("depot", "Entrepôt Lyon")] * 0.7 / 0.3, rel=1e-3,
    )
    unknown = {k: p for k, _, p in late.locations}["unknown"]
    assert unknown > dict((k, p) for k, _, p in early.locations).get("unknown", 0.0)
    assert late.holder_confirmed["id"] == "Entrepôt Lyon"


def test_silence_raises_anomaly_monotonically_and_alert_threshold_is_consistent():
    values = [believe(journey(), h(t), PARAMS).anomaly_p for t in (0.5, 3, 7, 13, 20, 40)]
    assert values == sorted(values) and values[0] < 0.05 and values[-1] > 0.9
    model = PARAMS.model("transit@depot")
    limit = model.alert_after(0.1)
    assert model.anomaly(limit) >= 0.1 > model.anomaly(limit - 0.01)


def test_state_without_history_falls_back_to_a_coarser_state():
    assert PARAMS.model("transit@depot+retry") is PARAMS.model("transit@depot")
    assert PARAMS.model("transit@vehicle") is PARAMS.model("delivery@vehicle")
    assert PARAMS.model("something@else") is PARAMS.default


def test_delivered_closes_the_belief():
    events = journey(Event("P1", "delivered", h(30), place_kind="recipient"))
    belief = believe(events, h(200), PARAMS, deadline=h(31))
    assert belief.locations == (("recipient", "", 1.0),)
    assert (belief.anomaly_p, belief.silence_h, belief.entropy_bits) == (0.0, 0.0, 0.0)
    assert belief.questions == () and belief.p_on_time == 1.0
    assert believe(events, h(200), PARAMS, deadline=h(29)).p_on_time == 0.0


def test_p_on_time_combines_eta_distribution_and_anomaly():
    eta = {"p10": h(10), "p50": h(20), "p90": h(30)}
    assert eta_cdf(eta, h(15)) == pytest.approx(0.3)
    assert eta_cdf({"0.1": h(10), "0.9": h(30)}, h(20)) == pytest.approx(0.5)
    assert eta_cdf({0.1: h(10), 0.5: h(20), 0.9: h(20)}, h(20)) == pytest.approx(0.9)
    belief = believe(journey(), h(1), PARAMS, deadline=h(15), eta=eta)
    assert belief.p_on_time == pytest.approx(0.3 * (1 - belief.anomaly_p), abs=1e-4)
    assert believe(journey(), h(1), PARAMS, deadline=h(15)).p_on_time is None
    assert believe(journey(), h(1), PARAMS, deadline=h(15), eta={}).p_on_time is None
    assert believe(journey(), h(1), PARAMS, eta=eta).p_on_time is None
    end_of_day = believe(journey(), h(1), PARAMS, deadline=date(2026, 12, 16),
                         eta={0.5: datetime(2026, 12, 16, 22, 59, tzinfo=UTC)})
    assert end_of_day.p_on_time == pytest.approx(1 - end_of_day.anomaly_p, abs=1e-4)
    deadline_result = SimpleNamespace(deadline=date(2026, 12, 16))
    assert believe(journey(), h(1), PARAMS, deadline=deadline_result,
                   eta={0.5: h(16)}).p_on_time == 0.0


def test_questions_are_ranked_closed_about_the_parcel_and_weighted_by_stake():
    belief = believe(released(), h(4), PARAMS, stake_eur=20.0)
    questions = belief.questions
    assert 1 <= len(questions) <= 3
    assert [q["score"] for q in questions] == sorted((q["score"] for q in questions),
                                                     reverse=True)
    top = questions[0]
    assert top["to_role"] == "Chauffeur" and top["target_id"] == "VAN-07"
    assert top["question"] == "Le colis P1 est-il à bord de votre camion (VAN-07) ?"
    assert top["score"] == pytest.approx(top["expected_entropy_reduction_bits"] * 20, rel=1e-3)
    assert {q["to_role"] for q in questions} <= {"Quai", "Chauffeur"}
    # CON-012 : seulement « le colis est-il ici ? », jamais le comportement d'une personne.
    assert all(t.startswith(("Le colis {parcel}", "Avez-vous reçu le colis"))
               for t in TEMPLATES.values())
    assert believe(released(), h(1.05), PARAMS).questions == ()


def test_delivery_silence_puts_doubt_on_an_unscanned_handover():
    events = journey(Event("P1", "out_for_delivery", h(2), place_kind="vehicle",
                           place_id="VAN-07"))
    belief = believe(events, h(14), PARAMS)
    kinds = {k for k, _, _ in belief.locations}
    assert {"vehicle", "recipient", "unknown"} <= kinds
    assert "Destinataire" in {q["to_role"] for q in belief.questions}


def test_no_question_to_a_place_nobody_can_be_identified_for():
    events = journey(Event("P1", "out_for_delivery", h(2), place_kind="vehicle"))
    questions = believe(events, h(30), PARAMS).questions
    assert questions and {q["to_role"] for q in questions} == {"Destinataire"}


def test_only_positions_known_gives_an_unlocated_belief():
    position = Event("P1", "position", h(0), place_kind="vehicle", place_id="VAN-07")
    belief = believe([position], h(1), PARAMS).to_dict()
    assert belief["locations"] == [{"place_kind": "unknown", "place_id": "", "p": 1.0}]
    assert belief["holder_confirmed"] is None and belief["questions"] == []


def test_answer_from_the_dock_restores_certainty():
    answer = Event("P1", "scan", h(5), place_kind="vehicle", place_id="VAN-07",
                   source="réponse du chauffeur")
    belief = believe([*released(), answer], h(5.01), PARAMS)
    assert belief.open_transfer is None
    assert belief.locations[0][:2] == ("vehicle", "VAN-07") and belief.locations[0][2] > 0.99


def test_planned_movement_defers_the_silence_clock():
    plan = Event("P1", "planned", h(0.5), expected_at=h(48))
    assert believe(journey(plan), h(40), PARAMS).anomaly_p == 0.0
    assert believe(journey(), h(40), PARAMS).anomaly_p > 0.9
    assert believe(journey(plan), h(60), PARAMS).silence_h == 12.0


def test_events_recorded_after_now_are_ignored():
    late = Event("P1", "delivered", h(3), recorded_at=h(10), place_kind="recipient")
    assert believe(journey(late), h(5), PARAMS).locations[0][0] == "depot"
    assert believe(journey(late), h(10), PARAMS).locations[0][0] == "recipient"


def test_belief_is_deterministic_and_order_independent():
    events = released()
    shuffled = events[:]
    random.Random(7).shuffle(shuffled)
    first = json.dumps(believe(events, h(4), PARAMS).to_dict(), sort_keys=True)
    assert json.dumps(believe(shuffled, h(4), PARAMS).to_dict(), sort_keys=True) == first


def test_contract_shape_v1():
    belief = believe(released(), h(4), PARAMS, deadline=h(30), eta={0.5: h(20)}).to_dict()
    assert list(belief) == [
        "schema", "parcel_id", "as_of", "locations", "holder_confirmed", "open_transfer",
        "silence_h", "anomaly_p", "entropy_bits", "p_on_time", "questions", "evidence",
        "account",
    ]
    assert belief["account"] is None
    assert belief["schema"] == SCHEMA == "r4t.belief.v1"
    assert belief["as_of"] == "2026-12-16T12:00:00Z"
    assert sum(loc["p"] for loc in belief["locations"]) == pytest.approx(1.0, abs=1e-3)
    assert set(belief["locations"][0]) == {"place_kind", "place_id", "p"}
    assert set(belief["questions"][0]) == {
        "to_role", "target_id", "question", "expected_entropy_reduction_bits", "stake_eur",
        "score",
    }
    assert set(belief["evidence"][0]) == {"kind", "at", "source"}
    json.dumps(belief)


def test_legacy_adapter_maps_states_and_paris_time():
    rows = [
        {"colis_id": "7", "etat": "Retourne", "horodatage": "2026-11-27T16:12:17",
         "entrepot_id": None, "camion_id": None},
        {"colis_id": "7", "etat": "Enregistre", "horodatage": "2026-12-10T08:00:00",
         "entrepot_id": None, "camion_id": None},
        {"colis_id": "7", "etat": "EnTransit", "horodatage": "2026-12-10T14:00:00",
         "entrepot_id": "1", "camion_id": None},
        {"colis_id": "7", "etat": "EnLivraison", "horodatage": "2026-12-10T20:00:00",
         "entrepot_id": None, "camion_id": "3"},
        {"colis_id": "7", "etat": "EnTransit", "horodatage": "2026-12-11T02:00:00",
         "entrepot_id": None, "camion_id": None},
    ]
    events = legacy_events(rows)["7"]
    assert [e.kind for e in events] == [
        "registered", "picked_up", "out_for_delivery", "unloaded",
    ]
    assert events[0].at == datetime(2026, 12, 10, 7, 0, tzinfo=UTC)
    assert (events[1].place_kind, events[1].place_id) == ("depot", "1")
    assert (events[2].place_kind, events[2].place_id) == ("vehicle", "3")
    assert believe(events, events[-1].at, PARAMS).state == "transit@unknown+retry"


def test_fit_estimates_survival_with_censoring_and_loss_prior():
    def parcel(pid, gap, last):
        return [
            Event(pid, "picked_up", h(0), place_kind="depot", place_id="D"),
            Event(pid, last, h(gap), place_kind="recipient" if last == "delivered" else
                  "unknown"),
        ]
    parcels = [parcel("a", 2, "delivered"), parcel("b", 4, "delivered"),
               parcel("c", 14, "declared_lost"), [parcel("d", 1, "delivered")[0]]]
    states = fit(parcels, end_at=h(3))
    depot = states["transit@depot"]
    assert depot["survival"] == [[2.0, 0.666667], [4.0, 0.0]]
    assert (depot["n"], depot["censored"], depot["lost"]) == (2, 1, 1)
    assert depot["prior"] == pytest.approx(1.5 / 5)


def test_parcel_core_adapter_is_read_only_and_drops_personal_subjects():
    parcel = SimpleNamespace(id="GLOBAL-001", warehouse="Entrepôt Lyon")
    t = datetime(2026, 12, 16, 8, 0)

    def row(action, minutes, **data):
        return SimpleNamespace(action=action, actor="jean.dupont", data=data,
                               occurred_at=t + timedelta(minutes=minutes), recorded_at=None)
    rows = [row("demo-created", 0), row("receive", 10, _receipt_warehouse="Entrepôt Lyon"),
            row("inspect", 20), row("release", 30, destination="VAN-1", tour="T1"),
            row("load", 40, truck="VAN-1", tour="T1"), row("fail", 90, note="Absent")]
    positions = [SimpleNamespace(truck="VAN-1", occurred_at=t + timedelta(minutes=95))]
    events = parcel_core_events(parcel, rows, positions)
    assert [e.kind for e in events] == [
        "registered", "transfer_received", "scan", "transfer_released", "out_for_delivery",
        "delivery_attempt", "position",
    ]
    assert all("jean" not in f"{e.actor_id}{e.source}" for e in events)
    belief = believe(events, datetime(2026, 12, 16, 9, 40, tzinfo=UTC))
    assert belief.holder_confirmed["id"] == "VAN-1" and belief.state == "delivery@vehicle+retry"


def test_committed_params_hold_aggregates_only():
    document = default_params().document
    assert document["schema"] == PARAMS_SCHEMA
    assert set(document) == {"schema", "fitted_on", "settings", "states"}
    for state in document["states"].values():
        assert set(state) == {"n", "censored", "lost", "prior", "quantiles_h", "survival",
                              "tail_half_life_h"}


def test_account_stake_adds_retention_value_only_for_an_account_at_risk():
    account = {"account_id": "10", "annual_revenue_eur": 6737.90, "at_risk": True}
    assert account_stake(15.0, account) == 7252.9
    assert account_stake(15.0, {**account, "at_risk": False}) == 15.0
    assert account_stake(None, None) is None
    belief = believe(released(), h(4), PARAMS, stake_eur=7252.9, account=account).to_dict()
    assert belief["account"] == account
    top = belief["questions"][0]
    assert top["score"] == pytest.approx(top["expected_entropy_reduction_bits"] * 7252.9,
                                         rel=1e-3)


def test_demo_snapshots_are_up_to_date():
    spec = importlib.util.spec_from_file_location("demo_croyance",
                                                  ROOT / "tools" / "demo_croyance.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    params = default_params()
    zara, silent = demo.zara_360(params), demo.silent(params)
    for name, document in (("croyance-zara-360.json", zara),
                           ("croyance-sans-nouvelles.json", silent)):
        committed = json.loads((demo.OUT / name).read_text(encoding="utf-8"))
        assert committed == json.loads(json.dumps(document, ensure_ascii=False)), name
        assert all(s["belief"]["account"]["name"] == "Zara" for s in committed["snapshots"])
    anomalies = [s["belief"]["anomaly_p"] for s in zara["snapshots"]]
    assert anomalies[2:] == sorted(anomalies[2:]) and anomalies[-1] > 0.5
    assert [s["simulated"] for s in zara["snapshots"]][:3] == [False, False, False]
    assert zara["question_to_ask"]["to_role"] == "Quai"
    assert zara["question_to_ask"]["target_id"] == "entrepôt 6"
    assert silent["question_asked"]["to_role"] == "Quai"
    anomalies = [s["belief"]["anomaly_p"] for s in silent["snapshots"]]
    assert anomalies[1] < anomalies[2] < anomalies[3] and anomalies[4] < 0.01
