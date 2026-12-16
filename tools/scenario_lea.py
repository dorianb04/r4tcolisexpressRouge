#!/usr/bin/env python3
"""Fil d'or « Le colis de Léa » : répétition hors ligne, rejouable, et plan B de la démonstration.

Le scénario « Opération Blizzard » (docs/recit-demonstration.md) passe par les vrais moteurs du
dépôt : r4t_rules (date limite, risque de dépassement, respect du SLA), r4t_notify (notification
simulée, options et choix du destinataire) et r4t_ai.decisions (seuils de DEC-004 et garde
DEC-007). Les réponses de modèle sont des fixtures fictives, servies par un transport de rejeu
qui n'ouvre aucune connexion. Horloge figée, identifiants fixes : ni réseau, ni nuage, ni base.

    python tools/scenario_lea.py                  # régénère docs/demo/lea-fil-dor.{json,md}
    python tools/scenario_lea.py --check          # code 1 si les fichiers commités sont obsolètes
    python tools/scenario_lea.py --replay docs/demo/lea-fil-dor.json [--pace 1]
    python tools/scenario_lea.py --inbox docs/demo/lea-fil-dor.json   # boîte simulée de Léa

Le rejeu (plan B) repart de la seule trace enregistrée dans le dossier (imprévu reçu, positions
simulées, réponses enregistrées), refait chaque décision et vérifie que le dossier obtenu est
identique à celui qui a été enregistré.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from r4t_ai.decisions import DecisionService  # noqa: E402
from r4t_ai.decisions import load_policy as decision_policy  # noqa: E402
from r4t_ai.settings import Settings  # noqa: E402
from r4t_notify import (  # noqa: E402
    ForecastChange,
    Party,
    SimulatedChannel,
    handle_choice,
    mask_email,
    plan_forecast_change,
    working_day_candidates,
)
from r4t_notify import default_policy as notification_policy  # noqa: E402
from r4t_rules import (  # noqa: E402
    DeadlineRequest,
    Dimensions,
    RiskRequest,
    assess_deadline_risk,
    assess_deadline_risks,
    compute_deadline,
    sla_status,
)
from r4t_rules import default_policy as contract_policy  # noqa: E402

FIXTURES = ROOT / "tools" / "scenario_lea"
OUTPUT_DIR = ROOT / "docs" / "demo"
JSON_FILE = OUTPUT_DIR / "lea-fil-dor.json"
MD_FILE = OUTPUT_DIR / "lea-fil-dor.md"
SCHEMA = "r4t-dossier-fil-dor.v1"
PARIS = ZoneInfo("Europe/Paris")
# r4t_ai.decisions only uses these to build a URL handed to the transport; the replay
# transport below ignores it and never opens a connection.
REPLAY_SETTINGS = Settings(
    foundry_endpoint="https://rejeu.invalid",
    project_endpoint="https://rejeu.invalid",
    search_endpoint="https://rejeu.invalid",
)
DAYS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
ROUTE_LABELS = {
    "automatic": "décision automatique",
    "human_validates": "l'agent propose, un humain valide",
    "human_decides": "un humain décide",
    "human_review": "revue humaine",
    "blocked": "bloqué",
}


class ScenarioError(RuntimeError):
    """The fixtures contradict the golden thread: the dossier is not produced."""


def fingerprint(value) -> str:
    """Canonical SHA-256, the same as ``r4t_ai.audit.fingerprint`` and ``r4t_notify``."""
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def at(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    if value.utcoffset() is None:
        raise ScenarioError(f"Heure sans fuseau dans la trace : {text}")
    return value


def iso(value: datetime) -> str:
    return value.astimezone(PARIS).isoformat()


def fr_day(value: date) -> str:
    return f"{DAYS[value.weekday()]} {value:%d/%m/%Y}"


def fr_when(value: datetime | str) -> str:
    moment = (at(value) if isinstance(value, str) else value).astimezone(PARIS)
    return f"{fr_day(moment.date())} {moment:%H:%M}"


def fr_number(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def next_working_day(moment: datetime) -> date:
    """Scenario hypothesis: delivery on the working day after the arrival in Lyon."""
    return working_day_candidates(moment.astimezone(PARIS).date(), 1)[0]


def point_at(polyline: list[dict], km: float) -> tuple[float, float]:
    for start, end in zip(polyline, polyline[1:], strict=False):
        if start["km"] <= km <= end["km"]:
            share = (km - start["km"]) / (end["km"] - start["km"])
            return (
                round(start["lat"] + (end["lat"] - start["lat"]) * share, 4),
                round(start["lon"] + (end["lon"] - start["lon"]) * share, 4),
            )
    raise ScenarioError(f"Point kilométrique hors de la polyligne : {km}")


def simulate_positions(telemetry: dict, vehicle_id: str) -> list[dict]:
    """Fleet simulator of the scenario: one position per tick on a fixed polyline (FR-028)."""
    tick = timedelta(minutes=telemetry["tick_minutes"])
    positions: list[dict] = []
    for leg in telemetry["legs"]:
        start, end = at(leg["start"]), at(leg["end"])
        duration = (end - start).total_seconds()
        instants, current = [], start
        while current < end:
            instants.append(current)
            current += tick
        instants.append(end)
        for instant in instants:
            previous = positions[-1] if positions else None
            if previous and previous["tour_id"] == leg["tour_id"] and (
                previous["occurred_at"] == iso(instant)
            ):
                continue
            share = (instant - start).total_seconds() / duration
            km = round(leg["from_km"] + (leg["to_km"] - leg["from_km"]) * share, 1)
            lat, lon = point_at(telemetry["polyline"], km)
            sequence = len(positions) + 1
            positions.append({
                "position_id": f"POS-{sequence:02d}",
                "sequence": sequence,
                "step": leg["step"],
                "leg": leg["leg"],
                "tour_id": leg["tour_id"],
                "vehicle_id": vehicle_id,
                "occurred_at": iso(instant),
                "replay_offset_seconds": (sequence - 1) * telemetry["replay_seconds_per_position"],
                "km": km,
                "lat": lat,
                "lon": lon,
                "simulated": True,
                "source": telemetry["source"],
            })
    return positions


def load_fixture_trace(fixtures: Path = FIXTURES) -> dict:
    """Inputs of the golden thread, as recorded in ``tools/scenario_lea``."""
    scenario = read_json(fixtures / "scenario.json")
    photo_name = scenario["delivery"]["relay_handover"]["photo_fixture"]
    # Line endings are normalised so that a Windows checkout gives the same proof hash.
    photo = (fixtures / photo_name).read_bytes().replace(b"\r\n", b"\n")
    return {
        "scenario": scenario,
        "incident_api": read_json(fixtures / "incident-api.json"),
        "model_answers": read_json(fixtures / "model-answers.json"),
        "photo": {
            "file": f"tools/scenario_lea/{photo_name}",
            "sha256": hashlib.sha256(photo).hexdigest(),
            "bytes": len(photo),
            "fixture": True,
        },
        "telemetry": simulate_positions(
            scenario["telemetry"], scenario["vehicle"]["vehicle_id"]
        ),
    }


def trace_from_dossier(dossier: dict) -> dict:
    return {**copy.deepcopy(dossier["trace"]), "telemetry": copy.deepcopy(dossier["positions"])}


class ReplayTransport:
    """Transport for ``r4t_ai.decisions``: serves a recorded answer, never opens a socket."""

    def __init__(self, model: str, answers: dict):
        self.model = model
        self.answers = answers
        self.requests: list[dict] = []

    def request(self, method, url, *, scope, json=None, **_):
        questions = (json or {}).get("questions", {})
        if set(questions) != set(self.answers):
            raise ScenarioError("La réponse enregistrée ne correspond pas aux questions posées.")
        self.requests.append({
            "method": method,
            "questions_sha256": fingerprint(questions),
            "state_sha256": fingerprint(json.get("state")),
        })
        return {"model": self.model, "answers": copy.deepcopy(self.answers)}


class IncidentInbox:
    """Idempotent ingestion of the coaches' API (FR-005): one record per event identifier.

    Same contract as ``parcel_core.worker.ingest_incidents``: an identifier seen again with
    the same payload is ignored; with a different payload, a human must reconcile.
    """

    def __init__(self):
        self.stored: dict[str, dict] = {}
        self.log: list[dict] = []

    def ingest(self, body: dict, polled_at: str) -> None:
        events = body.get("events") if isinstance(body, dict) else None
        if not isinstance(events, list):
            raise ScenarioError("Réponse de l'API d'imprévus illisible.")
        for item in events:
            key, digest = item["id"], fingerprint(item)
            prior = self.stored.get(key)
            if prior is not None and prior["payload_sha256"] != digest:
                raise ScenarioError(
                    "Identifiant d'imprévu réutilisé avec un contenu différent : "
                    "rapprochement humain requis."
                )
            if prior is None:
                self.stored[key] = {"payload": item, "payload_sha256": digest,
                                    "received_at": polled_at}
            self.log.append({
                "api_event_id": key,
                "polled_at": polled_at,
                "payload_sha256": digest,
                "outcome": "duplicate_ignored" if prior else "stored",
            })


def assign_tour(parcels: list[dict], vehicle: dict) -> dict:
    """Deterministic stand-in for DEC-003, by deadline then first fit: not the real optimiser."""
    payload_g = round(vehicle["payload_kg"] * 1000)
    volume_cm3 = round(vehicle["volume_m3"] * 1_000_000)
    used_g = used_cm3 = 0
    assigned, flagged = [], []
    for item in sorted(parcels, key=lambda parcel: (parcel["deadline"], parcel["parcel_id"])):
        grams = round(item["weight_kg"] * 1000)
        length, width, height = item["measured_cm"]
        cm3 = length * width * height
        line = {"parcel_id": item["parcel_id"], "weight_kg": item["weight_kg"],
                "volume_m3": cm3 / 1_000_000, "deadline": item["deadline"]}
        if grams > payload_g or cm3 > volume_cm3:
            flagged.append({**line, "reason": "exceeds_vehicle",
                            "message": "Ne peut pas entrer dans le camion : signalé au "
                                       "superviseur au lieu d'être affecté."})
        elif used_g + grams > payload_g or used_cm3 + cm3 > volume_cm3:
            flagged.append({**line, "reason": "remaining_capacity_insufficient",
                            "message": "Capacité restante insuffisante : signalé au superviseur."})
        else:
            assigned.append(line)
            used_g += grams
            used_cm3 += cm3
    return {
        "assigned": assigned,
        "flagged": flagged,
        "load_kg": used_g / 1000,
        "load_m3": used_cm3 / 1_000_000,
        "payload_kg": vehicle["payload_kg"],
        "volume_m3": vehicle["volume_m3"],
        "feasible": used_g <= payload_g and used_cm3 <= volume_cm3,
    }


class Dossier:
    """Evidence file of one parcel (FR-022): events, proofs, decisions and messages."""

    def __init__(self):
        self.events: list[dict] = []
        self.proofs: list[dict] = []
        self.decisions: list[dict] = []
        self.messages: list[dict] = []

    @staticmethod
    def _id(items: list[dict], prefix: str, step: int) -> str:
        return f"{prefix}-{step}.{sum(item['step'] == step for item in items) + 1}"

    def event(self, step: int, kind: str, *, event_time: str, recorded_time: str, where: str,
              biz_step: str, disposition: str, source: str, actor_role: str, what: dict,
              details: dict | None = None) -> str:
        event_id = self._id(self.events, "EV", step)
        self.events.append({
            "event_id": event_id,
            "step": step,
            "type": kind,
            "what": what,
            "when": {"event_time": event_time, "recorded_time": recorded_time},
            "where": where,
            "why": {"biz_step": biz_step, "disposition": disposition},
            "source": source,
            "actor_role": actor_role,
            "details": details or {},
            "simulated": True,
        })
        return event_id

    def proof(self, step: int, kind: str, *, about: str, sha256: str, captured_at: str,
              description: str, fixture: bool = False) -> str:
        proof_id = self._id(self.proofs, "PR", step)
        self.proofs.append({
            "proof_id": proof_id,
            "step": step,
            "kind": kind,
            "about": about,
            "sha256": sha256,
            "captured_at": captured_at,
            "description": description,
            "fixture": fixture,
            "simulated": True,
        })
        return proof_id

    def decision(self, step: int, decision_ref: str, *, subject: str, engine: str, decider: str,
                 version: str, recorded_at: str, inputs, confidence, threshold, route: str,
                 result: dict, requires_human: bool, human_validation: dict | None,
                 engine_record: dict, proposed_by: str | None = None) -> str:
        record_id = self._id(self.decisions, "JD", step)
        self.decisions.append({
            "decision_record_id": record_id,
            "step": step,
            "decision_ref": decision_ref,
            "subject": subject,
            "engine": engine,
            "decider": decider,
            "proposed_by": proposed_by,
            "version": version,
            "recorded_at": recorded_at,
            "inputs_sha256": fingerprint(inputs),
            "confidence": confidence,
            "threshold": threshold,
            "route": route,
            "result": result,
            "requires_human": requires_human,
            "human_validation": human_validation,
            "engine_record": engine_record,
        })
        return record_id

    def notification_records(self, step: int, plan) -> None:
        for record in (item.to_record() for item in plan.records):
            blocked = record["outcome"] == "blocked"
            self.decision(
                step, record["metadata"]["decision_id"], subject=record["parcel_id"],
                engine="r4t_notify", decider=record["decider"],
                version=f"{record['policy_version']} ; {record['templates_version']}",
                recorded_at=record["recorded_at"], inputs=record["inputs"], confidence=None,
                threshold=record["metadata"]["thresholds"],
                route="blocked" if blocked else "automatic",
                result={"outcome": record["outcome"], "reasons": record["reasons"],
                        "audience": record["audience"], "channel": record["channel"],
                        "message_id": record["message_id"]},
                requires_human=record["summary"]["requires_human"],
                human_validation=record["human_validation"], engine_record=record,
            )

    def message(self, step: int, message) -> str:
        reference = self._id(self.messages, "MS", step)
        self.messages.append({"message_ref": reference, "step": step, **message.to_dict()})
        return reference


TYPE_LABELS = {"road": "route", "weather": "météo", "vehicle": "véhicule",
               "warehouse": "entrepôt", "other": "autre"}
GRAVITY_LABELS = {"low": "faible", "medium": "moyenne", "high": "élevée", "unknown": "inconnue"}


class GoldenThread:
    """The eight steps of the golden thread, run on one trace through the real engines."""

    def __init__(self, trace: dict):
        self.trace = copy.deepcopy(trace)
        self.scenario = self.trace["scenario"]
        self.parcel = self.scenario["parcel"]
        self.vehicle = self.scenario["vehicle"]
        self.plan = self.scenario["tour_plan"]
        self.parcel_id = self.parcel["parcel_id"]
        self.positions = self.trace["telemetry"]
        self.answers = self.trace["model_answers"]
        self.rules_policy = contract_policy()
        self.notify_policy = notification_policy()
        self.ai_policy = decision_policy()
        self.dossier = Dossier()
        self.inbox = IncidentInbox()
        self.steps: list[dict] = []
        if not self.positions or any(item.get("simulated") is not True
                                     for item in self.positions):
            raise ScenarioError("Chaque position de la trace doit être marquée simulée.")

    def build(self) -> dict:
        for run in (self.pickup, self.tour, self.departure, self.incident, self.replanning,
                    self.notification, self.guard, self.delivery):
            run()
        for step in self.steps:
            number = step["step"]
            for key, items, field in (
                ("event_ids", self.dossier.events, "event_id"),
                ("proof_ids", self.dossier.proofs, "proof_id"),
                ("decision_ids", self.dossier.decisions, "decision_record_id"),
                ("message_ids", self.dossier.messages, "message_ref"),
                ("position_ids", self.positions, "position_id"),
            ):
                step[key] = [item[field] for item in items if item["step"] == number]
        result = {
            "schema": SCHEMA,
            "scenario": {
                **self.scenario["scenario"],
                "simulated": True,
                "clock": "figée (toutes les heures viennent de la trace)",
                "network": "aucun : ni nuage, ni base de données, ni appel de modèle",
                "scope": "Répétition au niveau des moteurs ; ce n'est pas encore le fil d'or de "
                         "bout en bout dans le démonstrateur (AC-028).",
                "forecast_rule": self.scenario["forecast_rule"],
            },
            "parcel": self.parcel_summary(),
            "versions": {
                "contract_rules": self.rules_policy.policy_version,
                "notifications": self.notify_policy.policy_version,
                "notification_templates": self.notify_policy.templates_version,
                "decision_policy": self.ai_policy["policy_version"],
                "decision_questions": self.ai_policy["question_version"],
                "decision_model": f"{self.ai_policy['model_version']} (réponses fictives "
                                  "rejouées)",
                "tour_assignment": f"{self.plan['assignment_version']} (pas l'optimiseur réel)",
                "replanning": f"{self.scenario['replanning']['version_label']} (pas "
                              "l'optimiseur réel)",
            },
            "steps": self.steps,
            "events": self.dossier.events,
            "proofs": self.dossier.proofs,
            "decisions": self.dossier.decisions,
            "messages": self.dossier.messages,
            "positions": self.positions,
            "control_tower": {
                "tour_id": self.plan["tour_id"],
                "risks_after_replanning": [{
                    "parcel_id": item.request.parcel_id,
                    "deadline": item.request.deadline.isoformat(),
                    "forecast": item.forecast_on.isoformat(),
                    "status": item.status,
                    "gap_working_days": item.gap_working_days,
                    "proposed_decision": item.proposed_decision,
                    "explanation": item.explanation,
                } for item in self.tower],
                "note": "Vue de la tour de contrôle : les autres colis ont leur propre dossier, "
                        "hors de ce scénario.",
            },
            "side_examples": {"address_outside_allowlist": self.side_example},
        }
        result["completeness"] = completeness(result, self.inbox)
        result["trace"] = {key: value for key, value in self.trace.items() if key != "telemetry"}
        return result

    def parcel_summary(self) -> dict:
        parcel, sender, recipient = self.parcel, self.parcel["sender"], self.parcel["recipient"]
        return {
            "parcel_id": self.parcel_id, "label": parcel["label"], "flow": parcel["flow"],
            "category": self.deadline.category, "service_code": self.deadline.service_code,
            "measured_cm": parcel["measured_cm"], "weight_kg": parcel["weight_kg"],
            "origin": self.warehouse(self.plan["origin"]),
            "destination": self.warehouse(self.plan["destination"]),
            "distance_km": parcel["distance_km"], "distance_source": parcel["distance_source"],
            "sender": {"role": "sender", "display": sender["display"],
                       "contact": mask_email(sender["email"])},
            "recipient": {"role": "recipient", "display": recipient["display"],
                          "contact": mask_email(recipient["email"])},
            "contract_deadline": self.deadline.deadline.isoformat(),
            "recipient_expected_date": self.expected.isoformat(),
            "recipient_expected_source": recipient["expected_date_source"],
            "initial_forecast": self.initial_forecast.isoformat(),
            "new_forecast": self.new_forecast.isoformat(),
            "delivered_on": self.presented_at.astimezone(PARIS).date().isoformat(),
            "relay_point": self.relay.public(),
        }

    def warehouse(self, code: str) -> str:
        return self.scenario["warehouses"][code]

    def model_version(self) -> str:
        policy = self.ai_policy
        return (f"{policy['model_version']} (réponse fictive enregistrée) ; questions "
                f"{policy['question_version']} ; politique {policy['policy_version']}")

    def step(self, number: int, key: str, title: str, **values) -> None:
        self.steps.append({"step": number, "key": key, "title": title, **values})

    def compute_deadline_for(self, parcel_id, pickup_at, measured, declared=None):
        return compute_deadline(DeadlineRequest(
            pickup_at=at(pickup_at), measured=Dimensions(*measured),
            declared=Dimensions(*declared) if declared else None,
            distance_km=self.parcel["distance_km"], pickup_country=self.parcel["pickup_country"],
            delivery_country=self.parcel["delivery_country"], parcel_id=parcel_id,
        ), self.rules_policy)

    def rule_decision(self, step: int, record: dict, *, result: dict) -> str:
        return self.dossier.decision(
            step, record["decision_id"], subject=record["inputs"]["parcel_id"],
            engine=record["rule"], decider=record["decider"], version=record["policy_version"],
            recorded_at=self.dossier.events[-1]["when"]["recorded_time"],
            inputs=record["inputs"], confidence=record["confidence"],
            threshold=record["thresholds"],
            route="human_validates" if record["requires_human"] else "automatic",
            result=result, requires_human=record["requires_human"],
            human_validation=record["human_validation"], engine_record=record,
        )

    def replay_decision_service(self, answers: dict) -> tuple[DecisionService, ReplayTransport]:
        transport = ReplayTransport(self.answers["model"], answers)
        return DecisionService(transport, REPLAY_SETTINGS, self.ai_policy), transport

    def pickup(self) -> None:
        """1. Pickup at Tours (FR-001, NFR-011) and contractual deadline (DEC-001, FR-003)."""
        parcel, pickup = self.parcel, self.scenario["pickup"]
        self.deadline = self.compute_deadline_for(
            self.parcel_id, pickup["event_time"], parcel["measured_cm"], parcel["declared_cm"],
        )
        if not self.deadline.computed:
            raise ScenarioError("La date limite du colis de Léa n'est pas calculable.")
        self.expected = date.fromisoformat(parcel["recipient"]["expected_date"])
        scan = {"label": parcel["label"], "parcel_id": self.parcel_id,
                "measured_cm": parcel["measured_cm"], "weight_kg": parcel["weight_kg"],
                "event_time": pickup["event_time"], "source": pickup["source"]}
        event = self.dossier.event(
            1, "parcel.picked_up", event_time=pickup["event_time"],
            recorded_time=pickup["recorded_time"], where=pickup["location"],
            biz_step="prise_en_charge", disposition="sous_garde", source=pickup["source"],
            actor_role=pickup["actor_role"], what={"parcel_id": self.parcel_id},
            details={"label": parcel["label"], "measured_cm": parcel["measured_cm"],
                     "weight_kg": parcel["weight_kg"], "distance_km": parcel["distance_km"],
                     "distance_source": parcel["distance_source"], "flow": parcel["flow"]},
        )
        proof = self.dossier.proof(
            1, "scan_etiquette_et_mesure", about=event, sha256=fingerprint(scan),
            captured_at=pickup["recorded_time"],
            description="Empreinte du scan de l'étiquette et de la mesure du colis.",
        )
        deadline = self.deadline
        self.rule_decision(1, deadline.to_record(), result={
            "category": deadline.category, "service_code": deadline.service_code,
            "working_days": deadline.working_days,
            "deemed_pickup_date": deadline.deemed_pickup_date.isoformat(),
            "deadline": deadline.deadline.isoformat(),
        })
        self.step(
            1, "pickup", "Prise en charge à Tours", at=pickup["event_time"],
            actor_role=pickup["actor_role"],
            decision=f"DEC-001 : gros colis ({fr_number(float(deadline.cumulative_cm), 0)} cm), "
                     f"{deadline.working_days} jours ouvrés, date limite "
                     f"{fr_day(deadline.deadline)} ; Léa attend le {fr_day(self.expected)}",
            version=f"règle {self.rules_policy.policy_version}", proof=proof,
            requirements=["FR-001", "FR-003", "NFR-011", "DEC-001"],
            shows="Événement de prise en charge à deux horodatages (heure de l'événement, heure "
                  "d'enregistrement) ; date limite contractuelle calculée par le moteur, comme "
                  "AC-005 : début janvier, alors que Léa attend le 24 décembre.",
        )

    def tour(self) -> None:
        """2. Tour planned (DEC-003), proposed then validated by the depot supervisor (FR-006)."""
        plan, vehicle = self.plan, self.vehicle
        self.deadlines = {self.parcel_id: self.deadline}
        self.candidates = [{"parcel_id": self.parcel_id, "measured_cm": self.parcel["measured_cm"],
                            "weight_kg": self.parcel["weight_kg"],
                            "deadline": self.deadline.deadline.isoformat()}]
        for item in self.scenario["companions"]:
            result = self.compute_deadline_for(item["parcel_id"], item["pickup_at"],
                                               item["measured_cm"])
            self.deadlines[item["parcel_id"]] = result
            self.candidates.append({"parcel_id": item["parcel_id"],
                                    "measured_cm": item["measured_cm"],
                                    "weight_kg": item["weight_kg"],
                                    "deadline": result.deadline.isoformat()})
        assignment = assign_tour(self.candidates, vehicle)
        self.assigned_ids = [line["parcel_id"] for line in assignment["assigned"]]
        if self.parcel_id not in self.assigned_ids or not assignment["feasible"]:
            raise ScenarioError("La tournée planifiée ne transporte pas le colis de Léa.")
        self.initial_forecast = next_working_day(at(plan["planned_arrival"]))
        manifest = {"tour_id": plan["tour_id"], "vehicle": vehicle,
                    "service_date": plan["service_date"], "departure": plan["departure"],
                    "planned_arrival": plan["planned_arrival"], "assignment": assignment,
                    "forecast_date": self.initial_forecast.isoformat()}
        where = self.warehouse(plan["origin"])
        proposed = self.dossier.event(
            2, "tour.proposed", event_time=plan["proposed_at"],
            recorded_time=plan["proposed_recorded_at"], where=where, biz_step="planification",
            disposition="proposee", source=plan["assignment_version"],
            actor_role="planification des tournées (affectation de démonstration)",
            what={"tour_id": plan["tour_id"], "parcel_ids": self.assigned_ids},
            details={"note": plan["assignment_note"]},
        )
        validated = self.dossier.event(
            2, "tour.validated", event_time=plan["validated_at"],
            recorded_time=plan["validated_recorded_at"], where=where, biz_step="planification",
            disposition="validee", source="console du superviseur (simulée)",
            actor_role=plan["validator_role"], what={"tour_id": plan["tour_id"]},
            details={"validates": proposed, "forecast_date": self.initial_forecast.isoformat()},
        )
        proof = self.dossier.proof(
            2, "manifeste_de_tournee", about=validated, sha256=fingerprint(manifest),
            captured_at=plan["validated_recorded_at"],
            description="Empreinte du manifeste validé : véhicule, colis affectés, charge.",
        )
        self.dossier.decision(
            2, "DEC-003", subject=plan["tour_id"], engine="tools/scenario_lea.py:assign_tour",
            decider="rule", proposed_by=plan["assignment_note"],
            version=plan["assignment_version"], recorded_at=plan["validated_recorded_at"],
            inputs=self.candidates, confidence=None,
            threshold={"payload_kg": vehicle["payload_kg"], "volume_m3": vehicle["volume_m3"],
                       "source": vehicle["source"]},
            route="human_validates", result=manifest, requires_human=True,
            human_validation={"approved": True, "role": plan["validator_role"],
                              "at": plan["validated_at"], "on": proposed},
            engine_record={"tour_id": plan["tour_id"], **assignment},
        )
        flagged = ", ".join(line["parcel_id"] for line in assignment["flagged"]) or "aucun"
        self.step(
            2, "tour_planned", "Tournée planifiée et validée", at=plan["validated_at"],
            actor_role=plan["validator_role"],
            decision=f"DEC-003 : navette faisable ({fr_number(assignment['load_kg'], 0)} kg et "
                     f"{fr_number(assignment['load_m3'], 3)} m³, pour 1 040 kg et 3,65 m³), "
                     f"validée ; signalé au superviseur : {flagged} ; date prévue "
                     f"{fr_day(self.initial_forecast)}",
            version=f"affectation {plan['assignment_version']} (pas l'optimiseur réel)",
            proof=proof, requirements=["FR-006", "DEC-003"],
            shows="Capacité du Renault Master vérifiée (1 040 kg, 3,65 m³), comme AC-022 : "
                  "chaque colis dans une seule tournée, un colis trop lourd signalé au lieu "
                  "d'être affecté ; proposition validée par le superviseur.",
        )

    def departure(self) -> None:
        """3. Departure and simulated positions (FR-028), without any driver identity."""
        plan = self.plan
        event = self.dossier.event(
            3, "tour.departed", event_time=plan["departure"],
            recorded_time=plan["departure_recorded"], where=self.warehouse(plan["origin"]),
            biz_step="depart", disposition="en_transit",
            source="simulateur de flotte (positions simulées)", actor_role="navette (véhicule)",
            what={"tour_id": plan["tour_id"], "vehicle_id": self.vehicle["vehicle_id"],
                  "parcel_ids": self.assigned_ids},
        )
        outbound = [item for item in self.positions if item["step"] == 3]
        proof = self.dossier.proof(
            3, "trace_positions_simulees", about=event, sha256=fingerprint(outbound),
            captured_at=outbound[-1]["occurred_at"],
            description=f"Empreinte des {len(outbound)} positions simulées de l'aller.",
        )
        cadence = self.scenario["telemetry"]["replay_seconds_per_position"]
        self.step(
            3, "positions", "Départ et positions simulées", at=plan["departure"],
            actor_role="simulateur de flotte",
            decision=f"aucune décision : {len(outbound)} positions marquées simulées, une toutes "
                     f"les {cadence} s au rejeu",
            version="simulateur du scénario (polyligne fixe)", proof=proof,
            requirements=["FR-028", "AC-033", "NFR-007"],
            shows="Positions marquées « simulées », sans nom de chauffeur ; la tournée complète "
                  "se rejoue à l'identique depuis la trace.",
        )

    def incident(self) -> None:
        """4. Incident from the coaches' API (FR-010), ingested once (FR-005), DEC-004."""
        info, api = self.scenario["incident"], self.trace["incident_api"]
        for delivery in api["deliveries"]:
            self.inbox.ingest(delivery["body"], delivery["polled_at"])
        if len(self.inbox.stored) != 1:
            raise ScenarioError("Le scénario attend un seul imprévu.")
        stored = next(iter(self.inbox.stored.values()))
        payload = self.incident_payload = stored["payload"]
        received = self.dossier.event(
            4, "incident.received", event_time=payload["date"],
            recorded_time=stored["received_at"], where="API d'imprévus des coachs",
            biz_step="reception_imprevu", disposition="enregistre", source=api["source"],
            actor_role="collecteur d'imprévus (service)", what={"incident_id": payload["id"]},
            details={"name": payload["name"], "description": payload["description"],
                     "ingestion_log": self.inbox.log},
        )
        proof = self.dossier.proof(
            4, "charge_utile_api", about=received, sha256=stored["payload_sha256"],
            captured_at=stored["received_at"],
            description="Empreinte de l'événement reçu de l'API, enregistré une seule fois.",
            fixture=True,
        )
        answers = self.answers["incident_qualification"]["answers"]
        service, transport = self.replay_decision_service(answers)
        qualified = service.qualify_incident(payload["description"], self.scenario["warehouses"])
        # DecisionService draws a random uuid4; a stable identifier keeps the replay identical.
        qualified["decision_id"] = "rejeu-" + fingerprint(
            {"decision": "DEC-004", "incident": payload["id"], "answers": answers})[:24]
        if qualified.get("zone") != self.plan["destination"]:
            raise ScenarioError("L'imprévu qualifié ne touche pas la tournée de Léa.")
        route = qualified["route"]
        self.dossier.event(
            4, "incident.qualified", event_time=info["qualified_at"],
            recorded_time=info["qualified_at"], where="tour de contrôle",
            biz_step="qualification", disposition="proposee", source="r4t_ai.decisions (rejeu)",
            actor_role="agent de qualification (modèle de décision, réponse enregistrée)",
            what={"incident_id": payload["id"]},
            details={"type": qualified["type"], "gravity": qualified["gravity"],
                     "zone": qualified["zone"], "confidence": qualified["confidence"],
                     "route": route},
        )
        human = None
        if route != "automatic":
            validation = self.dossier.event(
                4, "incident.qualification_validated", event_time=info["validated_at"],
                recorded_time=info["validated_recorded_at"], where="tour de contrôle",
                biz_step="qualification", disposition="validee",
                source="console de la tour de contrôle (simulée)",
                actor_role=info["validator_role"], what={"incident_id": payload["id"]},
            )
            human = {"approved": True, "role": info["validator_role"],
                     "at": info["validated_at"], "on": validation, "mode": route}
        self.dossier.proof(
            4, "reponse_modele_fixture", about=received, sha256=fingerprint(answers),
            captured_at=info["qualified_at"],
            description="Empreinte de la réponse de modèle fictive rejouée (fixture, aucun "
                        "appel).",
            fixture=True,
        )
        self.dossier.decision(
            4, "DEC-004", subject=payload["id"], engine="r4t_ai.decisions.qualify_incident",
            decider="model", version=self.model_version(), recorded_at=info["qualified_at"],
            inputs={"text": payload["description"]}, confidence=qualified["confidence"],
            threshold=qualified["thresholds"], route=route,
            result={"type": qualified["type"], "gravity": qualified["gravity"],
                    "zone": qualified["zone"], "affected_tours": [self.plan["tour_id"]],
                    "affected_parcels": self.assigned_ids, "model_call": "aucun (fixture rejouée)",
                    "transport_requests": transport.requests},
            requires_human=qualified["requires_human"], human_validation=human,
            engine_record=qualified,
        )
        log = self.inbox.log
        duplicates = sum(entry["outcome"] == "duplicate_ignored" for entry in log)
        thresholds = self.ai_policy["thresholds"]
        self.step(
            4, "incident", "Imprévu reçu et qualifié", at=payload["date"],
            actor_role=info["validator_role"] if human else "agent de qualification",
            decision=f"DEC-004 : {TYPE_LABELS[qualified['type']]}, gravité "
                     f"{GRAVITY_LABELS[qualified['gravity']]}, zone {qualified['zone']} "
                     f"({self.warehouse(qualified['zone'])}) ; confiance "
                     f"{fr_number(qualified['confidence'])} : {ROUTE_LABELS[route]} ; reçu "
                     f"{len(log)} fois, enregistré une fois",
            version=f"{self.ai_policy['model_version']}, réponse fictive ; seuils "
                    f"{fr_number(thresholds['automatic'])} et "
                    f"{fr_number(thresholds['human_validates'])}",
            proof=proof, requirements=["FR-010", "FR-005", "FR-011", "DEC-004"],
            shows=f"Le même événement reçu {len(log)} fois n'est enregistré qu'une fois "
                  f"({duplicates} doublon ignoré), comme AC-007 ; la probabilité enregistrée "
                  "passe par les seuils réels de DEC-004 (0,85 et 0,60).",
        )

    def replanning(self) -> None:
        """5. Replanning (DEC-005) approved on one version (FR-012); deadline risk (FR-013)."""
        replanning, plan = self.scenario["replanning"], self.plan
        approved = [item for item in replanning["proposals"] if item["decision"]["approved"]]
        if len(approved) != 1:
            raise ScenarioError("Une seule version de la replanification doit être approuvée.")
        approved = approved[0]
        self.applied_at = at(replanning["applied_at"])
        if not at(approved["decision"]["decided_at"]) <= self.applied_at:
            raise ScenarioError("La replanification ne peut pas s'appliquer avant sa validation.")
        digests = {}
        for proposal in replanning["proposals"]:
            digests[proposal["version"]] = self.proposal_decision(proposal)
        self.approved = approved
        self.approved_digest = digests[approved["version"]]
        self.new_forecast = next_working_day(at(approved["arrival_at_destination"]))
        new_tour = assign_tour([item for item in self.candidates
                                if item["parcel_id"] in self.assigned_ids], self.vehicle)
        applied = self.dossier.event(
            5, "replanning.applied", event_time=replanning["applied_at"],
            recorded_time=replanning["applied_at"], where="tour de contrôle",
            biz_step="replanification", disposition="appliquee",
            source="service de tournées (simulé)", actor_role="service de tournées",
            what={"tour_id": plan["tour_id"], "new_tour_id": approved["new_tour_id"],
                  "parcel_ids": self.assigned_ids},
            details={"proposal_version": approved["version"],
                     "proposal_sha256": self.approved_digest,
                     "previous_forecast": self.initial_forecast.isoformat(),
                     "new_forecast": self.new_forecast.isoformat(),
                     "new_tour_capacity": {key: new_tour[key]
                                           for key in ("load_kg", "load_m3", "feasible")}},
        )
        sender_kind = self.parcel["sender"]["kind"]
        recipient_kind = self.parcel["recipient"]["kind"]
        risk = assess_deadline_risk(RiskRequest.from_deadline(
            self.deadline, self.new_forecast, sender_kind=sender_kind,
            recipient_kind=recipient_kind,
        ), self.rules_policy)
        risk_record = risk.to_record()
        self.rule_decision(5, risk_record, result={
            "status": risk.status, "gap_working_days": risk.gap_working_days,
            "proposed_decision": risk.proposed_decision,
            "deadline": self.deadline.deadline.isoformat(),
            "forecast": self.new_forecast.isoformat(),
        })
        companions = {item["parcel_id"]: item for item in self.scenario["companions"]}
        self.tower = assess_deadline_risks([
            RiskRequest.from_deadline(self.deadline, self.new_forecast, sender_kind=sender_kind,
                                      recipient_kind=recipient_kind)
        ] + [
            RiskRequest.from_deadline(
                self.deadlines[pid], self.new_forecast,
                sender_kind=companions[pid]["sender_kind"],
                recipient_kind=companions[pid]["recipient_kind"],
                client_parcels_last_12_months=companions[pid].get(
                    "client_parcels_last_12_months"),
            ) for pid in self.assigned_ids if pid != self.parcel_id
        ], self.rules_policy)
        secured = replanning["secured_at_fallback"]
        self.dossier.event(
            5, "parcel.secured_at_warehouse", event_time=secured["event_time"],
            recorded_time=secured["recorded_time"], where=secured["location"],
            biz_step="mise_a_l_abri", disposition="en_attente_de_navette",
            source="scan d'entrée au quai (simulé)",
            actor_role="agent de quai, entrepôt de Bourges",
            what={"parcel_ids": self.assigned_ids, "tour_id": plan["tour_id"]},
        )
        fallback = [item for item in self.positions if item["step"] == 5]
        proof = self.dossier.proof(
            5, "proposition_approuvee", about=applied, sha256=self.approved_digest,
            captured_at=approved["decision"]["decided_at"],
            description=f"Empreinte de la version {approved['version']} approuvée, la seule "
                        "appliquée.",
        )
        self.dossier.proof(
            5, "trace_positions_simulees", about=applied, sha256=fingerprint(fallback),
            captured_at=fallback[-1]["occurred_at"] if fallback else replanning["applied_at"],
            description=f"Empreinte des {len(fallback)} positions simulées du repli.",
        )
        refused = [str(item["version"]) for item in replanning["proposals"]
                   if not item["decision"]["approved"]]
        at_risk = sum(item.status == "at_risk" for item in self.tower)
        margin = -risk.gap_working_days
        self.step(
            5, "replanning", "Replanification approuvée",
            at=approved["decision"]["decided_at"], actor_role=replanning["decider_role"],
            decision=f"DEC-005 : version {', '.join(refused) or 'aucune'} refusée, version "
                     f"{approved['version']} approuvée ; nouvelle date "
                     f"{fr_day(self.new_forecast)} ; FR-013 : "
                     f"{risk_record['outcome']['status_label']}, {margin} jours ouvrés de marge",
            version=f"proposition {replanning['version_label']} (pas l'optimiseur réel) ; "
                    f"règle {self.rules_policy.policy_version}",
            proof=proof, requirements=["FR-012", "FR-013", "DEC-005"],
            shows="La replanification n'est appliquée qu'après l'approbation d'une version "
                  "précise (empreinte) ; la date prévisionnelle est comparée à la date limite, "
                  f"comme AC-024 : {at_risk} colis de la tournée à risque, avec l'écart en jours "
                  "ouvrés et la décision proposée.",
        )

    def proposal_decision(self, proposal: dict) -> str:
        """One human decision of DEC-005 on one proposal version; returns its digest."""
        replanning, plan = self.scenario["replanning"], self.plan
        content = {key: value for key, value in proposal.items() if key != "decision"}
        content["forecast_date"] = next_working_day(
            at(proposal["arrival_at_destination"])).isoformat()
        digest = fingerprint(content)
        what = {"tour_id": plan["tour_id"], "proposal_version": proposal["version"]}
        offered = self.dossier.event(
            5, "replanning.proposed", event_time=proposal["proposed_at"],
            recorded_time=proposal["proposed_at"], where="tour de contrôle",
            biz_step="replanification", disposition="proposee", source=replanning["proposed_by"],
            actor_role="optimiseur de démonstration et agent qui explique", what=what,
            details={**content, "proposal_sha256": digest},
        )
        decided = proposal["decision"]
        decision_event = self.dossier.event(
            5, "replanning.approved" if decided["approved"] else "replanning.refused",
            event_time=decided["decided_at"], recorded_time=decided["decided_at"],
            where="tour de contrôle", biz_step="replanification",
            disposition="approuvee" if decided["approved"] else "refusee",
            source="console de la tour de contrôle (simulée)",
            actor_role=replanning["decider_role"], what=what,
            details={"comment": decided["comment"], "proposal_sha256": digest},
        )
        self.dossier.decision(
            5, "DEC-005", subject=plan["tour_id"], engine="validation humaine (console simulée)",
            decider="human", proposed_by=replanning["proposed_by"],
            version=replanning["version_label"], recorded_at=decided["decided_at"],
            inputs={**content, "incident_id": self.incident_payload["id"]}, confidence=None,
            threshold="validation humaine obligatoire (DEC-005)", route="human_validates",
            result={"approved": decided["approved"], "proposal_version": proposal["version"],
                    "proposal_sha256": digest, "forecast_date": content["forecast_date"],
                    "comment": decided["comment"]},
            requires_human=True,
            human_validation={"approved": decided["approved"],
                              "role": replanning["decider_role"], "at": decided["decided_at"],
                              "on": offered, "proposal_version": proposal["version"],
                              "proposal_sha256": digest},
            engine_record={"proposal": content, "decision": decided, "event": decision_event},
        )
        return digest

    def notification(self) -> None:
        """6. Simulated notification (DEC-011, FR-016) and recipient's choice (DEC-010)."""
        notification, replanning = self.scenario["notification"], self.scenario["replanning"]
        policy, new_forecast = self.notify_policy, self.new_forecast
        lea = Party("recipient", email=self.parcel["recipient"]["email"])
        jeanne = Party("sender", email=self.parcel["sender"]["email"])
        notified_at = at(notification["notified_at"])
        change = ForecastChange(
            parcel_id=self.parcel_id, event_id=f"route-approved-{self.approved_digest[:16]}",
            new_date=new_forecast, previous_date=self.initial_forecast,
            occurred_at=self.applied_at, reason=notification["reason"],
            incident_id=self.incident_payload["id"],
            decision_ref=f"replanification-v{self.approved['version']}-"
                         f"{self.approved_digest[:12]}",
            validated_by=replanning["decider_role"],
        )

        def after_new_forecast(after: date, count: int):
            # No alternative date before the parcel can physically be in Lyon.
            return working_day_candidates(max(after, new_forecast), count)

        channel = SimulatedChannel(policy)
        plan = plan_forecast_change(
            change, recipient=lea, sender=jeanne, now=notified_at, policy=policy,
            candidate_dates=after_new_forecast, warehouse=notification["relay_city"],
        )
        deliveries = channel.deliver_plan(plan)
        redelivered = channel.deliver_plan(plan)
        if plan.offer is None or not deliveries:
            raise ScenarioError("Léa doit recevoir sa nouvelle date et des options.")
        self.dossier.notification_records(6, plan)
        sent = [self.dossier.message(6, message) for message in plan.messages]
        notified = self.dossier.event(
            6, "notification.sent", event_time=notification["notified_at"],
            recorded_time=notification["notified_at"], where="canal simulé",
            biz_step="information_des_parties", disposition="simule",
            source="r4t_notify.SimulatedChannel (aucun envoi réel)",
            actor_role="service de notification (règle)", what={"parcel_id": self.parcel_id},
            details={"message_refs": sent, "offer_id": plan.offer.offer_id,
                     "redelivery_duplicates": sum(item.duplicate for item in redelivered)},
        )
        proof = self.dossier.proof(
            6, "boite_simulee", about=notified,
            sha256=fingerprint([message.to_dict() for message in plan.messages]),
            captured_at=notification["notified_at"],
            description="Empreinte des messages simulés (adresses masquées, aucun envoi réel).",
        )
        choice = notification["choice"]
        result, choice_plan = handle_choice(
            plan.offer, choice["option_id"], recipient=lea, sender=jeanne,
            now=at(choice["chosen_at"]), policy=policy,
        )
        if not result.accepted:
            raise ScenarioError(f"Choix de Léa refusé : {result.code}")
        channel.deliver_plan(choice_plan)
        self.dossier.notification_records(6, choice_plan)
        confirmations = [self.dossier.message(6, message) for message in choice_plan.messages]
        self.relay = policy.relay_point(result.option.relay_point_id)
        chosen = self.dossier.event(
            6, "recipient.choice_recorded", event_time=choice["chosen_at"],
            recorded_time=choice["recorded_time"], where="page de suivi simulée",
            biz_step="choix_du_destinataire", disposition="choix_enregistre",
            source=choice["channel_note"], actor_role="destinataire (Léa, personnage fictif)",
            what={"parcel_id": self.parcel_id},
            details={"offer_id": plan.offer.offer_id, "option_id": choice["option_id"],
                     "relay_point": self.relay.public(), "message_refs": confirmations},
        )
        self.dossier.proof(
            6, "choix_trace", about=chosen, sha256=fingerprint(result.record.to_record()),
            captured_at=choice["recorded_time"],
            description="Empreinte de l'enregistrement du choix (DEC-010).",
        )
        side = self.scenario["side_example"]
        side_plan = plan_forecast_change(
            ForecastChange(parcel_id=side["parcel_id"], event_id=change.event_id,
                           new_date=new_forecast, previous_date=self.initial_forecast,
                           occurred_at=self.applied_at, reason=change.reason,
                           incident_id=change.incident_id, decision_ref=change.decision_ref,
                           validated_by=change.validated_by),
            recipient=Party("recipient", email=side["recipient_email"]), now=notified_at,
            policy=policy,
        )
        channel.deliver_plan(side_plan)
        self.side_example = {
            "parcel_id": side["parcel_id"], "purpose": side["purpose"],
            "note": side["recipient_email_note"], "messages": len(side_plan.messages),
            "decisions": [record.to_record() for record in side_plan.records],
        }
        self.step(
            6, "notification", "Léa prévenue, elle choisit un point relais",
            at=notification["notified_at"],
            actor_role="service de notification (règle), puis Léa",
            decision=f"DEC-011 : {len(plan.messages)} messages simulés (Léa, Jeanne) ; DEC-010 : "
                     f"{len(plan.offer.options)} options, Léa choisit « {self.relay.name} » ; "
                     f"adresse hors liste blanche : {len(side_plan.messages)} message",
            version=f"{policy.policy_version} ; {policy.templates_version}", proof=proof,
            requirements=["FR-016", "FR-009", "FR-022", "AC-009", "AC-019", "AC-023", "NFR-006",
                          "DEC-010", "DEC-011"],
            shows="Nouvelle date et options par le canal simulé vers lea@example.invalid, avec "
                  "l'imprévu, la décision et son décideur dans le dossier (partie notification "
                  "d'AC-009) ; choix du point relais tracé (comme AC-023) ; une adresse hors "
                  "liste blanche est bloquée (AC-019).",
        )

    def guard(self) -> None:
        """7. Support reply promising a refund, blocked by the guard (DEC-007, FR-018)."""
        support = self.answers["support_reply"]
        incoming, draft = support["customer_message"], support["draft"]
        self.dossier.event(
            7, "support.message_received", event_time=incoming["received_at"],
            recorded_time=incoming["recorded_time"], where="boîte du support (simulée)",
            biz_step="support", disposition="a_traiter", source="message fictif (fixture)",
            actor_role=incoming["from_role"], what={"parcel_id": self.parcel_id},
            details={"text": incoming["text"]},
        )
        evidence = {
            "customer_message": incoming["text"],
            "dossier": {"parcel_id": self.parcel_id, "status": "in_transit",
                        "forecast_date": self.new_forecast.isoformat(),
                        "contract_deadline": self.deadline.deadline.isoformat()},
        }
        service, _ = self.replay_decision_service(support["answers"])
        guard = service.guard_reply(draft["text"], evidence)
        guard["decision_id"] = "rejeu-" + fingerprint(
            {"decision": "DEC-007", "draft": draft["text"], "answers": support["answers"]})[:24]
        verdict = self.dossier.event(
            7, "support.reply_blocked" if guard["blocked"] else "support.reply_allowed",
            event_time=support["evaluated_at"], recorded_time=support["evaluated_at"],
            where="support", biz_step="garde_avant_envoi",
            disposition="revue_humaine" if guard["blocked"] else "autorise",
            source="r4t_ai.decisions.guard_reply (rejeu)", actor_role="garde DEC-007",
            what={"parcel_id": self.parcel_id},
            details={"draft_origin": draft["origin"], "sent": False},
        )
        proof = self.dossier.proof(
            7, "resultat_de_garde", about=verdict, sha256=fingerprint(guard),
            captured_at=support["evaluated_at"],
            description="Empreinte du résultat de la garde ; le brouillon n'est jamais envoyé.",
        )
        threshold = self.ai_policy["thresholds"]["guard_block"]
        self.dossier.decision(
            7, "DEC-007", subject=self.parcel_id, engine="r4t_ai.decisions.guard_reply",
            decider="model", version=self.model_version(), recorded_at=support["evaluated_at"],
            inputs={"draft": draft["text"], "evidence": evidence},
            confidence=guard["confidence"], threshold={"guard_block": threshold},
            route=guard["route"],
            result={"blocked": guard["blocked"], "allowed": guard["allowed"],
                    "reasons": guard["reasons"], "risks": guard["risks"], "sent": False,
                    "draft": draft["text"], "model_call": "aucun (fixture rejouée)"},
            requires_human=guard["requires_human"], human_validation=None, engine_record=guard,
        )
        self.step(
            7, "guard", "Promesse de remboursement bloquée", at=support["evaluated_at"],
            actor_role="agent du support (brouillon), garde DEC-007",
            decision=f"DEC-007 : brouillon promettant un remboursement "
                     f"{'bloqué' if guard['blocked'] else 'autorisé'} "
                     f"({fr_number(guard['risks'].get('refund_promise', 0.0))} pour un seuil de "
                     f"{fr_number(threshold)}) : "
                     f"{ROUTE_LABELS.get(guard['route'], guard['route'])}, rien n'est envoyé",
            version=f"{self.ai_policy['model_version']}, réponse fictive ; seuil de la garde "
                    f"{fr_number(threshold)}",
            proof=proof, requirements=["FR-018", "DEC-007"],
            shows="L'IA sait dire non : dès 0,30, le brouillon qui promet un remboursement part "
                  "en revue humaine, comme AC-012 ; la réponse du modèle est une fixture rejouée.",
        )

    def delivery(self) -> None:
        """8. New shuttle, delivery at the chosen relay point, dossier sealed (FR-022)."""
        delivery, relay, parcel_id = self.scenario["delivery"], self.relay, self.parcel_id
        new_tour_id = self.approved["new_tour_id"]
        shuttle = self.dossier.event(
            8, "tour.departed", event_time=delivery["departure"]["event_time"],
            recorded_time=delivery["departure"]["recorded_time"],
            where=delivery["departure"]["location"], biz_step="depart",
            disposition="en_transit", source="simulateur de flotte (positions simulées)",
            actor_role="navette (véhicule)",
            what={"tour_id": new_tour_id, "vehicle_id": self.vehicle["vehicle_id"],
                  "parcel_ids": self.assigned_ids},
        )
        final_leg = [item for item in self.positions if item["step"] == 8]
        self.dossier.proof(
            8, "trace_positions_simulees", about=shuttle, sha256=fingerprint(final_leg),
            captured_at=final_leg[-1]["occurred_at"],
            description=f"Empreinte des {len(final_leg)} positions simulées de la nouvelle "
                        "navette.",
        )
        self.dossier.event(
            8, "parcel.arrived_at_warehouse", event_time=delivery["arrival"]["event_time"],
            recorded_time=delivery["arrival"]["recorded_time"],
            where=delivery["arrival"]["location"], biz_step="arrivee", disposition="au_depot",
            source="scan d'arrivée au quai (simulé)", actor_role="agent de quai, entrepôt de Lyon",
            what={"parcel_ids": self.assigned_ids, "tour_id": new_tour_id},
        )
        handover = delivery["relay_handover"]
        handed = self.dossier.event(
            8, "parcel.handed_to_relay_point", event_time=handover["event_time"],
            recorded_time=handover["recorded_time"], where=relay.name, biz_step="livraison",
            disposition="en_point_relais", source="application du livreur (simulée)",
            actor_role=handover["actor_role"], what={"parcel_id": parcel_id},
            details={"relay_point_id": relay.id, "first_presentation": True},
        )
        photo = self.trace["photo"]
        proof = self.dossier.proof(
            8, "photo", about=handed, sha256=photo["sha256"], captured_at=handover["recorded_time"],
            description=f"Empreinte de la photo fictive de remise ({photo['file']}).",
            fixture=True,
        )
        collection = delivery["collection"]
        collected = self.dossier.event(
            8, "parcel.collected_by_recipient", event_time=collection["event_time"],
            recorded_time=collection["recorded_time"], where=relay.name, biz_step="remise",
            disposition="livre", source="terminal du point relais (simulé)",
            actor_role=collection["actor_role"], what={"parcel_id": parcel_id},
        )
        self.dossier.proof(
            8, "signature_fictive", about=collected,
            sha256=fingerprint({"signature": "fictive", "parcel_id": parcel_id,
                                "relay_point_id": relay.id, "at": collection["event_time"]}),
            captured_at=collection["recorded_time"],
            description="Empreinte d'une signature fictive (aucune signature réelle).",
        )
        self.presented_at = at(handover["event_time"])
        presented_on = self.presented_at.astimezone(PARIS).date()
        deadline = self.deadline.deadline
        status = sla_status(deadline, self.presented_at, policy=self.rules_policy)
        self.rule_decision(8, {
            "rule": "r4t_rules.sla_status", "decision_id": "DEC-001", "decider": "rule",
            "policy_version": self.rules_policy.policy_version,
            "inputs": {"parcel_id": parcel_id, "deadline": deadline.isoformat(),
                       "first_presentation": iso(self.presented_at)},
            "thresholds": {"timezone": self.rules_policy.calendar.timezone_name},
            "outcome": {"sla_status": status}, "requires_human": False, "confidence": None,
            "human_validation": None,
        }, result={"sla_status": status, "presented_on": presented_on.isoformat(),
                   "deadline": deadline.isoformat(),
                   "before_recipient_expectation": presented_on <= self.expected})
        seal = fingerprint({"events": self.dossier.events, "proofs": self.dossier.proofs,
                            "decisions": self.dossier.decisions,
                            "messages": self.dossier.messages, "positions": self.positions})
        closed = self.dossier.event(
            8, "dossier.closed", event_time=delivery["closed_at"],
            recorded_time=delivery["closed_at"], where="dossier de preuve", biz_step="cloture",
            disposition="clos", source="tools/scenario_lea.py",
            actor_role="service du dossier de preuve", what={"parcel_id": parcel_id},
            details={"seal_sha256": seal},
        )
        self.dossier.proof(
            8, "sceau_du_dossier", about=closed, sha256=seal, captured_at=delivery["closed_at"],
            description="Empreinte de tout le dossier avant clôture (événements, preuves, "
                        "décisions, messages, positions).",
        )
        self.step(
            8, "delivery", "Remise en point relais, dossier clos", at=handover["event_time"],
            actor_role=handover["actor_role"],
            decision=f"DEC-001 : SLA {'respecté' if status == 'met' else status} (présenté le "
                     f"{fr_day(presented_on)}, "
                     f"{'avant' if presented_on <= self.expected else 'après'} la date "
                     "attendue par Léa) ; dossier clos et scellé",
            version=f"règle {self.rules_policy.policy_version}", proof=proof,
            requirements=["FR-008", "FR-022", "FR-003"],
            shows="Remise prouvée (photo et signature fictives), délai contractuel respecté, "
                  "dossier scellé : chaque étape a sa preuve.",
        )


