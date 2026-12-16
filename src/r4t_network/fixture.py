from datetime import UTC, datetime, timedelta
from decimal import Decimal

from r4t_network.models import (
    Distance,
    Factor,
    Horizon,
    Node,
    Parameters,
    Parcel,
    Scenario,
    Study,
    Trip,
    Vehicle,
)


def fixture(parameters: Parameters | None = None) -> Study:
    """Build fresh, exclusively public synthetic inputs; never read business data."""
    p = parameters or Parameters()
    start = datetime(2026, 12, 16, 6, tzinfo=UTC)
    end = start + timedelta(hours=48)
    horizon = Horizon(start=start, end=end)

    def at(hour):
        return start + timedelta(hours=hour)

    nodes = [
        Node(
            id=f"D{i}", label=f"Dépôt fictif {i}", kind="depot",
            open_at=start, close_at=end, handling_capacity=100,
        )
        for i in range(1, 7)
    ] + [
        Node(
            id=f"C{i}", label=f"Destination fictive {i}", kind="client",
            open_at=start, close_at=end, handling_capacity=100,
        )
        for i in (1, 2)
    ]
    parcels = [
        Parcel(
            id=f"SYN-{i:03}", origin="D1" if i <= 12 else "D2",
            destination="C1" if i <= 12 else "C2",
            mass_kg=Decimal(40), volume_m3=Decimal("0.2"),
            available_at=start, deadline=at(12 if i <= 12 else 13),
        )
        for i in range(1, 25)
    ]
    a = [parcel.id for parcel in parcels[:12]]
    b = [parcel.id for parcel in parcels[12:]]
    vehicles = [
        Vehicle(
            id=f"V{i}", home=f"D{i}", capacity_kg=p.capacity_kg,
            capacity_m3=p.capacity_m3, available_at=start, unavailable_at=end,
            factor_id="F-SYN", cost_per_km_eur=Decimal("0.8"),
            fixed_cost_eur=Decimal(25),
        )
        for i in (1, 2)
    ]
    factor = Factor(
        id="F-SYN", value=p.factor_value, unit=p.factor_unit,
        version=f"synthetic-1:{p.factor_value}:{p.factor_unit}",
    )
    distances = []
    for origin, destination, km in [
        ("D1", "C1", "100"), ("D2", "C2", "100"),
        ("D2", "D1", "25"), ("C1", "C2", "20"), ("C2", "D1", "110"),
        ("D1", "D3", "50"), ("D2", "D3", "65"),
        ("D3", "C1", "70"), ("C2", "D3", "90"),
    ]:
        for left, right in ((origin, destination), (destination, origin)):
            distances.append(Distance(origin=left, destination=right, km=Decimal(km)))

    def trip(id, vehicle, origin, destination, departure, arrival, load, delay=0):
        return Trip(
            id=id, vehicle_id=vehicle, origin=origin, destination=destination,
            departure=at(departure + delay), arrival=at(arrival + delay),
            parcel_ids=load,
        )

    delay = p.consolidation_delay_hours
    scenarios = [
        Scenario(
            id="S0", label="Référence", horizon=horizon, demand=parcels, handling_count=0,
            description="Deux flux directs, deux véhicules ; chaque retour vide est compté.",
            trips=[
                trip("R1", "V1", "D1", "C1", 2, 4, a),
                trip("R2", "V1", "C1", "D1", 4.25, 6.25, []),
                trip("R3", "V2", "D2", "C2", 2, 4, b),
                trip("R4", "V2", "C2", "D2", 4.25, 6.25, []),
            ],
        ),
        Scenario(
            id="S1", label="Mutualisation", horizon=horizon, demand=parcels, handling_count=12,
            description=(
                "Rabattement D2 → D1, transfert de 12 colis puis desserte commune. "
                "Attente, transfert et deux retours vides inclus."
            ),
            trips=[
                trip("M1", "V2", "D2", "D1", 1, 2, b, delay),
                trip("M2", "V2", "D1", "D2", 2.25, 3.25, [], delay),
                trip("M3", "V1", "D1", "C1", 3, 5, a + b, delay),
                trip("M4", "V1", "C1", "C2", 5.25, 6.25, b, delay),
                trip("M5", "V1", "C2", "D1", 6.5, 9, [], delay),
            ],
        ),
        Scenario(
            id="S2", label="Transit par hub", horizon=horizon, demand=parcels, handling_count=24,
            description=(
                "Les deux flux passent par D3 ; 24 transferts et tous les maillons "
                "de desserte et repositionnement sont comptés."
            ),
            trips=[
                trip("H1", "V2", "D2", "D3", 0.5, 2, b),
                trip("H2", "V2", "D3", "D2", 2.25, 3.75, []),
                trip("H3", "V1", "D1", "D3", 1, 2.5, a),
                trip("H4", "V1", "D3", "C1", 3, 5.5, a + b),
                trip("H5", "V1", "C1", "C2", 5.75, 6.25, b),
                trip("H6", "V1", "C2", "D3", 6.5, 8.5, []),
                trip("H7", "V1", "D3", "D1", 8.75, 10, []),
            ],
        ),
    ]
    return Study(
        nodes=nodes, vehicles=vehicles, factors=[factor],
        distances=distances, scenarios=scenarios,
    )
