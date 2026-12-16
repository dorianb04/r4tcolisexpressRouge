"""Conditional exposure, not a compensation decision or a delay prediction."""
from .models import PlanRequest


def exposure(request: PlanRequest, selected_ids: set[str],
             eligible_ids: set[str] | None = None) -> dict:
    if eligible_ids is None:
        eligible_ids = {p.id for p in request.parcels if p.available and not p.damage_hold}
    rows = []
    for parcel in request.parcels:
        selected = parcel.id in selected_ids
        assumed_date = (request.service_date if selected else
                        request.next_presentation_date if parcel.id in eligible_ids else None)
        late_days = (assumed_date - parcel.due).days if assumed_date else None
        if late_days is not None and late_days <= 0:
            continue
        rate = parcel.sla_refund_percent
        # Integer cents, rounded half-up. A missing contractual rate is unknown,
        # never a zero indemnity. No loss, damage or reputational cost is added.
        amount = (None if rate is None or assumed_date is None
                  else (parcel.revenue_cents * rate + 50) // 100)
        # Bound the uncertainty, not the delivery date. 100% is the maximum
        # refund in the simulation's rate domain, not an inferred customer rate.
        ceiling_rate = rate if rate is not None else 100
        ceiling = (parcel.revenue_cents * ceiling_rate + 50) // 100
        rows.append({
            "id": parcel.id, "selected": selected, "due": str(parcel.due),
            "assumed_delivery": str(assumed_date) if assumed_date else None,
            "late_days": late_days,
            "rate_percent": rate, "transport_price_cents": parcel.revenue_cents,
            "loss_cents": amount,
            "ceiling_cents": ceiling, "ceiling_rate_percent": ceiling_rate,
        })

    def total(items: list[dict]) -> int | None:
        return (None if any(r["loss_cents"] is None for r in items)
                else sum(r["loss_cents"] for r in items))

    return {
        "version": "conditional-indemnity-v3",
        "next_presentation_date": (str(request.next_presentation_date)
                                   if request.next_presentation_date else None),
        "planning_source": request.planning_source,
        "at_risk": sum(r["late_days"] is not None for r in rows),
        "unknown_delivery": sum(r["assumed_delivery"] is None for r in rows),
        "unpriced": sum(r["late_days"] is not None and r["rate_percent"] is None for r in rows),
        "known_loss_cents": sum(r["loss_cents"] for r in rows if r["loss_cents"] is not None),
        "potential_loss_cents": total(rows),
        "selected_loss_cents": total([r for r in rows if r["selected"]]),
        "deferred_loss_cents": total([r for r in rows if not r["selected"]]),
        "scenario_ceiling_cents": sum(r["ceiling_cents"] for r in rows),
        "selected_ceiling_cents": sum(r["ceiling_cents"] for r in rows if r["selected"]),
        "deferred_ceiling_cents": sum(r["ceiling_cents"] for r in rows if not r["selected"]),
        "rows": rows,
    }