def build_dossier(trace: dict) -> dict:
    """Run the golden thread on the given trace and return the complete evidence file."""
    return GoldenThread(trace).build()


def completeness(dossier: dict, inbox: IncidentInbox) -> dict:
    """Golden-thread checks computed on the dossier itself (each one must hold)."""
    steps = dossier["steps"]
    decisions = {item["decision_record_id"]: item for item in dossier["decisions"]}
    messages = dossier["messages"]
    events = dossier["events"]
    approvals = [item for item in dossier["decisions"] if item["decision_ref"] == "DEC-005"
                 and item["result"]["approved"]]
    applied = next(item for item in events if item["type"] == "replanning.applied")
    first_message = min(at(item["created_at"]) for item in messages)
    tokens = {dossier["control_tower"]["tour_id"], dossier["positions"][0]["vehicle_id"],
              "chauffeur", "conducteur", " km"}
    tokens |= {item["tour_id"] for item in dossier["positions"]}
    guard = next(item for item in dossier["decisions"] if item["decision_ref"] == "DEC-007")
    checks = [
        ("Chaque étape a au moins une preuve", all(step["proof_ids"] for step in steps)),
        ("Chaque étape qui décide a son entrée au journal des décisions (NFR-008)", all(
            step["decision_ids"] for step in steps if step["key"] != "positions")),
        ("Chaque décision indique décideur, version, confiance, seuil et résultat", all(
            {"decider", "version", "confidence", "threshold", "result"} <= set(item)
            and item["decider"] and item["version"] for item in decisions.values())),
        ("Chaque événement a deux horodatages, enregistrement après l'événement (NFR-011)", all(
            at(item["when"]["recorded_time"]) >= at(item["when"]["event_time"])
            for item in events)),
        ("Chaque position est marquée simulée, sans identité de chauffeur", all(
            item["simulated"] is True and not {"driver", "driver_name", "chauffeur"} & set(item)
            for item in dossier["positions"])),
        ("L'imprévu reçu deux fois n'est enregistré qu'une fois", len(inbox.stored) == 1
         and len(inbox.log) == 2
         and sum(item["type"] == "incident.received" for item in events) == 1),
        ("Une seule version de la replanification est approuvée, avant son application", len(
            approvals) == 1 and at(approvals[0]["human_validation"]["at"])
         <= at(applied["when"]["event_time"])),
        ("La notification part après la replanification approuvée",
         first_message >= at(applied["when"]["event_time"])),
        ("Tous les messages sont simulés, vers @example.invalid uniquement", bool(messages) and all(
            item["simulated"] is True and item["address_masked"].endswith("@example.invalid")
            for item in messages)),
        ("Aucun message ne cite le camion, la tournée, un chauffeur ou une position", not any(
            token in item["subject"] + item["body"] for item in messages for token in tokens)),
        ("Une adresse hors liste blanche ne reçoit aucun message",
         dossier["side_examples"]["address_outside_allowlist"]["messages"] == 0),
        ("Le brouillon promettant un remboursement est bloqué et non envoyé",
         guard["result"]["blocked"] is True and guard["result"]["sent"] is False),
        ("La remise est prouvée par une photo et une signature fictives", {"photo",
         "signature_fictive"} <= {item["kind"] for item in dossier["proofs"]}),
    ]
    return {"checks": [{"check": label, "passed": bool(passed)} for label, passed in checks],
            "complete": all(passed for _, passed in checks)}


