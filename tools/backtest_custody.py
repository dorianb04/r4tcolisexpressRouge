#!/usr/bin/env python3
"""Rejeu de l'historique du système existant à travers les alertes de rupture de garde.

    python tools/backtest_custody.py EXTRACTION.psv              # écrit docs/backtest-garde.md
    python tools/backtest_custody.py EXTRACTION.psv --output -   # affiche le rapport
    python tools/backtest_custody.py EXTRACTION.psv --thresholds 4,6,8,12

L'extraction est la sortie ``sqlcmd`` séparée par des barres verticales : une ligne d'en-tête
``colis_id|etat|horodatage|entrepot_id|camion_id|commentaire``, une ligne de tirets, puis un
événement par ligne (heure de Paris, ``NULL`` pour une valeur absente). Elle reste hors du dépôt :
seuls des agrégats sont écrits, sans identifiant de colis ni commentaire. Le rapport est
déterministe (mêmes données, même fichier).

Chaque étape « en transit » (``EnTransit``, ``EnLivraison``) passe par la vraie règle
``r4t_rules.custody_gaps`` (motif « transit muet »), évaluée à l'instant de l'événement suivant ;
chaque attente avant prise en charge passe par ``r4t_rules.unpicked_parcels`` (24 heures,
FR-004). L'historique n'a ni remise en deux temps ni tournée : les deux autres motifs ne sont pas
rejouables.
"""

from __future__ import annotations

import argparse
import hashlib
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_rules import (  # noqa: E402
    CustodyParcel,
    RegisteredParcel,
    custody_gaps,
    default_policy,
    parse_policy,
    unpicked_parcels,
)
from r4t_rules.calendar import to_local  # noqa: E402

COLUMNS = ["colis_id", "etat", "horodatage", "entrepot_id", "camion_id", "commentaire"]
OUTPUT = ROOT / "docs" / "backtest-garde.md"
DEFAULT_THRESHOLDS = (4, 6, 8, 10, 12, 14, 24)
REGISTERED, LOST = "Enregistre", "Perdu"
IN_TRANSIT = ("EnTransit", "EnLivraison")
STATE_LABELS = {"EnTransit": "Passage en transit", "EnLivraison": "Mise en livraison"}
FINAL = {"Livre": "delivered", "Retourne": "returned", "Annule": "cancelled"}
OUTCOME_LABELS = {
    "lost_in_transit": "Perdus en transit (`EnTransit` → `Perdu`)",
    "lost_before_pickup": "Perdus avant prise en charge (`Enregistre` → `Perdu`)",
    "lost_other": "Perdus à une autre étape",
    "delivered": "Livrés",
    "returned": "Retournés à l'expéditeur",
    "cancelled": "Annulés",
    "in_progress": "En cours à la fin de l'extraction",
}
CONTEXT_LABELS = {
    "after_pickup": "`EnTransit` après la prise en charge",
    "after_failed_presentation": "`EnTransit` après une présentation non aboutie",
    "out_for_delivery": "`EnLivraison` (en livraison)",
}
_WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


@dataclass(frozen=True)
class Event:
    state: str
    at: datetime
    warehouse: str | None
    truck: str | None


@dataclass(frozen=True)
class Extraction:
    histories: dict[str, tuple[Event, ...]]
    rows: int
    sha256: str

    @property
    def first(self) -> datetime:
        return min(event.at for events in self.histories.values() for event in events)

    @property
    def last(self) -> datetime:
        return max(event.at for events in self.histories.values() for event in events)


@dataclass
class Sensitivity:
    hours: int
    losses: int = 0
    flagged_losses: int = 0
    leads: list[int] = field(default_factory=list)
    totals: Counter = field(default_factory=Counter)
    flagged: Counter = field(default_factory=Counter)
    alerts: Counter = field(default_factory=Counter)
    delivered_contexts: Counter = field(default_factory=Counter)
    open_now: int = 0


