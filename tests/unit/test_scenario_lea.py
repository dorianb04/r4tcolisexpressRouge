"""Engine-level rehearsal of the « colis de Léa » golden thread (tools/scenario_lea.py)."""

import copy
import importlib.util
import json
import socket
import sys
from datetime import date
from pathlib import Path

import pytest

from r4t_ai.decisions import load_policy as decision_policy
from r4t_rules import RiskRequest, assess_deadline_risk

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "scenario_lea.py"


def _load_tool():
    spec = importlib.util.spec_from_file_location("scenario_lea_tool", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


scenario = _load_tool()


@pytest.fixture(scope="module")
def dossier():
    return scenario.build_dossier(scenario.load_fixture_trace())


def _decisions(dossier, ref):
    return [item for item in dossier["decisions"] if item["decision_ref"] == ref]


def test_lea_scenario_two_runs_are_byte_identical_and_committed_outputs_are_current(capsys):
    first = scenario.render(scenario.load_fixture_trace())
    second = scenario.render(scenario.load_fixture_trace())
    assert first[:2] == second[:2]
    assert scenario.check_outputs() == 0
    assert "à jour" in capsys.readouterr().out


def test_lea_scenario_runs_without_any_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Aucune connexion réseau n'est permise pendant le scénario.")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    rebuilt = scenario.build_dossier(scenario.load_fixture_trace())
    assert rebuilt["completeness"]["complete"] is True


def test_lea_scenario_replayed_tour_is_identical_and_marked_simulated(dossier, capsys):
    positions = dossier["positions"]
    assert positions and all(item["simulated"] is True for item in positions)
    assert not any({"driver", "driver_name", "chauffeur", "conducteur"} & set(item)
                   for item in positions)
    polyline = dossier["trace"]["scenario"]["telemetry"]["polyline"]
    new_tour = [item for item in positions if item["tour_id"] == "TOUR-BOU-LYO-20261221"]
    assert (new_tour[0]["lat"], new_tour[0]["lon"]) == (polyline[2]["lat"], polyline[2]["lon"])
    assert (new_tour[-1]["lat"], new_tour[-1]["lon"]) == (polyline[-1]["lat"], polyline[-1]["lon"])
    assert new_tour[-1]["km"] == 446.6
    offsets = [item["replay_offset_seconds"] for item in positions]
    assert offsets == list(range(0, 30 * len(positions), 30))

    trace = scenario.trace_from_dossier(dossier)
    assert scenario.simulate_positions(trace["scenario"]["telemetry"], "VAN-TRS-01") == positions
    assert scenario.build_dossier(trace) == dossier
    assert scenario.replay(scenario.JSON_FILE) == 0
    assert "Rejeu identique" in capsys.readouterr().out


def test_lea_scenario_replay_detects_a_tampered_position(dossier, tmp_path, capsys):
    tampered = copy.deepcopy(dossier)
    tampered["positions"][3]["lat"] += 0.5
    path = tmp_path / "dossier.json"
    path.write_text(scenario.render_json(tampered), encoding="utf-8")

    assert scenario.replay(path) == 1
    assert "NON identique" in capsys.readouterr().out


def test_lea_scenario_every_step_has_a_proof_and_a_journaled_decision(dossier):
    proofs = {item["proof_id"]: item for item in dossier["proofs"]}
    decisions = {item["decision_record_id"]: item for item in dossier["decisions"]}
    assert [step["step"] for step in dossier["steps"]] == list(range(1, 9))
    for step in dossier["steps"]:
        assert step["proof_ids"], step["key"]
        assert step["proof"] in step["proof_ids"]
        assert all(len(proofs[proof_id]["sha256"]) == 64 for proof_id in step["proof_ids"])
        if step["key"] != "positions":
            assert step["decision_ids"], step["key"]
    for record in decisions.values():
        assert record["decider"] in {"rule", "model", "human"}
        assert record["version"] and record["result"] is not None
        assert {"confidence", "threshold", "inputs_sha256", "human_validation"} <= set(record)
    for ref in ("DEC-003", "DEC-004", "DEC-005"):
        for record in _decisions(dossier, ref):
            assert record["human_validation"]["role"]
    for record in _decisions(dossier, "DEC-004") + _decisions(dossier, "DEC-007"):
        assert isinstance(record["confidence"], float) and record["threshold"]
    assert dossier["completeness"]["complete"] is True
    assert dossier["events"][-1]["type"] == "dossier.closed"
    assert {"photo", "signature_fictive", "sceau_du_dossier"} <= {
        item["kind"] for item in dossier["proofs"]}


def test_lea_scenario_messages_are_simulated_fictitious_and_reveal_no_driver(dossier, capsys):
    messages = dossier["messages"]
    assert {item["kind"] for item in messages} >= {"forecast_change.recipient",
                                                   "choice.recipient"}
    assert all(item["simulated"] is True and item["channel"] == "email-simulated"
               and item["address_masked"].endswith("@example.invalid") for item in messages)
    revealing = {"chauffeur", "conducteur", "camion", "VAN-TRS-01"}
    revealing |= {item["tour_id"] for item in dossier["positions"]}
    revealing |= {str(item[axis]) for item in dossier["positions"] for axis in ("lat", "lon")}
    for item in messages:
        text = (item["subject"] + "\n" + item["body"]).lower()
        assert not any(token.lower() in text for token in revealing), item["kind"]
        assert "message simulé" in text
    side = dossier["side_examples"]["address_outside_allowlist"]
    assert side["messages"] == 0
    assert any(record["outcome"] == "blocked"
               and record["reasons"] == ["domain_not_allowlisted"] for record in side["decisions"])
    assert "r4tcolisexpress" not in json.dumps(messages)
    assert scenario.show_inbox(scenario.JSON_FILE) == 0
    inbox = capsys.readouterr().out
    assert "l***@example.invalid" in inbox and "mardi 22 décembre 2026" in inbox


def test_lea_scenario_incident_received_twice_is_ingested_once(dossier):
    received = [item for item in dossier["events"] if item["type"] == "incident.received"]
    assert len(received) == 1
    log = received[0]["details"]["ingestion_log"]
    assert [entry["outcome"] for entry in log] == ["stored", "duplicate_ignored"]
    assert len({entry["payload_sha256"] for entry in log}) == 1

    inbox = scenario.IncidentInbox()
    event = {"id": "evt-1", "name": "Blizzard", "date": "2026-12-17T07:40:00+01:00",
             "description": "Route fermée"}
    inbox.ingest({"events": [event, event]}, "2026-12-17T07:42:00+01:00")
    assert len(inbox.stored) == 1
    with pytest.raises(scenario.ScenarioError, match="rapprochement"):
        inbox.ingest({"events": [{**event, "description": "Autre texte"}]},
                     "2026-12-17T07:44:00+01:00")


def test_lea_scenario_deadline_and_risk_are_those_of_the_rules_engine(dossier):
    trace = dossier["trace"]["scenario"]
    thread = scenario.GoldenThread(scenario.load_fixture_trace())
    parcel = trace["parcel"]
    deadline = thread.compute_deadline_for(parcel["parcel_id"], trace["pickup"]["event_time"],
                                           parcel["measured_cm"], parcel["declared_cm"])
    assert deadline.deadline == date(2027, 1, 6) and deadline.category == "big"
    assert _decisions(dossier, "DEC-001")[0]["engine_record"] == deadline.to_record()
    assert dossier["parcel"]["recipient_expected_date"] == "2026-12-24"

    risk = assess_deadline_risk(RiskRequest.from_deadline(
        deadline, date(2026, 12, 22), sender_kind="individual", recipient_kind="individual"))
    risk_record = next(item for item in _decisions(dossier, "DEC-001")
                       if item["engine"] == "r4t_rules.deadline_risk")
    assert risk_record["engine_record"] == risk.to_record()
    assert (risk.status, risk.gap_working_days) == ("on_time", -9)
    tower = {item["parcel_id"]: item for item in dossier["control_tower"]["risks_after_replanning"]}
    assert tower["DEMO-TRS-0002"]["status"] == "at_risk"
    assert tower["DEMO-TRS-0002"]["gap_working_days"] == 1
    assert tower["DEMO-TRS-0002"]["proposed_decision"] == "replan_priority_and_notify"


def test_lea_scenario_tour_respects_the_truck_capacity_and_flags_the_oversized_parcel(dossier):
    tour = _decisions(dossier, "DEC-003")[0]
    assignment = tour["result"]["assignment"]
    assert assignment["load_kg"] <= 1040 and assignment["load_m3"] <= 3.65
    assigned = [line["parcel_id"] for line in assignment["assigned"]]
    assert len(assigned) == len(set(assigned)) and "DEMO-LEA-0001" in assigned
    assert [(line["parcel_id"], line["reason"]) for line in assignment["flagged"]] == [
        ("DEMO-TRS-0005", "exceeds_vehicle")]
    assert tour["human_validation"]["approved"] is True


def test_lea_scenario_replanning_applies_and_notifies_only_the_approved_version(dossier):
    votes = {item["result"]["proposal_version"]: item for item in _decisions(dossier, "DEC-005")}
    assert votes[1]["result"]["approved"] is False and votes[2]["result"]["approved"] is True
    applied = next(item for item in dossier["events"] if item["type"] == "replanning.applied")
    assert applied["details"]["proposal_sha256"] == votes[2]["result"]["proposal_sha256"]
    approved_at = scenario.at(votes[2]["human_validation"]["at"])
    applied_at = scenario.at(applied["when"]["event_time"])
    assert approved_at <= applied_at <= min(scenario.at(item["created_at"])
                                            for item in dossier["messages"])
    notified = next(item for item in _decisions(dossier, "DEC-011")
                    if item["result"]["audience"] == "recipient")
    assert notified["human_validation"]["decision_ref"].startswith("replanification-v2-")
    assert notified["engine_record"]["inputs"]["new_date"] == "2026-12-22"
    choice = next(item for item in dossier["events"] if item["type"] == "recipient.choice_recorded")
    assert choice["details"]["option_id"] == "relay-RP-LYO-01"


def test_lea_scenario_refund_promise_reply_is_blocked_by_the_guard(dossier):
    guard = _decisions(dossier, "DEC-007")[0]
    threshold = decision_policy()["thresholds"]["guard_block"]
    assert guard["threshold"] == {"guard_block": threshold}
    assert guard["result"]["risks"]["refund_promise"] >= threshold
    assert guard["result"]["blocked"] is True and guard["result"]["sent"] is False
    assert guard["route"] == "human_review" and guard["requires_human"] is True
    assert not any("rembours" in item["body"].lower() for item in dossier["messages"])