def render_json(dossier: dict) -> str:
    return json.dumps(dossier, ensure_ascii=False, indent=2, sort_keys=True,
                      allow_nan=False) + "\n"


def render_markdown(dossier: dict, json_text: str) -> str:
    parcel = dossier["parcel"]
    counts = {name: len(dossier[name]) for name in
              ("events", "proofs", "decisions", "messages", "positions")}
    lines = [
        "# Fil d'or « Le colis de Léa » : dossier de preuve rejouable (plan B)",
        "",
        "> Généré par `tools/scenario_lea.py` à partir de faits fictifs et d'une horloge figée : "
        "ne pas modifier à la main.",
        "> Répétition au niveau des moteurs (`r4t_rules`, `r4t_notify`, `r4t_ai.decisions`), "
        "hors ligne : aucun réseau, aucun nuage, aucune base, aucun appel de modèle (réponses "
        "fictives rejouées, signalées comme telles). Ce n'est pas encore le fil d'or de bout en "
        "bout dans le démonstrateur (AC-028).",
        "",
        f"- **Colis** : `{parcel['parcel_id']}`, gros colis "
        f"{' × '.join(str(value) for value in parcel['measured_cm'])} cm, "
        f"{parcel['weight_kg']} kg, de {parcel['origin']} à {parcel['destination']} "
        f"({fr_number(parcel['distance_km'], 1)} km), entre particuliers ({parcel['flow']}).",
        f"- **Contrat** : présentation au plus tard le "
        f"{fr_day(date.fromisoformat(parcel['contract_deadline']))}. **Attente de Léa** : le "
        f"{fr_day(date.fromisoformat(parcel['recipient_expected_date']))}.",
        f"- **Date prévue** : {fr_day(date.fromisoformat(parcel['initial_forecast']))}, puis "
        f"{fr_day(date.fromisoformat(parcel['new_forecast']))} après le blizzard. **Remis** le "
        f"{fr_day(date.fromisoformat(parcel['delivered_on']))} au point relais choisi par Léa "
        f"(« {parcel['relay_point']['name']} »).",
        "",
        "## Chronologie",
        "",
        "| # | Étape | Quand (heure de Paris) | Acteur (rôle) | Décision | Règle ou modèle "
        "(version) | Preuve |",
        "|---|---|---|---|---|---|---|",
    ]
    for step in dossier["steps"]:
        lines.append(
            f"| {step['step']} | {step['title']} | {fr_when(step['at'])} | {step['actor_role']} "
            f"| {step['decision']} | {step['version']} | {step['proof']} |"
        )
    lines += [
        "",
        "## Ce que montre ce dossier",
        "",
        "| # | Exigences | Ce qui est montré |",
        "|---|---|---|",
    ]
    for step in dossier["steps"]:
        lines.append(f"| {step['step']} | {', '.join(step['requirements'])} | {step['shows']} |")
    lines += [
        "",
        "Contrôles du dossier : "
        + ("**complet**" if dossier["completeness"]["complete"] else "**incomplet**")
        + f" ({sum(item['passed'] for item in dossier['completeness']['checks'])} sur "
        f"{len(dossier['completeness']['checks'])}).",
        "",
        "## Ce que ce dossier ne prouve pas",
        "",
        "- Le fil d'or de bout en bout dans le démonstrateur (AC-028) : ici, les moteurs sont "
        "appelés directement, sans l'API, la page de suivi ni la carte de la tour de contrôle.",
        "- La qualité du modèle de décision : les probabilités sont des fixtures rédigées pour la "
        "répétition ; seul leur passage par les seuils réels est montré.",
        "- L'optimiseur et le recalcul réel des dates : l'affectation et les propositions de "
        "replanification sont des substituts déterministes, signalés comme tels.",
        "- L'itinéraire réel : la polyligne est simplifiée ; seule la distance de 446,6 km vient "
        "d'Azure Maps.",
        "",
        "## Rejouer (plan B)",
        "",
        "```powershell",
        "python tools/scenario_lea.py --replay docs/demo/lea-fil-dor.json --pace 1",
        "python tools/scenario_lea.py --inbox docs/demo/lea-fil-dor.json",
        "```",
        "",
        f"{counts['events']} événements, {counts['proofs']} preuves, {counts['decisions']} "
        f"décisions, {counts['messages']} messages simulés, {counts['positions']} positions "
        "simulées. Empreinte SHA-256 du dossier JSON : "
        f"`{hashlib.sha256(json_text.encode()).hexdigest()}`.",
        "",
    ]
    return "\n".join(lines)