@dataclass
class Pickup:
    hours: int
    losses: int = 0
    flagged_losses: int = 0
    delays: Counter = field(default_factory=Counter)
    late_pickups: int = 0
    pickups: int = 0
    waiting_now: int = 0
    waiting: int = 0


def parse(text: str, sha256: str = "") -> Extraction:
    """Parse the sqlcmd pipe-separated extraction; events sorted by time, then file order."""
    lines = text.splitlines()
    if len(lines) < 2 or lines[0].strip().split("|") != COLUMNS:
        raise ValueError(f"En-tête attendu : {'|'.join(COLUMNS)}")
    if set(lines[1].replace("|", "").strip()) - {"-"}:
        raise ValueError("Ligne de tirets attendue après l'en-tête.")
    rows: dict[str, list[tuple[datetime, int, Event]]] = defaultdict(list)
    count = 0
    for number, line in enumerate(lines[2:], start=3):
        if not line.strip() or (line.startswith("(") and line.rstrip().endswith(")")):
            continue
        parts = line.split("|", 5)
        if len(parts) != 6:
            raise ValueError(f"Ligne {number} : six colonnes attendues.")
        parcel, state, stamp, warehouse, truck, _comment = (part.strip() for part in parts)
        if not parcel or parcel == "NULL" or not state or state == "NULL":
            raise ValueError(f"Ligne {number} : colis et état requis.")
        try:
            moment = datetime.fromisoformat(stamp)
        except ValueError:
            raise ValueError(f"Ligne {number} : horodatage invalide.") from None
        if moment.tzinfo is not None:
            raise ValueError(f"Ligne {number} : heure de Paris sans fuseau attendue.")
        event = Event(state, moment, _value(warehouse), _value(truck))
        rows[parcel].append((moment, count, event))
        count += 1
    histories = {
        parcel: tuple(event for _, _, event in sorted(items, key=lambda item: item[:2]))
        for parcel, items in sorted(rows.items(), key=lambda item: _parcel_key(item[0]))
    }
    return Extraction(histories, count, sha256)


def load(path: Path) -> Extraction:
    data = path.read_bytes()
    return parse(data.decode("utf-8-sig"), hashlib.sha256(data).hexdigest())


def _value(text: str) -> str | None:
    return None if text in ("", "NULL") else text


def _parcel_key(parcel: str):
    return (0, int(parcel), "") if parcel.isdigit() else (1, 0, parcel)


def outcome(events: tuple[Event, ...]) -> str:
    for index, event in enumerate(events):
        if event.state == LOST:
            previous = events[index - 1].state if index else None
            if previous in IN_TRANSIT:
                return "lost_in_transit"
            return "lost_before_pickup" if previous == REGISTERED else "lost_other"
    return FINAL.get(events[-1].state, "in_progress")


def _custody_place(event: Event) -> str | None:
    if event.truck:
        return f"camion {event.truck}"
    return f"entrepôt {event.warehouse}" if event.warehouse else None


def variant(policy, hours: int):
    """The bundled policy with another silent-transit threshold, validated like any policy."""
    if hours == policy.silent_transit_hours:
        return policy
    document = policy.document()
    document["alerts"]["custody"]["silent_transit_hours"] = hours
    document["policy_version"] = f"{policy.policy_version}+rejeu-{hours}h"
    return parse_policy(document)


def replay_transit(extraction: Extraction, policy) -> Sensitivity:
    result = Sensitivity(hours=policy.silent_transit_hours)
    as_of = extraction.last
    for parcel, events in extraction.histories.items():
        final = outcome(events)
        result.totals[final] += 1
        if final == "lost_in_transit":
            result.losses += 1
        hit = False
        for index, event in enumerate(events):
            if event.state not in IN_TRANSIT:
                continue
            following = events[index + 1] if index + 1 < len(events) else None
            place = _custody_place(event)
            report = custody_gaps([CustodyParcel(
                parcel_id=parcel, last_event_at=event.at, holder=place, place=place,
                last_event=STATE_LABELS[event.state],
            )], following.at if following else as_of, policy)
            if not report.alerts:
                continue
            alert = report.alerts[0]
            hit = True
            result.alerts[final] += 1
            if following is None:
                result.open_now += 1
            elif following.state == LOST:
                result.flagged_losses += 1
                result.leads.append(alert.age_seconds - alert.threshold_seconds)
            if final == "delivered":
                result.delivered_contexts[_context(events, index)] += 1
        if hit:
            result.flagged[final] += 1
    return result


