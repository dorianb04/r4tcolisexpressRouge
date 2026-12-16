"""Read the SLA extraction (pipe-separated) into Parcel facts using r4t_rules (no network)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from r4t_rules import DeadlineRequest, Dimensions, compute_deadline

from .geo import Geography
from .model import Parcel, indemnity_if_late

ACTIVE = ("EnTransit", "Enregistre", "EnLivraison")
COUNTRIES = {
    "France": "FR", "Belgique": "BE", "Suisse": "CH", "Allemagne": "DE", "Espagne": "ES",
    "Italie": "IT", "Royaume-Uni": "GB", "Pays-Bas": "NL", "Portugal": "PT", "Canada": "CA",
    "Etats-Unis": "US",
}
_PROFILES = {"grand compte": ("business", True), "particulier": ("individual", False)}


def read_rows(path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as stream:
        lines = [line.rstrip("\r\n") for line in stream if line.strip()]
    header = lines[0].split("|")
    rows = []
    for line in lines[1:]:
        if set(line) <= {"-", "|"}:
            continue
        values = line.split("|")
        if len(values) == len(header):
            rows.append(dict(zip(header, (value.strip() for value in values))))
    return rows


def parcel_from_row(row: dict, geography: Geography, *, fallback_rate_percent=75,
                    timezone="Europe/Paris") -> Parcel:
    tz = ZoneInfo(timezone)
    national = row["pays_enlevement"] == "France" and row["pays_livraison"] == "France"
    pickup = geography.resolve(row["cp_enlevement"], row["ville_enlevement"]) if national else None
    delivery = geography.resolve(row["cp_livraison"], row["ville_livraison"]) if national else None
    dims = (float(row["longueur_cm"]), float(row["largeur_cm"]), float(row["hauteur_cm"]))
    registered = datetime.fromisoformat(row["enregistre_le"])
    picked = row.get("pris_en_charge_le", "")
    start = datetime.fromisoformat(picked) if picked and picked != "NULL" else registered
    hypotheses = [] if picked and picked != "NULL" else ["HYP-F11"]
    distance = geography.km(pickup, delivery)[0] if pickup and delivery else None
    deadline, service_code = None, None
    try:
        result = compute_deadline(DeadlineRequest(
            pickup_at=start, measured=Dimensions(*dims), distance_km=distance,
            pickup_country=COUNTRIES.get(row["pays_enlevement"]),
            delivery_country=COUNTRIES.get(row["pays_livraison"]),
        ))
        deadline, service_code = result.deadline, result.service_code
    except (TypeError, ValueError):
        hypotheses.append("deadline_not_computable")
    sender, key_account = _PROFILES.get(row["typologie_client"], (None, False))
    try:
        annual = round(float(row["colis_annuels_estimes"]))
    except ValueError:
        annual = None
    price = row.get("cout_bareme_vue_ht", "")
    fallback_price = round(float(price) * 100) if price and price != "NULL" else None
    indemnity, extra = indemnity_if_late(
        service_code=service_code, sender_kind=sender, recipient_kind="individual",
        key_account=key_account, client_parcels_last_12_months=annual,
        fallback_price_cents=fallback_price, fallback_rate_percent=fallback_rate_percent,
    )
    return Parcel(
        parcel_id=row["colis_id"], state=row["etat_courant"], weight_kg=float(row["poids_kg"]),
        dims_cm=dims, pickup=pickup, delivery=delivery, deadline=deadline,
        indemnity_eur=indemnity, registered_at=registered.replace(tzinfo=tz),
        international=not national, account_id=row.get("expediteur_id") or None,
        hypotheses=tuple(dict.fromkeys([*hypotheses, "HYP-F12", *extra])),
    )


def load_active_parcels(path, geography: Geography, **options) -> list[Parcel]:
    """Active parcels (EnTransit, Enregistre, EnLivraison) of the extraction."""
    return [parcel_from_row(row, geography, **options)
            for row in read_rows(path) if row["etat_courant"] in ACTIVE]