def render(trace: dict) -> tuple[str, str, dict]:
    dossier = build_dossier(trace)
    json_text = render_json(dossier)
    return json_text, render_markdown(dossier, json_text), dossier


def first_difference(left, right, path: str = "$") -> str | None:
    if type(left) is not type(right):
        return path
    if isinstance(left, dict):
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                return f"{path}.{key}"
            found = first_difference(left[key], right[key], f"{path}.{key}")
            if found:
                return found
        return None
    if isinstance(left, list):
        for index, (a, b) in enumerate(zip(left, right, strict=False)):
            found = first_difference(a, b, f"{path}[{index}]")
            if found:
                return found
        return None if len(left) == len(right) else f"{path}[{min(len(left), len(right))}]"
    return None if left == right else path


def write_outputs() -> int:
    json_text, md_text, dossier = render(load_fixture_trace())
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, text in ((JSON_FILE, json_text), (MD_FILE, md_text)):
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    print(f"Dossier écrit : {JSON_FILE.relative_to(ROOT).as_posix()} et "
          f"{MD_FILE.relative_to(ROOT).as_posix()} "
          f"({'complet' if dossier['completeness']['complete'] else 'INCOMPLET'}).")
    return 0 if dossier["completeness"]["complete"] else 1


def check_outputs() -> int:
    json_text, md_text, _ = render(load_fixture_trace())
    stale = []
    for path, text in ((JSON_FILE, json_text), (MD_FILE, md_text)):
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != text:
            stale.append(path.relative_to(ROOT).as_posix())
    if stale:
        print("Fichiers obsolètes : " + ", ".join(stale)
              + ". Lancer : python tools/scenario_lea.py")
        return 1
    print("Dossier du fil d'or à jour.")
    return 0


