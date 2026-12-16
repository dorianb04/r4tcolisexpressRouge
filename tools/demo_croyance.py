"""Génère les instantanés de croyance de la démonstration « Palantir des colis ».

Usage : ``python tools/demo_croyance.py``

- ``docs/demo/palantir/croyance-lea.json`` : croyance v1 le long du fil d'or de Léa, calculée
  par le moteur à partir des événements de ``docs/demo/lea-fil-dor.json`` ;
- ``docs/demo/palantir/croyance-sans-nouvelles.json`` : un colis fictif (DEMO-LYO-0042) qui se
  tait après une remise non confirmée, la question au quai de Lyon et la réponse qui rétablit
  la certitude.

Tout est simulé et déterministe : mêmes fichiers à chaque exécution.
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_belief import Event, believe, default_params, stake_from_exposure  # noqa: E402
from r4t_belief.events import iso  # noqa: E402
from r4t_rules import estimate_exposure  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")
GOLDEN = ROOT / "docs" / "demo" / "lea-fil-dor.json"
OUT = ROOT / "docs" / "demo" / "palantir"
SIMULATED = "Données fictives de démonstration : aucun colis, lieu ou personne réels."

TOURS, BOURGES, LYON = "Entrepôt Tours", "Entrepôt Bourges", "Entrepôt Lyon"


def at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def paris(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=PARIS)


def eta_around(day: date) -> dict:
    """HYP-B12 (démonstration) : arrivée le jour prévu, 10 % dès 9 h, médiane 14 h,
    90 % avant 19 h le lendemain."""
    return {0.1: paris(day, 9), 0.5: paris(day, 14), 0.9: paris(day + timedelta(days=1), 19)}


def lea_events(golden: dict) -> list[Event]:
    pid = golden["parcel"]["parcel_id"]
    by_id = {e["event_id"]: e for e in golden["events"]}

    def event(ref, kind, **fields):
        source = by_id[ref]
        return Event(
            parcel_id=pid, kind=kind, at=at(source["when"]["event_time"]),
            recorded_at=at(source["when"]["recorded_time"]),
            source=f"{ref} {source['type']} (simulé)", **fields,
        )

    events = [
        event("EV-1.1", "picked_up", place_kind="depot", place_id=TOURS),
        event("EV-2.2", "planned", expected_at=at(by_id["EV-3.1"]["when"]["event_time"])),
        event("EV-3.1", "loaded", place_kind="vehicle", place_id="VAN-TRS-01"),
        event("EV-5.5", "planned", expected_at=at(by_id["EV-8.1"]["when"]["event_time"])),
        event("EV-5.6", "unloaded", place_kind="depot", place_id=BOURGES),
        event("EV-8.1", "loaded", place_kind="vehicle", place_id="VAN-TRS-01"),
        event("EV-8.2", "unloaded", place_kind="depot", place_id=LYON),
        event("EV-8.3", "delivered", place_kind="relay",
              place_id=golden["parcel"]["relay_point"]["name"]),
    ]
    # HYP-B12 (démonstration) : la règle de prévision du scénario (livraison le jour ouvré
    # suivant l'arrivée à Lyon) vaut mouvement prévu à l'ouverture du relais, 9 h.
    arrival = by_id["EV-8.2"]["when"]
    forecast = date.fromisoformat(golden["parcel"]["new_forecast"])
    events.append(Event(pid, "planned", at(arrival["event_time"]),
                        recorded_at=at(arrival["recorded_time"]),
                        expected_at=paris(forecast, 9),
                        source="EV-8.2 règle de prévision du scénario (simulé)"))
    for position in golden["positions"]:
        moment = at(position["occurred_at"])
        events.append(Event(pid, "position", moment, place_kind="vehicle",
                            place_id=position["vehicle_id"],
                            source=f"{position['position_id']} position simulée"))
    return events


def lea(golden: dict, params) -> dict:
    parcel = golden["parcel"]
    by_id = {e["event_id"]: e for e in golden["events"]}
    events = lea_events(golden)
    deadline = date.fromisoformat(parcel["contract_deadline"])
    expected = date.fromisoformat(parcel["recipient_expected_date"])
    stake = stake_from_exposure(estimate_exposure(
        service_code=parcel["service_code"], sender_kind="individual",
        recipient_kind="individual", client_parcels_last_12_months=1,
    ))
    initial = eta_around(date.fromisoformat(parcel["initial_forecast"]))
    replanned = eta_around(date.fromisoformat(parcel["new_forecast"]))
    moments = [
        ("EV-1.1", "Prise en charge au comptoir de Tours", initial),
        ("EV-2.2", "Tournée Tours → Lyon validée, départ prévu le 17/12 à 6 h", initial),
        ("EV-3.1", "Départ de la navette VAN-TRS-01 (positions simulées)", initial),
        ("EV-4.1", "Blizzard sur Lyon : imprévu reçu, colis à bord", initial),
        ("EV-5.5", "Replanification appliquée : repli sur Bourges", replanned),
        ("EV-5.6", "Colis à l'abri au quai de Bourges", replanned),
        ("EV-6.2", "Léa choisit le Relais fictif Lyon 1", replanned),
        ("EV-8.1", "Départ Bourges → Lyon", replanned),
        ("EV-8.2", "Arrivée à l'entrepôt de Lyon", replanned),
        ("EV-8.3", "Remis au Relais fictif Lyon 1 : croyance close", replanned),
    ]
    snapshots = []
    for ref, label, eta in moments:
        now = at(by_id[ref]["when"]["recorded_time"])
        belief = believe(events, now, params, deadline=deadline, eta=eta, stake_eur=stake)
        before = believe(events, now, params, deadline=expected, eta=eta, stake_eur=stake)
        snapshots.append({
            "step": ref,
            "label": label,
            "eta_quantiles": {f"p{round(k * 100)}": iso(v) for k, v in eta.items()},
            "p_before_recipient_expectation": before.p_on_time,
            "belief": belief.to_dict(),
        })
    return {
        "schema": "r4t.belief.demo.v1",
        "simulated": True,
        "notice": SIMULATED,
        "parcel_id": parcel["parcel_id"],
        "source": "docs/demo/lea-fil-dor.json",
        "contract_deadline": parcel["contract_deadline"],
        "recipient_expectation": parcel["recipient_expected_date"],
        "stake_eur": stake,
        "snapshots": snapshots,
    }


def silent(params) -> dict:
    pid = "DEMO-LYO-0042"
    day = date(2026, 12, 16)
    stake = stake_from_exposure(estimate_exposure(
        service_code="big_national", sender_kind="business", recipient_kind="individual",
        client_parcels_last_12_months=1200,
    ))
    events = [
        Event(pid, "registered", paris(day, 6, 0), place_kind="sender",
              place_id="EXP-DEMO-17", source="enregistrement (simulé)"),
        Event(pid, "picked_up", paris(day, 6, 30), place_kind="depot", place_id=TOURS,
              source="scan quai de Tours (simulé)"),
        Event(pid, "transfer_released", paris(day, 6, 45), place_kind="depot", place_id=TOURS,
              to_kind="vehicle", to_id="VAN-TRS-07", source="sortie du quai de Tours (simulé)"),
        Event(pid, "loaded", paris(day, 6, 50), place_kind="vehicle", place_id="VAN-TRS-07",
              source="chargement confirmé par le chauffeur (simulé)"),
        Event(pid, "transfer_released", paris(day, 10, 20), place_kind="vehicle",
              place_id="VAN-TRS-07", to_kind="depot", to_id=LYON,
              source="remise déclarée par le chauffeur au quai de Lyon (simulé)"),
    ]
    answer = Event(pid, "scan", paris(day, 15, 32), place_kind="depot", place_id=LYON,
                   source="réponse du quai de Lyon : « oui, étagère B » (simulé)")
    released = paris(day, 10, 20)
    moments = [
        (released, "Remise déclarée par le chauffeur, réception non confirmée", events),
        (released + timedelta(hours=1), "+1 h sans nouvelles", events),
        (released + timedelta(hours=3), "+3 h sans nouvelles", events),
        (released + timedelta(hours=5), "+5 h sans nouvelles : question au quai de Lyon", events),
        (paris(day, 15, 33), "Réponse du quai : « oui, étagère B » — certitude rétablie",
         [*events, answer]),
    ]
    snapshots = []
    for now, label, known in moments:
        belief = believe(known, now, params, stake_eur=stake)
        snapshots.append({"label": label, "belief": belief.to_dict()})
    top = snapshots[3]["belief"]["questions"][0] if snapshots[3]["belief"]["questions"] else None
    return {
        "schema": "r4t.belief.demo.v1",
        "simulated": True,
        "notice": SIMULATED,
        "parcel_id": pid,
        "stake_eur": stake,
        "question_asked": top,
        "answer": {"from_role": "Quai", "target_id": LYON, "text": "oui, étagère B",
                   "recorded_as": {"kind": answer.kind, "at": iso(answer.at),
                                   "source": answer.source}},
        "snapshots": snapshots,
    }


def write(path: Path, document: dict) -> None:
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Écrit : {path.relative_to(ROOT)}")


def main() -> int:
    params = default_params()
    OUT.mkdir(parents=True, exist_ok=True)
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    write(OUT / "croyance-lea.json", lea(golden, params))
    write(OUT / "croyance-sans-nouvelles.json", silent(params))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
