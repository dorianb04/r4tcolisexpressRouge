"""Contractual rules (``r4t_rules``) wired into the parcel demonstrator.

DEC-001 at pickup (FR-003) and the control-tower alerts FR-004 / FR-013, plus the custody gaps
(FR-004, extension: « où est le colis ? »). The rules stay pure;
this module only turns stored facts into rule inputs and back.

Storage convention for ``Parcel.contract_due``: the END of the last day of presentation,
23:59:59 in the policy time zone (Europe/Paris), converted to naive UTC like every other column
(see ``parcel_core.database.now``). A presentation at any moment of that local day is therefore
``<= contract_due``; consumers that need the calendar date use ``r4t_rules.calendar.local_day``.
"""

import unicodedata
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select

from parcel_core.database import ParcelEvent, Position, Route, Transfer, now
from r4t_rules import (
    CustodyParcel,
    DeadlineRequest,
    Dimensions,
    Handover,
    RegisteredParcel,
    RiskRequest,
    assess_deadline_risks,
    compute_deadline,
    custody_gaps,
    default_policy,
    unpicked_parcels,
)
from r4t_rules.calendar import local_day
from r4t_rules.codes import STATUS_LABELS

# French country names of the legacy database (dbo.Colis C18, dbo.Expediteurs C24).
# An unknown name maps to None: the rule then reports the country as missing, never guessed.
COUNTRIES = {
    "france": "FR", "allemagne": "DE", "belgique": "BE", "luxembourg": "LU", "suisse": "CH",
    "italie": "IT", "espagne": "ES", "portugal": "PT", "pays-bas": "NL", "autriche": "AT",
    "royaume-uni": "GB", "irlande": "IE", "danemark": "DK", "suede": "SE", "norvege": "NO",
    "finlande": "FI", "pologne": "PL", "tchequie": "CZ", "republique tcheque": "CZ",
    "slovaquie": "SK", "hongrie": "HU", "slovenie": "SI", "croatie": "HR", "roumanie": "RO",
    "bulgarie": "BG", "grece": "GR", "monaco": "MC", "andorre": "AD",
}
NOT_PICKED_UP = ("Expédition", "Prise en charge")
CLOSED = ("Livré", "Retourné", "À réconcilier")
FRESH_POSITION = timedelta(minutes=2)
# Stages between pickup and the final outcome, and the commands that prove who holds the parcel.
IN_CUSTODY = ("Préparation", "Acheminement")
CUSTODY_EVENTS = {
    "receive": "Réception confirmée",
    "inspect": "Contrôle effectué",
    "release": "Sortie validée",
    "load": "Chargement confirmé",
    "fail": "Tentative non aboutie",
    "deliver": "Livraison confirmée",
    "return": "Retour réceptionné",
}
_EVENT_ORDER = {action: index for index, action in enumerate(CUSTODY_EVENTS)}