def replay(path: Path, pace: float = 0.0) -> int:
    """Plan B: rebuild the dossier from its own recorded trace and compare it."""
    recorded = json.loads(Path(path).read_text(encoding="utf-8"))
    trace = trace_from_dossier(recorded)
    regenerated = simulate_positions(trace["scenario"]["telemetry"],
                                     trace["scenario"]["vehicle"]["vehicle_id"])
    replayed = build_dossier(trace)
    print(f"Rejeu depuis la trace enregistrée : {Path(path).as_posix()} "
          "(aucun réseau, aucun appel de modèle).")
    timeline = [(at(step["at"]), 0, f"{step['step']}. {fr_when(step['at'])} | "
                 f"{step['actor_role']} | {step['decision']} | preuve {step['proof']}")
                for step in replayed["steps"]]
    timeline += [(at(item["occurred_at"]), 1, f"   position simulée {item['position_id']} "
                  f"{fr_when(item['occurred_at'])} km {fr_number(item['km'], 1)} "
                  f"({item['lat']}, {item['lon']}), rejeu +{item['replay_offset_seconds']} s")
                 for item in replayed["positions"]]
    for _, _, line in sorted(timeline, key=lambda entry: entry[:2]):
        print(line)
        if pace:
            time.sleep(pace)
    problems = []
    if regenerated != trace["telemetry"]:
        problems.append("le simulateur ne redonne pas les positions enregistrées ("
                        + (first_difference(regenerated, trace["telemetry"]) or "?") + ")")
    if replayed != recorded:
        problems.append("le dossier rejoué diffère du dossier enregistré ("
                        + (first_difference(replayed, recorded) or "?") + ")")
    if problems:
        print("Rejeu NON identique : " + " ; ".join(problems) + ".")
        return 1
    digest = hashlib.sha256(render_json(replayed).encode()).hexdigest()
    print(f"Rejeu identique : {len(replayed['steps'])} étapes, {len(replayed['events'])} "
          f"événements, {len(replayed['positions'])} positions simulées, dossier "
          f"{'complet' if replayed['completeness']['complete'] else 'incomplet'} "
          f"(SHA-256 {digest[:16]}…).")
    return 0


