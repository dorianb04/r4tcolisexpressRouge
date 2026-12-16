"""Génère les instantanés de croyance de la démonstration « Palantir des colis » (compte Zara).

Usage : ``python tools/demo_croyance.py [--check-extraction <evenements.psv>]``

- ``docs/demo/palantir/croyance-zara-360.json`` : croyance v1 du colis n° 360 du grand compte
  Zara (Tours → Le Plessis-Robinson), cité dans sa menace de résiliation, calculée par le
  moteur à partir de ses événements réels de l'historique, puis prolongée (simulé) jusqu'au
  jeudi 17/12 au matin sans nouvelle ;
- ``docs/demo/palantir/croyance-sans-nouvelles.json`` : un autre colis Zara en transit
  (n° 710, Tours → Saint-Priest) qui se tait après une remise non confirmée (simulé), la
  question au quai de Lyon et la réponse « oui, étagère B » qui rétablit la certitude.

Les événements réels repris sont recopiés ci-dessous (deux lignes par colis) ;
``--check-extraction`` vérifie qu'ils sont identiques à l'extraction (lecture seule, hors dépôt).
Tout le reste est simulé et déterministe : mêmes fichiers à chaque exécution.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_belief import (  # noqa: E402
    Event,
    account_stake,
    believe,
    default_params,
    legacy_events,
    read_psv,
    stake_from_exposure,
)
from r4t_belief.events import iso  # noqa: E402
from r4t_rules import DeadlineRequest, Dimensions, compute_deadline, estimate_exposure  # noqa: E402

PARIS = ZoneInfo("Europe/Paris")
OUT = ROOT / "docs" / "demo" / "palantir"
NOTICE = (
    "Démonstration : événements réels de l'historique (source « historique ») prolongés par "
    "une suite simulée (marquée « simulé ») ; les lieux nommés au-delà de l'historique sont "
    "fictifs."
)
ZARA = {
    "account_id": "10",
    "name": "Zara",
    "segment": "grand compte",
    "annual_revenue_eur": 6737.90,
    "at_risk": True,
}
# Lignes réelles de l'historique (colis_id|etat|horodatage|entrepot_id|camion_id), heure de Paris.
REAL_ROWS = {
    "360": [("Enregistre", "2026-12-14T11:47:00", None), ("EnTransit", "2026-12-14T19:47:00", "6")],
    "710": [("Enregistre", "2026-12-14T14:57:00", None), ("EnTransit", "2026-12-14T22:57:00", "2")],
}
# Faits de l'extraction SLA utilisés pour la date limite (dimensions en cm, route).
FACTS = {
    "360": {"cm": (97, 53, 41), "route": "Tours → Le Plessis-Robinson", "km": 235.0},
    "710": {"cm": (83, 66, 7), "route": "Tours → Saint-Priest", "km": 440.0},
}
END_OF_EXTRACTION = datetime(2026, 12, 14, 23, 57, tzinfo=PARIS)
ANNUAL_PARCELS = 508  # colis_annuels_estimes de l'extraction, arrondi


def paris(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=PARIS)


def rows_of(parcel_id: str) -> list[dict]:
    return [
        {"colis_id": parcel_id, "etat": state, "horodatage": at, "entrepot_id": depot,
         "camion_id": None}
        for state, at, depot in REAL_ROWS[parcel_id]
    ]


def real_events(parcel_id: str) -> list[Event]:
    events = legacy_events(rows_of(parcel_id))[parcel_id]
    return [
        Event(parcel_id, e.kind, e.at, place_kind=e.place_kind,
              place_id=f"entrepôt {e.place_id}" if e.place_kind == "depot" else e.place_id,
              source=f"historique : {state}")
        for e, (state, _, _) in zip(events, REAL_ROWS[parcel_id], strict=True)
    ]


def eta_around(day: date) -> dict:
    """HYP-B12 (démonstration) : arrivée le jour prévu, 10 % dès 9 h, médiane 14 h,
    90 % avant 19 h le lendemain."""
    return {0.1: paris(day, 9), 0.5: paris(day, 14), 0.9: paris(day + timedelta(days=1), 19)}


def contract(parcel_id: str, pickup: datetime):
    facts = FACTS[parcel_id]
    deadline = compute_deadline(DeadlineRequest(
        pickup_at=pickup, measured=Dimensions(*facts["cm"]), distance_km=facts["km"],
        pickup_country="FR", delivery_country="FR", parcel_id=parcel_id,
    ))
    exposure = estimate_exposure(
        service_code=deadline.service_code, sender_kind="business", recipient_kind="individual",
        key_account=True, client_parcels_last_12_months=ANNUAL_PARCELS,
    )
    penalty = stake_from_exposure(exposure)
    return deadline, penalty, account_stake(penalty, ZARA)


def stake_block(penalty, stake) -> dict:
    return {
        "penalty_eur": penalty,
        "retention_eur": round(ZARA["annual_revenue_eur"] + 500.0, 2),
        "stake_eur": stake,
        "rule": "HYP-B15 : pénalité contractuelle + valeur de rétention du compte à risque "
                "(chiffre d'affaires annuel + 500 € de coût d'acquisition)",
    }


def zara_360(params) -> dict:
    pid = "360"
    events = real_events(pid)
    deadline, penalty, stake = contract(pid, events[1].at)
    eta = eta_around(date(2026, 12, 15))
    last = events[1].at.astimezone(PARIS)
    moments = [
        (events[0].at, False, "Enregistré chez Zara à Tours (historique)"),
        (events[1].at, False, "Pris en charge, entrepôt 6 (historique)"),
        (END_OF_EXTRACTION, False, "Fin de l'extraction : toujours en transit (historique)"),
        (last + timedelta(hours=6, minutes=13), True,
         "Toujours sans nouvelles : l'incertitude dépasse le seuil, question au quai"),
        (paris(date(2026, 12, 15), 8), True, "Matin du 15/12 : aucun scan au tri ni au départ"),
        (last + timedelta(hours=24), True, "24 h sans nouvelles"),
        (paris(date(2026, 12, 16), 10, 12), True,
         "Zara menace de résilier en citant le colis n° 360"),
        (paris(date(2026, 12, 17), 8), True, "Jeudi 17/12 au matin : 60 h sans nouvelles"),
    ]
    snapshots = []
    for now, simulated, label in moments:
        belief = believe(events, now, params, deadline=deadline, eta=eta, stake_eur=stake,
                         account=ZARA)
        snapshots.append({"label": label, "simulated": simulated, "belief": belief.to_dict()})
    final = snapshots[-1]["belief"]
    return {
        "schema": "r4t.belief.demo.v1",
        "notice": NOTICE,
        "parcel_id": pid,
        "route": FACTS[pid]["route"],
        "account": ZARA,
        "contract_deadline": deadline.deadline.isoformat(),
        "stake": stake_block(penalty, stake),
        "real_events_until": iso(END_OF_EXTRACTION),
        "simulated_continuation": "aucun nouvel événement jusqu'au 17/12 au matin : seule "
                                  "l'horloge avance (le silence est le signal)",
        "question_to_ask": final["questions"][0] if final["questions"] else None,
        "snapshots": snapshots,
    }


def silent(params) -> dict:
    pid = "710"
    lyon = "Entrepôt Lyon Saint-Priest"
    day = date(2026, 12, 15)
    real = real_events(pid)
    deadline, penalty, stake = contract(pid, real[1].at)
    simulated = [
        Event(pid, "transfer_released", paris(day, 5, 45), place_kind="depot",
              place_id="entrepôt 2", to_kind="vehicle", to_id="VAN-TRS-07",
              source="sortie de quai vers la navette (simulé)"),
        Event(pid, "loaded", paris(day, 5, 50), place_kind="vehicle", place_id="VAN-TRS-07",
              source="chargement confirmé par le chauffeur (simulé)"),
        Event(pid, "transfer_released", paris(day, 10, 20), place_kind="vehicle",
              place_id="VAN-TRS-07", to_kind="depot", to_id=lyon,
              source="remise déclarée par le chauffeur au quai de Lyon (simulé)"),
    ]
    answer = Event(pid, "scan", paris(day, 15, 32), place_kind="depot", place_id=lyon,
                   source="réponse du quai de Lyon : « oui, étagère B » (simulé)")
    events = [*real, *simulated]
    released = paris(day, 10, 20)
    eta = eta_around(date(2026, 12, 16))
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
        belief = believe(known, now, params, deadline=deadline, eta=eta, stake_eur=stake,
                         account=ZARA)
        snapshots.append({"label": label, "simulated": True, "belief": belief.to_dict()})
    asked = snapshots[3]["belief"]["questions"]
    return {
        "schema": "r4t.belief.demo.v1",
        "notice": NOTICE,
        "parcel_id": pid,
        "route": FACTS[pid]["route"],
        "account": ZARA,
        "contract_deadline": deadline.deadline.isoformat(),
        "stake": stake_block(penalty, stake),
        "question_asked": asked[0] if asked else None,
        "answer": {"from_role": "Quai", "target_id": lyon, "text": "oui, étagère B",
                   "recorded_as": {"kind": answer.kind, "at": iso(answer.at),
                                   "source": answer.source}},
        "snapshots": snapshots,
    }


def check_extraction(path: Path) -> None:
    rows = read_psv(path)
    for pid, expected in REAL_ROWS.items():
        found = sorted(
            (r["etat"], r["horodatage"], r["entrepot_id"]) for r in rows if r["colis_id"] == pid
        )
        if found != sorted(expected):
            raise SystemExit(f"Colis {pid} : événements différents de l'extraction : {found}")
    print("Événements réels conformes à l'extraction.")


def write(path: Path, document: dict) -> None:
    path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Écrit : {path.relative_to(ROOT)}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check-extraction", type=Path)
    args = parser.parse_args(argv)
    if args.check_extraction:
        check_extraction(args.check_extraction)
    params = default_params()
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "croyance-zara-360.json", zara_360(params))
    write(OUT / "croyance-sans-nouvelles.json", silent(params))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