def country_code(value: str | None) -> str | None:
    """ISO 3166-1 alpha-2 code of a French country name or of a code; None when unknown."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    if len(text) == 2 and text.isascii() and text.isalpha():
        return text.upper()
    folded = unicodedata.normalize("NFKD", text.casefold())
    key = " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())
    return COUNTRIES.get(key) or COUNTRIES.get(key.replace(" ", "-"))


def dimensions(value) -> Dimensions | None:
    """``Dimensions`` from a (length, width, height) triple in centimetres, or None."""
    if value is None or isinstance(value, Dimensions):
        return value
    length, width, height = value
    return Dimensions(length, width, height)


def deadline_at_pickup(
    parcel_id, pickup_at, *, measured=None, declared=None, distance_km=None,
    pickup_country=None, delivery_country=None, policy=None,
):
    """DEC-001 from the pickup facts; a missing fact yields 'non calculable', never a guess."""
    if pickup_at is not None and pickup_at.tzinfo is None:
        raise ValueError("pickup_at : instant UTC avec fuseau attendu (les colonnes sont en UTC).")
    return compute_deadline(DeadlineRequest(
        parcel_id=parcel_id, pickup_at=pickup_at, measured=dimensions(measured),
        declared=dimensions(declared), distance_km=distance_km,
        pickup_country=country_code(pickup_country),
        delivery_country=country_code(delivery_country),
    ), policy)


def due_at(result) -> datetime | None:
    """Stored value of ``contract_due``: end of the deadline day in Paris, as naive UTC."""
    if result.deadline is None:
        return None
    end = datetime.combine(result.deadline, time(23, 59, 59), tzinfo=result.policy.calendar.tz)
    return end.astimezone(UTC).replace(tzinfo=None)


def apply_at_pickup(parcel, pickup_at, *, first_pickup=True, **facts) -> dict | None:
    """Set ``contract_due`` once, at the first pickup, and return the DEC-001 journal entry.

    Idempotent: nothing happens when a deadline is already recorded or when the pickup is not
    the first one (the SLA counts from the first pickup, art. 5).
    """
    if parcel.contract_due is not None or not first_pickup:
        return None
    result = deadline_at_pickup(parcel.id, pickup_at, **facts)
    parcel.contract_due = due_at(result)
    return result.to_record()


def _aware(value):
    return None if value is None else value.replace(tzinfo=UTC)


def custody_facts(session, parcels) -> tuple[list[CustodyParcel], int]:
    """Custody facts of the parcels between pickup and outcome, from the demonstrator tables.

    The last custody event is the latest command proving who holds the parcel (business time
    ``occurred_at``); a handover opens at its ``release`` event (same identifier as the
    ``Transfer``). Returns the facts and the number of parcels without any custody event.
    """
    held = [parcel for parcel in parcels if parcel.stage in IN_CUSTODY]
    if not held:
        return [], 0
    latest: dict[str, dict[str, datetime]] = {}
    for parcel_id, action, moment in session.execute(
        select(ParcelEvent.parcel_id, ParcelEvent.action, func.max(ParcelEvent.occurred_at))
        .where(ParcelEvent.action.in_(tuple(CUSTODY_EVENTS)))
        .group_by(ParcelEvent.parcel_id, ParcelEvent.action)
    ):
        latest.setdefault(parcel_id, {})[action] = moment
    pending: dict[str, tuple] = {}
    for transfer, released in session.execute(
        select(Transfer, ParcelEvent.occurred_at)
        .outerjoin(ParcelEvent, ParcelEvent.id == Transfer.id)
        .where(Transfer.received_at.is_(None))
        .order_by(Transfer.id)
    ):
        known = pending.get(transfer.parcel_id)
        if known is None or (released or datetime.max) < (known[1] or datetime.max):
            pending[transfer.parcel_id] = (transfer, released)
    ended = dict(session.execute(
        select(Route.id, Route.completed_at).where(Route.completed_at.is_not(None))
    ).all())
    facts, not_evaluated = [], 0
    for parcel in held:
        actions = latest.get(parcel.id)
        if not actions:
            not_evaluated += 1
            continue
        action, moment = max(actions.items(), key=lambda item: (item[1], _EVENT_ORDER[item[0]]))
        handover = None
        if parcel.id in pending:
            transfer, released = pending[parcel.id]
            handover = Handover(
                sender=transfer.sender or "détenteur inconnu", destination=transfer.destination,
                opened_at=_aware(released or moment), tour=transfer.tour,
            )
        loaded = actions.get("load")
        outcome = max((actions[a] for a in ("fail", "deliver", "return") if a in actions),
                      default=None)
        facts.append(CustodyParcel(
            parcel_id=parcel.id, last_event_at=_aware(moment), holder=parcel.holder or None,
            place=parcel.truck or parcel.warehouse or None, last_event=CUSTODY_EVENTS[action],
            handover=handover, truck=parcel.truck, tour=parcel.tour,
            tour_ended_at=_aware(ended.get(parcel.tour)) if parcel.truck else None,
            outcome_recorded=bool(loaded and outcome and outcome >= loaded),
        ))
    return facts, not_evaluated


def tower_alerts(session, parcels, *, as_of=None, policy=None) -> dict:
    """FR-004 (AC-006), FR-013 (AC-024) and custody gaps for the tower; advisory, read-only.

    Registration time is the first recorded event of the parcel (legacy imports excluded): the
    real registration happened at the latest then, so the age is a lower bound and never
    over-alerts. Parcels with no recorded event are counted as not evaluated. Custody gaps
    (FR-004, extension) never change a parcel: declaring a loss stays a human decision.
    """
    policy = policy or default_policy()
    stamp = as_of or now()
    first_seen = dict(session.execute(
        select(ParcelEvent.parcel_id, func.min(ParcelEvent.occurred_at))
        .where(ParcelEvent.action != "legacy-import").group_by(ParcelEvent.parcel_id)
    ).all())
    picked = dict(session.execute(
        select(ParcelEvent.parcel_id, func.min(ParcelEvent.occurred_at))
        .where(ParcelEvent.action == "receive").group_by(ParcelEvent.parcel_id)
    ).all())
    registered, not_evaluated = [], 0
    for parcel in parcels:
        if parcel.stage not in NOT_PICKED_UP or parcel.id in picked:
            continue
        if parcel.id not in first_seen:
            not_evaluated += 1
            continue
        registered.append(RegisteredParcel(
            parcel_id=parcel.id, registered_at=_aware(first_seen[parcel.id]),
            warehouse=parcel.warehouse,
        ))
    report = unpicked_parcels(registered, _aware(stamp), policy)

    positions = {}
    for tour in sorted({parcel.tour for parcel in parcels if parcel.tour}):
        position = session.scalar(
            select(Position).where(Position.tour == tour).order_by(Position.occurred_at.desc())
        )
        if position and timedelta(0) <= stamp - position.occurred_at <= FRESH_POSITION:
            positions[tour] = position.eta
    requests = []
    for parcel in parcels:
        if parcel.stage in CLOSED or (parcel.contract_due is None and parcel.id not in picked):
            continue
        deadline = (
            local_day(_aware(parcel.contract_due), policy.calendar.tz)[0]
            if parcel.contract_due else None
        )
        forecast = positions.get(parcel.tour) or parcel.reference_eta
        requests.append(RiskRequest(parcel_id=parcel.id, deadline=deadline,
                                    forecast=_aware(forecast)))
    risks = [result for result in assess_deadline_risks(requests, policy)
             if result.status != "on_time"]
    held, unseen = custody_facts(session, parcels)
    custody = custody_gaps(held, _aware(stamp), policy)
    return {
        "as_of": _aware(stamp).isoformat(),
        "policy_version": policy.policy_version,
        "advisory_only": True,
        "unpicked": {
            "threshold_hours": report.threshold_hours,
            "explanation": report.explanation,
            "not_evaluated": not_evaluated,
            "parcels": [alert.to_dict() for alert in report.alerts],
        },
        "deadline_risks": [
            {
                "parcel_id": result.request.parcel_id,
                "status": result.status,
                "status_label": STATUS_LABELS[result.status],
                "deadline": result.request.deadline and result.request.deadline.isoformat(),
                "forecast_on": result.forecast_on and result.forecast_on.isoformat(),
                "gap_working_days": result.gap_working_days,
                "gap_calendar_days": result.gap_calendar_days,
                "proposed_decision": result.proposed_decision,
                "actions": list(result.actions),
                "requires_human": result.requires_human,
                "explanation": result.explanation,
            }
            for result in risks
        ],
        "custody": {
            "thresholds": custody.thresholds,
            "explanation": custody.explanation,
            "not_evaluated": unseen,
            "parcels": [alert.to_dict() for alert in custody.alerts],
        },
    }