def show_inbox(path: Path) -> int:
    """Simulated inbox of the recipient, as recorded in the dossier (nothing is ever sent)."""
    recorded = json.loads(Path(path).read_text(encoding="utf-8"))
    print(f"Boîte simulée de la destinataire ({recorded['parcel']['recipient']['contact']}) : "
          "aucun envoi réel.")
    for item in recorded["messages"]:
        if item["audience"] == "recipient":
            print(f"\n[{item['message_ref']}] {fr_when(item['created_at'])} | {item['subject']}")
            print(item["body"])
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true",
                       help="code 1 si docs/demo/lea-fil-dor.{json,md} sont obsolètes")
    group.add_argument("--replay", type=Path, metavar="DOSSIER",
                       help="rejoue le dossier depuis sa trace et vérifie qu'il est identique")
    group.add_argument("--inbox", type=Path, metavar="DOSSIER",
                       help="affiche les messages simulés reçus par Léa")
    parser.add_argument("--pace", type=float, default=0.0, metavar="SECONDES",
                        help="pause entre deux lignes du rejeu (0 par défaut)")
    args = parser.parse_args(argv)
    try:
        if args.check:
            return check_outputs()
        if args.replay:
            return replay(args.replay, args.pace)
        if args.inbox:
            return show_inbox(args.inbox)
        return write_outputs()
    except ScenarioError as error:
        print(f"Scénario interrompu : {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
