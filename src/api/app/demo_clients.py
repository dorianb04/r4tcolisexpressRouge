"""User-authorized, versioned demo identities; never a join inferred from an address."""

from copy import deepcopy
import re
from typing import Annotated, Literal

from pydantic import Field

from .models import Identifier, Model


class DemoClient(Model):
    id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=100)]
    kind: Literal["individual", "business"]
    annual_revenue_cents: Annotated[int, Field(ge=0, le=100_000_000_000)]
    at_risk: bool


class DemoClients(Model):
    version: Literal["demo-customers-v1"]
    simulation: Literal[True]
    source: Literal["explicit-user-authorized-demo-fixture"]
    clients: Annotated[list[DemoClient], Field(min_length=1, max_length=100)]
    parcel_clients: dict[Identifier, Identifier]


def enrich_demo_clients(source: dict) -> dict:
    """Explicit fixture creation/export only; never called as a production read fallback."""
    data = deepcopy(source)
    if data.get("simulation") is not True or len(data.get("parcels", [])) != 56:
        raise ValueError("Enrichissement reserve au lot de demonstration explicite de 56 colis.")
    if data.get("demo_clients"):
        client_context(data)
        return data
    identifiers = [re.fullmatch(r"COLIS-(?:[0-9a-f]{32}-)?(\d{3})", p["id"])
                   for p in data["parcels"]]
    if any(match is None for match in identifiers) or {
            int(match[1]) for match in identifiers if match is not None} != set(range(1, 57)):
        raise ValueError("Identifiants hors du jeu COLIS-001 a COLIS-056 explicitement declare.")
    definitions = [
        ("DEMO-C01", "Camille - demonstration", "individual", 50_000, False, 6),
        ("DEMO-C02", "Atelier Horizon - demonstration", "business", 2_500_000, True, 12),
        ("DEMO-C03", "Maison Azur - demonstration", "business", 5_000_000, False, 18),
        ("DEMO-C04", "Reseau Aster - demonstration", "business", 12_000_000, True, 36),
        ("DEMO-C05", "Alex - demonstration", "individual", 15_000, True, 48),
        ("DEMO-C06", "Comptoir Nord - demonstration", "business", 8_000_000, False, 56),
    ]
    clients = [DemoClient(id=identifier, name=name, kind=kind,
                          annual_revenue_cents=revenue, at_risk=risk)
               for identifier, name, kind, revenue, risk, _ in definitions]
    links = {}
    for parcel in data["parcels"]:
        index = int(parcel["id"].rsplit("-", 1)[1])
        client = clients[next(i for i, row in enumerate(definitions) if index <= row[5])]
        links[parcel["id"]] = client.id
        if parcel.get("sla_refund_percent") is None:
            parcel["sla_refund_percent"] = 25 if client.kind == "individual" else 50
    data["demo_clients"] = DemoClients(
        version="demo-customers-v1", simulation=True,
        source="explicit-user-authorized-demo-fixture",
        clients=clients, parcel_clients=links).model_dump(mode="json")
    client_context(data)
    return data


def client_context(source: dict) -> dict | None:
    if not source.get("demo_clients"):
        return None
    fixture = DemoClients.model_validate(source["demo_clients"])
    clients = {c.id: c for c in fixture.clients}
    parcel_ids = {p["id"] for p in source["parcels"]}
    if (len(clients) != len(fixture.clients) or len(parcel_ids) != len(source["parcels"])
            or set(fixture.parcel_clients) != parcel_ids
            or not set(fixture.parcel_clients.values()) <= set(clients)):
        raise ValueError("Correspondance clients/colis de demonstration incomplete ou dupliquee.")
    values, summaries = {}, []
    for client in clients.values():
        parcels = sorted((p for p in source["parcels"]
                          if fixture.parcel_clients[p["id"]] == client.id), key=lambda p: p["id"])
        if not parcels:
            raise ValueError("Client de demonstration sans colis rattache.")
        if any(p.get("sla_refund_percent") is None for p in parcels):
            raise ValueError("Contrat de demonstration incomplet ; aucun score monetaire invente.")
        # Existing r4t_fleet policy HYP-F16/F17, not a trained churn probability.
        cac = 50_000 if client.kind == "business" else 4_000
        retention = (client.annual_revenue_cents + cac + 5) // 10 if client.at_risk else 0
        share, remainder = divmod(retention, len(parcels))
        contracts = 0
        for index, parcel in enumerate(parcels):
            amount = (parcel["revenue_cents"] * parcel["sla_refund_percent"] + 50) // 100
            contracts += amount
            values[parcel["id"]] = amount + share + (index < remainder)
        summaries.append({
            **client.model_dump(), "contract_amount_cents": contracts,
            "retention_value_cents": retention, "acquisition_cost_cents": cac,
            "score_cents": contracts + retention, "parcel_ids": [p["id"] for p in parcels],
        })
    return {"version": fixture.version, "source": fixture.source, "simulation": True,
            "policy": "2026-12-16.fleet.v1/HYP-F16/HYP-F17",
            "formula": "contractual-refund + (annual-revenue + acquisition-cost) * 0.10 if flagged-at-risk",
            "score_kind": "simulated-value-at-stake-not-churn-or-expected-loss",
            "values_cents": values, "clients": summaries}
