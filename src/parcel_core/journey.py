"""Access-neutral projections; callers must authorize the parcel before use."""

from datetime import timedelta

from parcel_core.database import now

STAGES = ("Expédition", "Prise en charge", "Préparation", "Acheminement", "Livraison")
STAGE_INDEX = {"Expédition": 0, "Prise en charge": 1, "Préparation": 2, "Acheminement": 3, "Livré": 4}


def receipt_destination(parcel, pending_transfers):
    if parcel.truck or parcel.tour or len(pending_transfers) > 1:
        return None
    if parcel.stage == "Prise en charge" and not pending_transfers:
        return parcel.warehouse
    if parcel.stage == "Préparation" and pending_transfers and not pending_transfers[0].tour:
        return pending_transfers[0].destination
    return None


def progress(parcel, events, *, blocked=False):
    observed = {event.action for event in events}
    evidence = (
        True,
        "receive" in observed,
        "inspect" in observed,
        "load" in observed,
        "deliver" in observed,
    )
    returning = "return-approved" in observed or parcel.stage == "Retourné"
    current = 5 if returning else STAGE_INDEX.get(parcel.stage)
    steps = []
    for index, label in enumerate((*STAGES, *(("Retour",) if returning else ()))):
        confirmed = "return" in observed if index == 5 else evidence[index]
        active = index == current
        state = "current" if active else "done" if confirmed else "upcoming"
        detail = "Enregistrée" if index == 0 else (
            "Réception confirmée" if index == 5 and confirmed
            else "Autorisé · réception attendue" if index == 5
            else "Confirmée" if confirmed and not active
            else "Remise interdite" if active and blocked
            else "Terminée" if active and parcel.stage == "Livré"
            else "En cours" if active
            else "Non tracée" if current is None or index < current
            else "À venir"
        )
        if index == 4 and returning and not confirmed:
            state, detail = "interrupted", "Non effectuée"
        steps.append({"label": label, "state": state, "detail": detail, "confirmed": confirmed})
    return {
        "steps": steps,
        "status": "Retour réceptionné" if parcel.stage == "Retourné"
        else "Retour autorisé" if returning
        else "Parcours à réconcilier" if current is None
        else "Livraison confirmée" if parcel.stage == "Livré"
        else f"{parcel.stage} · {'bloqué' if blocked else 'en cours'}",
    }


def delay_basis(parcel, position, events):
    delivered = next((e for e in reversed(events) if e.action == "deliver"), None)
    if delivered:
        return (
            "Livraison après l'échéance contractuelle"
            if parcel.contract_due and delivered.occurred_at > parcel.contract_due
            else None
        )
    if parcel.stage == "Retourné":
        return None
    if parcel.contract_due and now() > parcel.contract_due:
        return "Échéance contractuelle dépassée — recevabilité à vérifier"
    if (
        position
        and timedelta(0) <= now() - position.occurred_at <= timedelta(minutes=2)
        and parcel.reference_eta
        and position.eta > parcel.reference_eta
    ):
        return "Retard prévisionnel — dépassement contractuel non établi"
    return None