def _context(events, index) -> str:
    if events[index].state == "EnLivraison":
        return "out_for_delivery"
    previous = events[index - 1].state if index else None
    return "after_failed_presentation" if previous == "EnLivraison" else "after_pickup"


def replay_pickup(extraction: Extraction, policy) -> Pickup:
    result = Pickup(hours=policy.unpicked_after_hours)
    as_of = extraction.last
    for parcel, events in extraction.histories.items():
        for index, event in enumerate(events):
            if event.state != REGISTERED:
                continue
            following = events[index + 1] if index + 1 < len(events) else None
            report = unpicked_parcels(
                [RegisteredParcel(parcel_id=parcel, registered_at=event.at)],
                following.at if following else as_of, policy,
            )
            flagged = bool(report.alerts)
            if following is None:
                result.waiting += 1
                result.waiting_now += flagged
            elif following.state == LOST:
                result.losses += 1
                result.flagged_losses += flagged
                result.delays[_hours(following.at, event.at, policy)] += 1
            elif following.state in IN_TRANSIT:
                result.pickups += 1
                result.late_pickups += flagged
    return result


def _hours(later: datetime, earlier: datetime, policy) -> int:
    tz = policy.calendar.tz
    gap = to_local(later, tz)[0].astimezone(UTC) - to_local(earlier, tz)[0].astimezone(UTC)
    return int(gap.total_seconds() // 3600)


def silences(extraction: Extraction, policy, final: str) -> list[int]:
    """Silence (seconds) of every closed in-transit step of the parcels with this outcome."""
    tz = policy.calendar.tz
    values = []
    for events in extraction.histories.values():
        if outcome(events) != final:
            continue
        for event, following in zip(events, events[1:], strict=False):
            if event.state in IN_TRANSIT:
                start = to_local(event.at, tz)[0].astimezone(UTC)
                end = to_local(following.at, tz)[0].astimezone(UTC)
                values.append(int((end - start).total_seconds()))
    return values


def build(extraction: Extraction, thresholds: Iterable[int] = DEFAULT_THRESHOLDS,
          policy=None) -> dict:
    policy = policy or default_policy()
    hours = sorted({*thresholds, policy.silent_transit_hours})
    rows = [replay_transit(extraction, variant(policy, value)) for value in hours]
    return {
        "policy": policy,
        "retained": next(row for row in rows if row.hours == policy.silent_transit_hours),
        "sensitivity": rows,
        "pickup": replay_pickup(extraction, policy),
        "delivered_silences": silences(extraction, policy, "delivered"),
        "loss_silences": silences(extraction, policy, "lost_in_transit"),
    }


def _n(value: int) -> str:
    return f"{value:,}".replace(",", "\u202f")


def _pct(part: int, whole: int) -> str:
    return "—" if not whole else f"{100 * part / whole:.1f}".replace(".", ",") + " %"


def _share(part: int, whole: int) -> str:
    return f"{_n(part)} / {_n(whole)} ({_pct(part, whole)})"


def _duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    minutes = int(round(seconds / 60))
    whole, rest = divmod(minutes, 60)
    return f"{whole} h" if not rest else f"{whole} h {rest:02d} min"


def _median(values: list[int]) -> float | None:
    return statistics.median(values) if values else None


def _moment(value: datetime) -> str:
    return f"{_WEEKDAYS[value.weekday()]} {value:%d/%m/%Y} à {value:%H:%M}"


def render(extraction: Extraction, results: dict) -> str:
    policy = results["policy"]
    retained: Sensitivity = results["retained"]
    pickup: Pickup = results["pickup"]
    totals = retained.totals
    delivered = totals["delivered"]
    steps = results["delivered_silences"]
    long_steps = sum(silence > retained.hours * 3600 for silence in steps)
    lines = [
        "# Rejeu de l'historique : alertes de rupture de garde",
        "",
        "> Fichier généré par `python tools/backtest_custody.py <extraction>` : ne pas le modifier",
        f"> à la main. Politique `{policy.policy_version}`, bloc `alerts.custody` ; FR-004",
        "> (extension). Analyse et choix des seuils : [moteur de règles]"
        "(moteur-regles.md#alertes-de-rupture-de-garde).",
        "",
        "## Données rejouées",
        "",
        "| Élément | Valeur |",
        "|---|---|",
        "| Source | événements de suivi de la base du système existant, extraits en lecture "
        "seule |",
        f"| Événements, colis | {_n(extraction.rows)} événements, "
        f"{_n(len(extraction.histories))} colis |",
        f"| Période (heure de Paris) | du {_moment(extraction.first)} au "
        f"{_moment(extraction.last)} |",
        f"| Empreinte SHA-256 de l'extraction | `{extraction.sha256}` |",
        "| Données publiées | agrégats seulement : ni identifiant de colis, ni commentaire |",
        "",
        "| Issue des colis | Colis |",
        "|---|---|",
    ]
    lines += [
        f"| {label} | {_n(totals[key])} |"
        for key, label in OUTCOME_LABELS.items() if totals[key] or key != "lost_other"
    ]
    lines += [
        "",
        "## Méthode",
        "",
        "- Chaque colis est rejoué dans l'ordre de ses horodatages. Les heures de Paris sont "
        "converties en UTC : les durées tiennent compte du changement d'heure (HYP-006).",
        "- Étapes « en transit » : `EnTransit` et `EnLivraison`. Pour chacune, la règle "
        "`custody_gaps` (motif « transit muet ») est évaluée à l'instant de l'événement suivant, "
        "ou à la fin de l'extraction : l'alerte a existé si le silence dépasse strictement le "
        "seuil. Elle aurait été levée au seuil, donc `silence − seuil` avant l'événement suivant "
        "(évaluation continue de la tour supposée).",
        "- Attente avant prise en charge (`Enregistre`) : la règle existante `unpicked_parcels` "
        f"({pickup.hours} heures, FR-004), évaluée de la même façon.",
        "- L'historique n'enregistre ni remise en deux temps ni tournée : les motifs « remise non "
        "confirmée » et « colis resté dans le camion » ne sont pas rejouables ici.",
        "- Fin de l'extraction : son dernier horodatage. Un colis encore en cours n'est compté ni "
        "comme perte ni comme fausse alerte.",
        "",
        f"## Pertes en transit : seuil retenu de {retained.hours} heures",
        "",
        f"- Pertes signalées avant leur déclaration « Perdu » : "
        f"{_share(retained.flagged_losses, retained.losses)}.",
        f"- Avance sur la déclaration : médiane {_duration(_median(retained.leads))}, minimum "
        f"{_duration(min(retained.leads, default=None))}, maximum "
        f"{_duration(max(retained.leads, default=None))}.",
        f"- Silence avant la déclaration dans l'historique : médiane "
        f"{_duration(_median(results['loss_silences']))}.",
        "",
        "| Avance sur la déclaration | Pertes |",
        "|---|---|",
    ]
    leads = Counter(lead // 3600 for lead in retained.leads)
    lines += [
        f"| {hours} h à {hours + 1} h | {_n(count)} |" for hours, count in sorted(leads.items())
    ]
    if not leads:
        lines.append("| aucune perte signalée à temps | 0 |")
    lines += [
        "",
        "## Alertes sur des colis finalement livrés (fausses alertes)",
        "",
        f"- Colis livrés ayant déclenché au moins une alerte : "
        f"{_share(retained.flagged['delivered'], delivered)}, pour "
        f"{_n(retained.alerts['delivered'])} alertes.",
        f"- Silence médian d'une étape en transit d'un colis livré : "
        f"{_duration(_median(steps))} ; étapes de plus de {retained.hours} heures : "
        f"{_share(long_steps, len(steps))}.",
        f"- Colis retournés à l'expéditeur en alerte : "
        f"{_share(retained.flagged['returned'], totals['returned'])}.",
        f"- Colis en cours en alerte à la fin de l'extraction : {_n(retained.open_now)}.",
        "",
        "| Étape de l'alerte (colis livrés) | Alertes |",
        "|---|---|",
    ]
    lines += [
        f"| {label} | {_n(retained.delivered_contexts[key])} |"
        for key, label in CONTEXT_LABELS.items()
    ]
    lines += [
        "",
        "## Sensibilité au seuil du transit muet",
        "",
        "| Seuil | Pertes en transit signalées | Avance médiane | Colis livrés en alerte | "
        "Alertes sur colis livrés | Colis retournés en alerte | En cours en alerte à la fin |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in results["sensitivity"]:
        mark = " (retenu)" if row.hours == retained.hours else ""
        lines.append(
            f"| {row.hours} h{mark} | {_share(row.flagged_losses, row.losses)} | "
            f"{_duration(_median(row.leads))} | "
            f"{_share(row.flagged['delivered'], row.totals['delivered'])} | "
            f"{_n(row.alerts['delivered'])} | "
            f"{_share(row.flagged['returned'], row.totals['returned'])} | {_n(row.open_now)} |"
        )
    lines += [
        "",
        f"## Pertes avant prise en charge : alerte de {pickup.hours} heures (FR-004)",
        "",
        "- Pertes signalées avant leur déclaration : "
        f"{_share(pickup.flagged_losses, pickup.losses)}.",
        f"- Colis enlevés plus de {pickup.hours} heures après leur enregistrement (alerte "
        f"FR-004 justifiée) : {_share(pickup.late_pickups, pickup.pickups)}.",
        f"- Colis encore en attente de prise en charge à la fin de l'extraction : "
        f"{_n(pickup.waiting)}, dont {_n(pickup.waiting_now)} depuis plus de "
        f"{pickup.hours} heures.",
        "",
        "| Délai entre enregistrement et déclaration « Perdu » | Pertes |",
        "|---|---|",
    ]
    lines += [
        f"| {hours} h à {hours + 1} h | {_n(count)} |"
        for hours, count in sorted(pickup.delays.items())
    ]
    if not pickup.delays:
        lines.append("| aucune perte avant prise en charge | 0 |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("events", type=Path, help="extraction des événements (.psv)")
    parser.add_argument("--output", default=str(OUTPUT),
                        help="fichier Markdown à écrire, ou « - » pour la sortie standard")
    parser.add_argument("--thresholds", default=",".join(map(str, DEFAULT_THRESHOLDS)),
                        help="seuils du transit muet à comparer, en heures (ex. 4,6,8,12)")
    args = parser.parse_args(argv)
    try:
        thresholds = [int(value) for value in args.thresholds.split(",") if value.strip()]
        if any(not 1 <= value <= 240 for value in thresholds):
            raise ValueError("seuils attendus entre 1 et 240 heures")
        extraction = load(args.events)
    except (OSError, ValueError) as error:
        print(f"Entrée illisible : {error}", file=sys.stderr)
        return 2
    report = render(extraction, build(extraction, thresholds))
    if args.output == "-":
        sys.stdout.write(report)
    else:
        Path(args.output).write_text(report, encoding="utf-8", newline="\n")
        print(f"{args.output} écrit ({len(extraction.histories)} colis rejoués).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
