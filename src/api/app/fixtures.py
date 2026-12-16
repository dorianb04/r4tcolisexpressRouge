"""Explicitly synthetic orders and coordinates; never derived from customer addresses."""
from datetime import date, timedelta
from uuid import uuid4

from .demo_clients import enrich_demo_clients


def demo_next_presentation(service_date: date) -> date:
    return next(day for offset in range(1, 15)
                if (day := service_date + timedelta(days=offset)).weekday() in (0, 2, 4)
                and (day.month, day.day) not in ((1, 1), (12, 25)))


def simulation_lot(service_date: date, distinct: bool = False) -> dict:
    next_date = demo_next_presentation(service_date)
    batch = f"{uuid4().hex}-" if distinct else ""
    parcels = []
    for i in range(1, 57):
        small, premium = 19 <= i <= 54, 7 <= i <= 18
        parcels.append({
            "id": f"COLIS-{batch}{i:03}", "length_cm": 60 if small else 80,
            "width_cm": 40 if small else 60,
            "height_cm": 40 if small else 80 if premium else 60,
            "weight_kg": 4 if small else 12,
            "revenue_cents": 800 if small else 4000 if premium else 2000,
            "sla_refund_percent": 50 if premium else 25,
            "due": str(service_date + timedelta(days=-1 if i == 1 else
                       0 if i <= 3 else
                       min(1, (next_date - service_date).days - 1) if i == 4 else
                       (next_date - service_date).days + 1)),
            "occasion": str(service_date) if i == 5 else None,
            "reports": 2 if i == 6 else 0, "available": i != 55,
            "damage_hold": i == 56, "fragile": i == 5,
            "can_rotate": True, "can_tilt": False,
            "stackable": i != 5, "max_supported_load_kg": 100 if i != 5 else 0,
            "stop": 1 + (i - 1) // 8,
        })
    coordinates = [
        (2.3522, 48.8566), (2.3650, 48.8650), (2.3800, 48.8550),
        (2.3700, 48.8400), (2.3450, 48.8350), (2.3250, 48.8450),
        (2.3200, 48.8650), (2.3400, 48.8800),
    ]
    return enrich_demo_clients({
        "service_date": str(service_date), "parcels": parcels, "simulation": True,
        "next_presentation_date": str(next_date), "planning_source": "fictitious-calendar",
        "data_source": "generated",
        "planning_note": "Calendrier fictif : lundi, mercredi, vendredi ; "
                         "fermeture les 25/12 et 01/01. Aucun routage calcule.",
        "route_stops": [
            {"stop": i, "name": "Depot fictif" if i == 0 else f"Client fictif {i}",
             "longitude": lon, "latitude": lat}
            for i, (lon, lat) in enumerate(coordinates)
        ],
    })
