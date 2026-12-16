"""Fleet plan at instant t (processus 18.0): legs, greedy van allocation, missions, what-if.

Lexicographic objective (decision 1): custody first (every parcel has a holder; relay meets
are two-step transfers), then expected contractual penalties Σ P(late) × indemnity, then km
cost, then CO₂, plus a stability bonus for keeping a van's previous mission. The solver only
PROPOSES: every plan requires the supervisor's validation (DEC-003, DEC-005, FR-012).
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from itertools import combinations
from zoneinfo import ZoneInfo

from .geo import Geography
from .model import (
    ImpactMatrix,
    Parcel,
    Van,
    load_policy,
    parse_accounts_at_risk,
    parse_impact_matrix,
)

SCHEMA = "r4t.fleet-plan.v1"
_APPLIED_ROUTES = ("automatic", "human_validates")


@dataclass(frozen=True)
class Leg:
    kind: str  # direct | pickup | delivery | traction
    resource: tuple  # ("local", region) | ("edge", depot_a, depot_b) with a < b
    src: str
    dst: str
    corridor: str  # impact corridor "From>To" between depot cities


@dataclass
class Item:
    parcel: Parcel
    legs: list
    value: float = 0.0
    corridor: str = ""
    vehicles: list = field(default_factory=list)
    leg_eta: datetime | None = None
    priority: float = 0.0
    order: tuple = ()

    @property
    def leg(self) -> Leg:
        return self.legs[0]


def too_big_reason(parcel: Parcel, policy: dict) -> str | None:
    """AC-022 / CON-009: a parcel that cannot enter a Renault Master is never assigned."""
    van = policy["van"]
    if parcel.volume_m3 > van["capacity_m3"]:
        return f"volume {parcel.volume_m3:.2f} m³ > {van['capacity_m3']} m³"
    if parcel.weight_kg > van["capacity_kg"]:
        return f"poids {parcel.weight_kg:.0f} kg > {van['capacity_kg']} kg"
    small, middle, large = sorted(parcel.dims_cm)
    opening = sorted(van["opening_cm"])
    if small > opening[0] or middle > opening[1] or large > van["cargo_length_cm"]:
        return "ne passe pas par l'ouverture arrière (HYP-F08)"
    return None


class _Context:
    def __init__(self, policy, geo: Geography, as_of: datetime, impact: ImpactMatrix | None):
        self.policy = policy
        self.geo = geo
        self.tz = ZoneInfo(policy["shift"]["timezone"])
        self.as_of = as_of.astimezone(self.tz)
        self.impact = impact
        self.minutes = policy["delay_level_minutes"]
        shift = policy["shift"]
        self.handling_h = policy["service_min"]["depot_handling"] / 60
        self.dwell_h = policy["service_min"]["relay_dwell"] / 60
        self.max_work_h = shift["max_work_h"]
        self.waves = self._waves(60)
        day_start = datetime.combine(self.waves[0].date(), time(shift["start_hour"]), self.tz)
        self.wave0_end = day_start + timedelta(hours=shift["amplitude_h"])
        self.budget_h = min(self.max_work_h, (self.wave0_end - self.waves[0]).total_seconds() / 3600)
        self._hours: dict = {}
        self._moments: dict = {}
        self.edges = self._edges(with_impact=True)
        self.paths = self._paths(self.edges)
        self.base_paths = self._paths(self._edges(with_impact=False)) if impact else self.paths

    def _waves(self, count):
        shift = self.policy["shift"]
        start = datetime.combine(self.as_of.date(), time(shift["start_hour"]), self.tz)
        latest = datetime.combine(
            self.as_of.date(), time(shift["latest_wave_start_hour"]), self.tz)
        if self.as_of <= start:
            first = start
        elif self.as_of <= latest and self.as_of.weekday() in shift["working_weekdays"]:
            first = self.as_of.replace(second=0, microsecond=0)
        else:
            first = start + timedelta(days=1)
        while first.weekday() not in shift["working_weekdays"]:
            first = datetime.combine(first.date() + timedelta(days=1), time(shift["start_hour"]),
                                     self.tz)
        waves = [first]
        day = first.date()
        while len(waves) < count:
            day += timedelta(days=1)
            if day.weekday() in shift["working_weekdays"]:
                waves.append(datetime.combine(day, time(shift["start_hour"]), self.tz))
        return waves

    def hours(self, a: str, b: str) -> float:
        key = (a, b)
        value = self._hours.get(key)
        if value is None:
            km = self.geo.km(a, b)[0]
            speeds = self.policy["speeds_kmh"]
            urban = min(km, 2 * speeds["urban_km_per_leg"])
            value = urban / speeds["urban"] + (km - urban) / speeds["road"]
            self._hours[key] = value
        return value

    def km(self, a: str, b: str) -> float:
        return self.geo.km(a, b)[0]

    def moments(self, corridor: str) -> tuple[float, float]:
        """Applied delay mean/variance (minutes) of a corridor; human_decides is not applied."""
        value = self._moments.get(corridor)
        if value is None:
            entry = self.impact.corridors.get(corridor) if self.impact else None
            value = entry.delay_moments(self.minutes) if (
                entry and entry.route in _APPLIED_ROUTES) else (0.0, 0.0)
            self._moments[corridor] = value
        return value

    def vehicle_moments(self, vehicle_id: str) -> tuple[float, float]:
        entry = self.impact.vehicles.get(vehicle_id) if self.impact else None
        if entry and entry.route in _APPLIED_ROUTES:
            return entry.delay_moments(self.minutes)
        return 0.0, 0.0

    def vehicle_unavailable(self, vehicle_id: str) -> bool:
        entry = self.impact.vehicles.get(vehicle_id) if self.impact else None
        return bool(entry and entry.route in _APPLIED_ROUTES
                    and entry.p_unavailable >= self.policy["unavailable_threshold"])

    def _round_trip_h(self, a: str, b: str, corridor_delay_min: float, stops: int) -> float:
        place_a, place_b = self.geo.depot_place(a), self.geo.depot_place(b)
        return (self.hours(place_a, place_b) + self.hours(place_b, place_a)
                + stops * self.handling_h + corridor_delay_min / 60)

    def _edges(self, with_impact=True):
        """Traction edges feasible within the amplitude: navette (1 van) or relay at a hub."""
        edges = {}
        cities = sorted(self.geo.depots)
        for a, b in combinations(cities, 2):
            delay = (self.moments(f"{a}>{b}")[0] + self.moments(f"{b}>{a}")[0]
                     if with_impact else 0.0)
            if self._round_trip_h(a, b, delay, 3) <= self.max_work_h:
                edges[(a, b)] = {"type": "navette", "hub": None}
                continue
            best = None
            for hub in sorted(self.policy["relay_hubs"]):
                if hub in (a, b):
                    continue
                sides = []
                for city in (a, b):
                    side_delay = delay + (self.moments(f"{city}>{hub}")[0]
                                          + self.moments(f"{hub}>{city}")[0]
                                          if with_impact else 0.0)
                    sides.append(self._round_trip_h(city, hub, side_delay, 2) + self.dwell_h)
                if max(sides) <= self.max_work_h and (best is None or max(sides) < best[0]):
                    best = (max(sides), hub)
            if best:
                edges[(a, b)] = {"type": "relais", "hub": best[1]}
        return edges

    def _paths(self, edges):
        """Fewest waves, then fewest km, between every pair of depots (Dijkstra)."""
        cities = sorted(self.geo.depots)
        neighbours = defaultdict(list)
        for a, b in edges:
            km = self.km(self.geo.depot_place(a), self.geo.depot_place(b))
            neighbours[a].append((b, km))
            neighbours[b].append((a, km))
        paths = {}
        for origin in cities:
            best = {origin: (0, 0.0, (origin,))}
            queue = [(0, 0.0, (origin,))]
            while queue:
                hops, km, path = heapq.heappop(queue)
                if best.get(path[-1], (math.inf,))[:2] < (hops, km):
                    continue
                for nxt, step in sorted(neighbours[path[-1]]):
                    candidate = (hops + 1, km + step, path + (nxt,))
                    if nxt not in best or candidate[:2] < best[nxt][:2]:
                        best[nxt] = candidate
                        heapq.heappush(queue, candidate)
            for target, (_, _, path) in best.items():
                paths[(origin, target)] = path
        return paths

    def legs(self, parcel: Parcel, *, base: bool = False) -> list[Leg] | None:
        """Remaining legs; ``base`` uses the network without today's incident (reopening)."""
        origin = self.geo.region(parcel.pickup)
        target = self.geo.region(parcel.delivery)
        depot_o, depot_d = self.geo.depot_place(origin), self.geo.depot_place(target)
        if parcel.state == "EnLivraison" or (parcel.state == "EnTransit" and origin == target):
            return [Leg("delivery", ("local", target), depot_d, parcel.delivery,
                        f"{target}>{target}")]
        if parcel.state == "Enregistre" and origin == target:
            return [Leg("direct", ("local", origin), parcel.pickup, parcel.delivery,
                        f"{origin}>{origin}")]
        path = (self.base_paths if base else self.paths).get((origin, target))
        if path is None:
            return None
        legs = []
        if parcel.state == "Enregistre":
            legs.append(Leg("pickup", ("local", origin), parcel.pickup, depot_o,
                            f"{origin}>{origin}"))
        for a, b in zip(path, path[1:]):
            legs.append(Leg("traction", ("edge", *sorted((a, b))), self.geo.depot_place(a),
                            self.geo.depot_place(b), f"{a}>{b}"))
        legs.append(Leg("delivery", ("local", target), depot_d, parcel.delivery,
                        f"{target}>{target}"))
        return legs

    def wave(self, index: int) -> datetime:
        while index >= len(self.waves):
            self.waves.extend(self._extend())
        return self.waves[index]

    def _extend(self):
        shift = self.policy["shift"]
        day, extra = self.waves[-1].date(), []
        while len(extra) < 20:
            day += timedelta(days=1)
            if day.weekday() in shift["working_weekdays"]:
                extra.append(datetime.combine(day, time(shift["start_hour"]), self.tz))
        return extra

    def p_within_wave(self, leg: Leg, eta: datetime | None = None, vehicles=()) -> float:
        """P(today's leg completes before the end of the wave), with incident delays."""
        eta = eta or self.waves[0] + timedelta(hours=self.policy["shift"]["typical_delivery_offset_h"])
        mean, variance = self.moments(leg.corridor)
        for vehicle in vehicles:
            vehicle_mean, vehicle_var = self.vehicle_moments(vehicle)
            mean, variance = mean + vehicle_mean, variance + vehicle_var
        variance += self.policy["travel_sd_min"]["per_leg"] ** 2
        slack = (self.wave0_end - eta).total_seconds() / 60 - mean
        return 0.5 * (1 + math.erf(slack / math.sqrt(2 * variance)))

    def assess(self, parcel: Parcel, legs, first_wave: int, *, eta=None, vehicles=()):
        """(p_on_time, expected penalty €, eta) — normal ETA with base + impact variance."""
        shift = self.policy["shift"]
        if eta is None or len(legs) > 1:
            eta = self.wave(first_wave + len(legs) - 1) + timedelta(
                hours=shift["typical_delivery_offset_h"])
        if parcel.deadline is None:
            p_late = self.policy["unknown_deadline_p_late"]
            return None, parcel.indemnity_eur * p_late, eta
        sd = self.policy["travel_sd_min"]
        mean, variance = 0.0, 0.0
        for leg in legs:
            leg_mean, leg_var = self.moments(leg.corridor)
            km = self.km(leg.src, leg.dst)
            mean += leg_mean
            variance += leg_var + sd["per_leg"] ** 2 + (sd["per_100_km"] * km / 100) ** 2
        for vehicle in vehicles:
            vehicle_mean, vehicle_var = self.vehicle_moments(vehicle)
            mean += vehicle_mean
            variance += vehicle_var
        deadline_end = datetime.combine(
            parcel.deadline, time(shift["start_hour"]), self.tz,
        ) + timedelta(hours=shift["amplitude_h"])
        slack = (deadline_end - eta).total_seconds() / 60 - mean
        p_on_time = 0.5 * (1 + math.erf(slack / math.sqrt(2 * variance)))
        return p_on_time, (1 - p_on_time) * parcel.indemnity_eur, eta


def _fill(items, cap_m3, cap_kg):
    chosen, m3, kg = [], 0.0, 0.0
    for item in items:
        if item.priority <= 0:
            continue
        if m3 + item.parcel.volume_m3 <= cap_m3 + 1e-9 and kg + item.parcel.weight_kg <= cap_kg:
            chosen.append(item)
            m3 += item.parcel.volume_m3
            kg += item.parcel.weight_kg
    return chosen, m3, kg


def _density(item: Item):
    return (-item.value / max(item.parcel.volume_m3, 1e-4), item.parcel.parcel_id)


def _order(item: Item):
    return item.order


class _Local:
    """Cheapest-insertion mixed tour: deliveries free m³ that pickups reuse (decision 2)."""

    def __init__(self, ctx: _Context, region: str, van: Van, budget_h: float):
        self.ctx, self.region, self.van = ctx, region, van
        self.home = ctx.geo.depot_place(region)
        self.route: list[str] = []
        self.drop = defaultdict(lambda: [0.0, 0.0])
        self.pick = defaultdict(lambda: [0.0, 0.0])
        self.same = defaultdict(lambda: [0.0, 0.0])
        self.start = [0.0, 0.0]
        self.items: list[Item] = []
        self.travel_h = 0.0
        self.parcel_count = 0
        delay = ctx.moments(f"{region}>{region}")[0] + ctx.vehicle_moments(van.vehicle_id)[0]
        self.budget_h = budget_h - 2 * ctx.handling_h - delay / 60
        service = ctx.policy["service_min"]
        self.per_stop_h, self.per_parcel_h = service["per_stop"] / 60, service["per_parcel"] / 60

    def _neighbours(self, route, index):
        prev = route[index - 1] if index > 0 else self.home
        nxt = route[index] if index < len(route) else self.home
        return prev, nxt

    def _insert(self, route, place, lo, hi):
        best = None
        for index in range(lo, hi + 1):
            prev, nxt = self._neighbours(route, index)
            delta = (self.ctx.hours(prev, place) + self.ctx.hours(place, nxt)
                     - self.ctx.hours(prev, nxt))
            if best is None or delta < best[0] - 1e-12:
                best = (delta, index)
        return best

    def _loads_ok(self, route, drop, pick, start, same=None):
        """Load after each stop: deliveries first, then pickups; a same-commune direct parcel
        is picked up before it is delivered, so it adds to the peak at that stop."""
        cap_m3, cap_kg = self.van.capacity_m3 + 1e-9, self.van.capacity_kg + 1e-9
        same = same or {}
        m3, kg = start
        if m3 > cap_m3 or kg > cap_kg:
            return False
        for place in route:
            d, p = drop.get(place, (0, 0)), pick.get(place, (0, 0))
            s = same.get(place, (0, 0))
            m3, kg = m3 - d[0] + p[0], kg - d[1] + p[1]
            if m3 + s[0] > cap_m3 or kg + s[1] > cap_kg:
                return False
        return True

    def try_add(self, item: Item) -> bool:
        leg, parcel = item.leg, item.parcel
        size = (parcel.volume_m3, parcel.weight_kg)
        route, delta = list(self.route), 0.0
        drop = {k: list(v) for k, v in self.drop.items()}
        pick = {k: list(v) for k, v in self.pick.items()}
        same = {k: list(v) for k, v in self.same.items()}
        start = list(self.start)
        new_stops = 0

        def place_in(place, lo, hi):
            nonlocal delta, new_stops
            if place in route:
                return route.index(place)
            cost, index = self._insert(route, place, lo, hi)
            route.insert(index, place)
            delta += cost
            new_stops += 1
            return index

        if leg.kind == "delivery":
            place_in(leg.dst, 0, len(route))
            drop.setdefault(leg.dst, [0.0, 0.0])
            drop[leg.dst][0] += size[0]
            drop[leg.dst][1] += size[1]
            start = [start[0] + size[0], start[1] + size[1]]
        elif leg.kind == "pickup":
            place_in(leg.src, 0, len(route))
            pick.setdefault(leg.src, [0.0, 0.0])
            pick[leg.src][0] += size[0]
            pick[leg.src][1] += size[1]
        else:
            if leg.src == leg.dst:
                place_in(leg.src, 0, len(route))
                same.setdefault(leg.src, [0.0, 0.0])
                same[leg.src][0] += size[0]
                same[leg.src][1] += size[1]
            elif leg.src in route and leg.dst in route and route.index(
                    leg.src) >= route.index(leg.dst):
                return False
            elif leg.dst in route:
                place_in(leg.src, 0, route.index(leg.dst))
            else:
                src = place_in(leg.src, 0, len(route))
                place_in(leg.dst, src + 1, len(route))
            for table, place in ((pick, leg.src), (drop, leg.dst)):
                table.setdefault(place, [0.0, 0.0])
                table[place][0] += size[0]
                table[place][1] += size[1]
        work = (self.travel_h + delta + (len(self.route) + new_stops) * self.per_stop_h
                + (self.parcel_count + 1) * self.per_parcel_h)
        if work > self.budget_h or not self._loads_ok(route, drop, pick, start, same):
            return False
        self.route, self.travel_h, self.start = route, self.travel_h + delta, start
        self.drop = defaultdict(lambda: [0.0, 0.0], drop)
        self.pick = defaultdict(lambda: [0.0, 0.0], pick)
        self.same = defaultdict(lambda: [0.0, 0.0], same)
        self.parcel_count += 1
        self.items.append(item)
        return True

    def _travel(self, route):
        stops = [self.home, *route, self.home]
        return sum(self.ctx.hours(a, b) for a, b in zip(stops, stops[1:]))

    def improve(self, max_rounds=20):
        """2-opt on the stop order, keeping pickup-before-delivery and the load profile."""
        directs = [(i.leg.src, i.leg.dst) for i in self.items if i.leg.kind == "direct"]
        best, best_h = list(self.route), self._travel(self.route)
        for _ in range(max_rounds):
            improved = False
            for i in range(len(best) - 1):
                for j in range(i + 1, len(best)):
                    candidate = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                    hours = self._travel(candidate)
                    if hours >= best_h - 1e-9:
                        continue
                    index = {place: k for k, place in enumerate(candidate)}
                    if any(index[a] >= index[b] for a, b in directs if a != b):
                        continue
                    if self._loads_ok(candidate, self.drop, self.pick, self.start, self.same):
                        best, best_h, improved = candidate, hours, True
            if not improved:
                break
        self.route, self.travel_h = best, best_h


def _local_kind(items):
    kinds = {item.leg.kind for item in items}
    if kinds == {"delivery"}:
        return "livraison"
    if kinds == {"pickup"}:
        return "enlevement"
    return "mixte"


class FleetSolver:
    """plan(parcels, vans, as_of, impact=None, previous=None) -> FleetPlan v1 (a dict)."""

    def __init__(self, geography: Geography, policy: dict | None = None):
        self.geo = geography
        self.policy = policy or load_policy()
        self._accounts = {}

    # ------------------------------------------------------------------ public API
    def plan(self, parcels, vans, as_of: datetime, *, impact=None, previous=None,
             computed_at: datetime | None = None, what_if: bool = True,
             what_if_variable: str | None = None, accounts_at_risk=None,
             baseline: bool = True) -> dict:
        if as_of.tzinfo is None:
            raise ValueError("as_of : date-heure avec fuseau attendue.")
        if isinstance(impact, dict):
            impact = parse_impact_matrix(impact, delay_levels=self.policy["delay_level_minutes"])
        accounts = parse_accounts_at_risk(accounts_at_risk)
        parcels = sorted(parcels, key=lambda p: p.parcel_id)
        vans = sorted(vans, key=lambda v: v.vehicle_id)
        if len({p.parcel_id for p in parcels}) != len(parcels):
            raise ValueError("Identifiants de colis en double.")
        self._accounts = accounts
        plan = self._solve(parcels, vans, as_of, impact, previous)
        if baseline:
            fifo = self._solve(parcels, vans, as_of, impact, previous, priority="fifo")
            keys = ("parcels_planned", "parcels_deferred", "expected_penalty_eur",
                    "expected_retention_loss_eur", "expected_value_lost_eur",
                    "account_value_protected_eur", "km", "co2_kg")
            plan["kpis"]["baseline_fifo"] = {key: fifo["kpis"][key] for key in keys}
            plan["kpis"]["value_gained_vs_fifo_eur"] = round(
                fifo["kpis"]["expected_value_lost_eur"] - plan["kpis"]["expected_value_lost_eur"],
                2)
            fifo_accounts = {a["account_id"]: a for a in fifo["accounts_at_risk"]}
            for account in plan["accounts_at_risk"]:
                other = fifo_accounts[account["account_id"]]
                account["fifo"] = {key: other[key] for key in (
                    "parcels_planned", "value_protected_eur", "expected_value_lost_eur")}
                account["gain_vs_fifo_eur"] = round(
                    other["expected_value_lost_eur"] - account["expected_value_lost_eur"], 2)
        computed = (computed_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        plan = {
            "schema": SCHEMA,
            "computed_at": computed.isoformat().replace("+00:00", "Z"),
            "as_of": as_of.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "inputs_sha256": self._inputs_sha(parcels, vans, as_of, impact, previous, accounts),
            "policy_version": self.policy["policy_version"],
            "requires_human": True,
            "decider": "optimizer",
            **plan,
        }
        plan["what_if"] = self._what_if(
            parcels, vans, as_of, impact, previous, plan, what_if_variable,
        ) if what_if and impact else None
        if plan["what_if"]:
            plan["hypotheses"] = sorted(set(plan["hypotheses"]) | {"HYP-I01"})
        else:
            outcome = {key: plan["kpis"][key] for key in (
                "expected_penalty_eur", "expected_value_lost_eur", "km", "km_cost_eur",
                "parcels_planned", "parcels_deferred")}
            plan["what_if"] = {
                "variable": None, "current_probability": None, "question": None,
                "to_role": None, "if_true": outcome, "if_false": dict(outcome), "stake_eur": 0.0,
                "ask_human": False,
                "reason": "Aucune variable incertaine (0,60 ≤ confiance < 0,85) à confirmer.",
            }
        return plan

    # ------------------------------------------------------------------ internals
    def _inputs_sha(self, parcels, vans, as_of, impact, previous, accounts):
        payload = {
            "parcels": [[p.parcel_id, p.state, p.weight_kg, list(p.dims_cm), p.pickup,
                         p.delivery, p.deadline.isoformat() if p.deadline else None,
                         p.indemnity_eur, p.international, p.account_id] for p in parcels],
            "vans": [[v.vehicle_id, v.depot, v.capacity_kg, v.capacity_m3, v.available]
                     for v in vans],
            "as_of": as_of.astimezone(timezone.utc).isoformat(),
            "impact": impact.raw if impact else None,
            "previous": previous.get("inputs_sha256") if previous else None,
            "accounts_at_risk": [[a.account_id, a.annual_revenue_eur, a.kind,
                                  a.acquisition_cost_eur] for _, a in sorted(accounts.items())],
            "policy": self.policy["policy_version"],
        }
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()

    def _shares(self, parcels):
        """HYP-F17: each at-risk account's retention value split over its active parcels."""
        counts = defaultdict(int)
        for parcel in parcels:
            if parcel.account_id in self._accounts:
                counts[parcel.account_id] += 1
        return {
            parcel.parcel_id: self._accounts[parcel.account_id].retention_value_eur(self.policy)
            / counts[parcel.account_id]
            for parcel in parcels if parcel.account_id in self._accounts
        }

    def _solve(self, parcels, vans, as_of, impact, previous, priority="value"):
        ctx = _Context(self.policy, self.geo, as_of, impact)
        shares = self._shares(parcels)
        entries, items = {}, []
        for parcel in parcels:
            share = shares.get(parcel.parcel_id, 0.0)
            entry = {"parcel_id": parcel.parcel_id, "account_id": parcel.account_id,
                     "path": [], "eta": None,
                     "deadline": parcel.deadline.isoformat() if parcel.deadline else None,
                     "p_on_time": None, "expected_penalty_eur": 0.0,
                     "value_at_stake_eur": round(parcel.indemnity_eur + share, 2),
                     "retention_share_eur": round(share, 2), "status": "deferred",
                     "reason": None, "corridor": None, "next_leg": None,
                     **({"expected_by": parcel.expected_by.isoformat()}
                        if parcel.expected_by else {})}
            entries[parcel.parcel_id] = entry
            reason = too_big_reason(parcel, self.policy)
            if reason:
                entry.update(status="flagged", reason=(
                    f"Hors gabarit Renault Master ({reason}) : signalé au superviseur, jamais "
                    "affecté (AC-022, CON-009)."))
                entry["expected_penalty_eur"] = round(parcel.indemnity_eur, 2)
                continue
            if parcel.international:
                entry["reason"] = ("Destination hors de France : remise à un partenaire, hors "
                                   "périmètre de la flotte (HYP-F13).")
                continue
            if parcel.pickup not in self.geo.coords or parcel.delivery not in self.geo.coords:
                entry["reason"] = "Commune inconnue de la matrice des distances : à géocoder."
                continue
            legs = ctx.legs(parcel)
            corridor = f"{self.geo.region(parcel.pickup)}>{self.geo.region(parcel.delivery)}"
            entry["corridor"] = corridor
            if legs is None:
                legs = ctx.legs(parcel, base=True)
                if legs is None:
                    entry["reason"] = (f"Aucun corridor faisable {corridor}, même sans incident : "
                                       "à arbitrer par la tour de contrôle.")
                    continue
                if legs[0].kind != "pickup":
                    p, pen, eta = ctx.assess(parcel, legs, 1)
                    entry.update(
                        reason=(f"Aucun corridor {corridor} faisable aujourd'hui dans "
                                "l'amplitude (incident) : le colis reste sous la garde du dépôt "
                                "et repart à la réouverture (vague suivante)."),
                        eta=eta.isoformat(), expected_penalty_eur=round(pen, 2),
                        p_on_time=round(p, 4) if p is not None else None, held_for_reopening=True,
                        next_leg=legs[0].kind, legs=[
                            {"kind": leg.kind, "corridor": leg.corridor,
                             "wave": ctx.wave(1 + index).date().isoformat()}
                            for index, leg in enumerate(legs)])
                    continue
            _, pen_today, _ = ctx.assess(parcel, legs, 0)
            _, pen_later, _ = ctx.assess(parcel, legs, 1)
            registered = parcel.registered_at.astimezone(ctx.tz) if (
                parcel.registered_at and parcel.registered_at.tzinfo) else ctx.waves[0]
            age = (ctx.waves[0] - registered).days
            # HYP-F17: serving an at-risk account today protects its share, deferring loses it.
            retention = share * ctx.p_within_wave(legs[0]) if share else 0.0
            value = (pen_later - pen_today + retention
                     + self.policy["age_tiebreak_eur_per_day"] * (1 + age))
            item = Item(parcel, legs, value, corridor)
            if priority == "fifo":
                item.priority = 1.0
                item.order = (registered.timestamp(), parcel.parcel_id)
            else:
                item.priority = value
                item.order = _density(item)
            items.append(item)
        locked, previous_sig = self._lock_previous(previous, ctx, entries, items)
        locked_ids = {mission["vehicle_id"] for mission in locked}
        missions, notes = list(locked), []
        free = defaultdict(list)
        for van in vans:
            if van.vehicle_id in locked_ids:
                continue
            if not van.available or ctx.vehicle_unavailable(van.vehicle_id):
                missions.append(self._reserve(van, "indisponible (matrice d'impact ou saisie)"))
                notes.append((van.vehicle_id, "indisponible"))
                continue
            free[van.depot].append(van)
        missions += self._allocate(ctx, items, free, previous_sig)
        missions.sort(key=lambda m: m["vehicle_id"])
        return self._finish(ctx, missions, items, entries, previous, previous_sig, notes)

    def _lock_previous(self, previous, ctx, entries, items):
        """Decision 3: a van already en route keeps its mission until its next stop."""
        if not previous:
            return [], {}
        signatures, locked = {}, []
        by_id = {item.parcel.parcel_id: item for item in items}
        for mission in previous.get("missions", []):
            signatures[mission["vehicle_id"]] = mission.get("signature")
            stops = mission.get("stops") or []
            if mission.get("kind") == "reserve" or not stops or not stops[0].get("eta"):
                continue
            departure = datetime.fromisoformat(stops[0]["eta"]) + timedelta(hours=ctx.handling_h)
            if departure > ctx.as_of:
                continue
            kept = dict(mission, changed_from_previous=False, locked=True)
            locked.append(kept)
            for stop in stops:
                for parcel_id in stop.get("parcels_in", []) + stop.get("parcels_out", []):
                    item = by_id.pop(parcel_id, None)
                    if item is not None:
                        items.remove(item)
                        item.vehicles = [mission["vehicle_id"]]
                        entries[parcel_id].update(status="planned", path=item.vehicles,
                                                  next_leg=item.leg.kind)
                        p, pen, eta = ctx.assess(item.parcel, item.legs, 0,
                                                 vehicles=item.vehicles)
                        entries[parcel_id].update(
                            p_on_time=round(p, 4) if p is not None else None,
                            expected_penalty_eur=round(pen, 2), eta=eta.isoformat())
        return locked, signatures

    def _reserve(self, van, why=None):
        return {"vehicle_id": van.vehicle_id, "depot": van.depot, "kind": "reserve",
                "stops": [], "km": 0.0, "co2_kg": 0.0, "fill_max_m3": 0.0, "fill_max_kg": 0.0,
                "changed_from_previous": False, "signature": "reserve",
                **({"reason": why} if why else {})}

    def _allocate(self, ctx, items, free, previous_sig):
        pools = defaultdict(list)
        for item in items:
            pools[item.leg.resource].append(item)
        for pool in pools.values():
            pool.sort(key=_order)
        options = {}
        for (a, b), edge in sorted(ctx.edges.items()):
            if pools.get(("edge", a, b)):
                options[(edge["type"], a, b)] = None
        for resource in sorted(pools):
            if resource[0] == "local":
                options[("local", resource[1])] = None
        missions = []
        bonus = self.policy["stability_bonus_eur"]
        while True:
            best = None
            for key in sorted(options):
                needs = self._needs(key)
                if key[0] == "relais" and not all(free.get(city) for city in needs):
                    continue
                if key[0] != "relais" and not any(free.get(city) for city in needs):
                    continue
                if options[key] is None:
                    options[key] = self._evaluate(ctx, key, pools, free)
                value, built = options[key]
                if not built or value <= 0:
                    continue
                signature = "|".join(key)
                stable = any(previous_sig.get(van.vehicle_id) == signature
                             for city in needs for van in free.get(city, []))
                score = value + (bonus if stable else 0.0)
                if best is None or score > best[0] + 1e-9:
                    best = (score, key, built)
            if best is None:
                break
            _, key, built = best
            missions += self._commit(ctx, key, built, pools, free, previous_sig)
            options[key] = None
        for city in sorted(free):
            missions += [self._reserve(van) for van in free[city]]
        return missions

    @staticmethod
    def _needs(key):
        return [key[1]] if key[0] == "local" else [key[1], key[2]]

    def _pick_van(self, city, free, signature, previous_sig):
        vans = free[city]
        for van in vans:
            if previous_sig.get(van.vehicle_id) == signature:
                return van
        return vans[0]

    def _evaluate(self, ctx, key, pools, free):
        van_spec = self.policy["van"]
        if key[0] == "local":
            pool = pools.get(("local", key[1]), [])
            probe = Van("probe", key[1], van_spec["capacity_kg"], van_spec["capacity_m3"])
            tour = _Local(ctx, key[1], probe, ctx.budget_h)
            for item in pool:
                if item.priority > 0:
                    tour.try_add(item)
            return sum(item.priority for item in tour.items), tour
        kind, a, b = key
        pool = pools.get(("edge", a, b), [])
        forward = [item for item in pool if item.leg.corridor == f"{a}>{b}"]
        backward = [item for item in pool if item.leg.corridor == f"{b}>{a}"]
        cap = (van_spec["capacity_m3"], van_spec["capacity_kg"])
        ab, _, _ = _fill(forward, *cap)
        ba, _, _ = _fill(backward, *cap)
        value = sum(item.priority for item in ab + ba)
        return (value / 2 if kind == "relais" else value), (ab, ba)

    def _commit(self, ctx, key, built, pools, free, previous_sig):
        signature = "|".join(key)
        if key[0] == "local":
            van = self._pick_van(key[1], free, signature, previous_sig)
            free[key[1]].remove(van)
            tour = _Local(ctx, key[1], van, ctx.budget_h)
            for item in built.items:
                tour.try_add(item)
            tour.improve()
            pool = pools[("local", key[1])]
            for item in tour.items:
                pool.remove(item)
            return [self._local_mission(ctx, tour, signature)]
        kind, a, b = key
        ab, ba = built
        pool = pools[("edge", a, b)]
        for item in ab + ba:
            pool.remove(item)
        if kind == "navette":
            home = a if len(free.get(a, [])) >= len(free.get(b, [])) else b
            if not free.get(home):
                home = b if home == a else a
            van = self._pick_van(home, free, signature, previous_sig)
            free[home].remove(van)
            return [self._navette(ctx, van, a, b, ab, ba, signature)]
        van_a = self._pick_van(a, free, signature, previous_sig)
        free[a].remove(van_a)
        van_b = self._pick_van(b, free, signature, previous_sig)
        free[b].remove(van_b)
        return self._relay(ctx, van_a, van_b, ctx.edges[(a, b)]["hub"], ab, ba, signature)

    def _co2(self, km):
        co2 = self.policy["co2"]
        return round(km * co2["l_per_100km"] / 100 * co2["kgco2e_per_l"], 2)

    @staticmethod
    def _ids(items):
        return sorted(item.parcel.parcel_id for item in items)

    def _local_mission(self, ctx, tour: _Local, signature):
        van, home = tour.van, tour.home
        start = ctx.waves[0]
        clock = start + timedelta(hours=ctx.handling_h)
        deliveries = [i for i in tour.items if i.leg.kind == "delivery"]
        stops = [{"seq": 1, "kind": "depot", "place": home, "eta": start.isoformat(),
                  "parcels_in": self._ids(deliveries), "parcels_out": [], "relay_with": None}]
        by_drop, by_pick, by_same = defaultdict(list), defaultdict(list), defaultdict(list)
        for item in tour.items:
            if item.leg.kind == "direct" and item.leg.src == item.leg.dst:
                by_same[item.leg.dst].append(item)
            elif item.leg.kind in ("delivery", "direct"):
                by_drop[item.leg.dst].append(item)
            if item.leg.kind in ("pickup", "direct"):
                by_pick[item.leg.src].append(item)
        prev, km = home, 0.0
        m3, kg = sum(i.parcel.volume_m3 for i in deliveries), sum(
            i.parcel.weight_kg for i in deliveries)
        fill_m3, fill_kg = m3, kg
        for place in tour.route:
            clock += timedelta(hours=ctx.hours(prev, place))
            km += ctx.km(prev, place)
            for kind, group in (("delivery", by_drop[place]), ("pickup", by_pick[place]),
                                ("delivery", by_same[place])):
                if not group:
                    continue
                stop = {"seq": len(stops) + 1, "kind": kind, "place": place,
                        "eta": clock.isoformat(), "relay_with": None,
                        "parcels_in": self._ids(group) if kind == "pickup" else [],
                        "parcels_out": self._ids(group) if kind == "delivery" else []}
                stops.append(stop)
                sign = -1 if kind == "delivery" else 1
                m3 += sign * sum(i.parcel.volume_m3 for i in group)
                kg += sign * sum(i.parcel.weight_kg for i in group)
                fill_m3, fill_kg = max(fill_m3, m3), max(fill_kg, kg)
                for item in group:
                    if kind == "delivery":
                        item.leg_eta = clock
                    item.vehicles = [van.vehicle_id]
            clock += timedelta(hours=tour.per_stop_h + tour.per_parcel_h * (
                len(by_drop[place]) + len(by_pick[place]) + len(by_same[place])))
            prev = place
        clock += timedelta(hours=ctx.hours(prev, home))
        km += ctx.km(prev, home)
        pickups = [i for i in tour.items if i.leg.kind == "pickup"]
        for item in pickups:
            item.leg_eta = clock
        stops.append({"seq": len(stops) + 1, "kind": "depot", "place": home,
                      "eta": clock.isoformat(), "parcels_in": [],
                      "parcels_out": self._ids(pickups), "relay_with": None})
        return {"vehicle_id": van.vehicle_id, "depot": van.depot,
                "kind": _local_kind(tour.items), "stops": stops, "km": round(km, 1),
                "co2_kg": self._co2(km), "fill_max_m3": round(fill_m3, 3),
                "fill_max_kg": round(fill_kg, 1), "changed_from_previous": False,
                "signature": signature}

    def _navette(self, ctx, van, a, b, ab, ba, signature):
        home, away = (a, b) if van.depot == a else (b, a)
        outbound, inbound = (ab, ba) if home == a else (ba, ab)
        place_h, place_w = ctx.geo.depot_place(home), ctx.geo.depot_place(away)
        start = ctx.waves[0]
        arrive = start + timedelta(hours=ctx.handling_h + ctx.hours(place_h, place_w))
        back = arrive + timedelta(hours=ctx.handling_h + ctx.hours(place_w, place_h))
        for item in outbound:
            item.vehicles, item.leg_eta = [van.vehicle_id], arrive
        for item in inbound:
            item.vehicles, item.leg_eta = [van.vehicle_id], back
        km = 2 * ctx.km(place_h, place_w)
        stops = [
            {"seq": 1, "kind": "depot", "place": place_h, "eta": start.isoformat(),
             "parcels_in": self._ids(outbound), "parcels_out": [], "relay_with": None},
            {"seq": 2, "kind": "depot", "place": place_w, "eta": arrive.isoformat(),
             "parcels_in": self._ids(inbound), "parcels_out": self._ids(outbound),
             "relay_with": None},
            {"seq": 3, "kind": "depot", "place": place_h, "eta": back.isoformat(),
             "parcels_in": [], "parcels_out": self._ids(inbound), "relay_with": None},
        ]
        return self._edge_mission(van, "navette", stops, km, outbound, inbound, signature)

    def _edge_mission(self, van, kind, stops, km, outbound, inbound, signature):
        fill = max(sum(i.parcel.volume_m3 for i in outbound),
                   sum(i.parcel.volume_m3 for i in inbound))
        fill_kg = max(sum(i.parcel.weight_kg for i in outbound),
                      sum(i.parcel.weight_kg for i in inbound))
        return {"vehicle_id": van.vehicle_id, "depot": van.depot, "kind": kind,
                "stops": stops, "km": round(km, 1), "co2_kg": self._co2(km),
                "fill_max_m3": round(fill, 3), "fill_max_kg": round(fill_kg, 1),
                "changed_from_previous": False, "signature": signature}

    def _relay(self, ctx, van_a, van_b, hub, ab, ba, signature):
        """Two vans meet at a hub and swap loads: a two-step custody transfer each way."""
        hub_place = ctx.geo.depot_place(hub)
        start = ctx.waves[0]
        places = {van.vehicle_id: ctx.geo.depot_place(van.depot) for van in (van_a, van_b)}
        arrivals = [start + timedelta(hours=ctx.handling_h + ctx.hours(places[v.vehicle_id],
                                                                         hub_place))
                    for v in (van_a, van_b)]
        meet = max(arrivals)
        leave = meet + timedelta(hours=ctx.dwell_h)
        missions = []
        for van, other, outbound, inbound in ((van_a, van_b, ab, ba), (van_b, van_a, ba, ab)):
            home = places[van.vehicle_id]
            back = leave + timedelta(hours=ctx.hours(hub_place, home))
            for item in outbound:
                item.vehicles = [van.vehicle_id, other.vehicle_id]
            for item in inbound:
                item.leg_eta = back
            stops = [
                {"seq": 1, "kind": "depot", "place": home, "eta": start.isoformat(),
                 "parcels_in": self._ids(outbound), "parcels_out": [], "relay_with": None},
                {"seq": 2, "kind": "relay_meet", "place": hub_place, "eta": meet.isoformat(),
                 "parcels_in": self._ids(inbound), "parcels_out": self._ids(outbound),
                 "relay_with": other.vehicle_id},
                {"seq": 3, "kind": "depot", "place": home, "eta": back.isoformat(),
                 "parcels_in": [], "parcels_out": self._ids(inbound), "relay_with": None},
            ]
            km = 2 * ctx.km(home, hub_place)
            missions.append(self._edge_mission(van, "relais", stops, km, outbound, inbound,
                                               signature))
        return missions

    def _finish(self, ctx, missions, items, entries, previous, previous_sig, notes):
        deferred, p_wave = [], {}
        for item in items:
            entry = entries[item.parcel.parcel_id]
            entry["next_leg"] = item.leg.kind
            if item.vehicles:
                p, pen, eta = ctx.assess(item.parcel, item.legs, 0, eta=item.leg_eta,
                                         vehicles=item.vehicles)
                p_wave[item.parcel.parcel_id] = ctx.p_within_wave(
                    item.leg, item.leg_eta, item.vehicles)
                entry.update(status="planned", path=item.vehicles)
            else:
                p, pen, eta = ctx.assess(item.parcel, item.legs, 1)
                resource = item.leg.resource
                where = (f"tournée locale {resource[1]}" if resource[0] == "local"
                         else f"traction {resource[1]}–{resource[2]}")
                entry["reason"] = (f"Capacité de la vague épuisée ({where}) : reporté à la vague "
                                   f"suivante ; valeur en jeu évitée {item.value:.2f} €.")
                deferred.append(item)
            entry.update(p_on_time=round(p, 4) if p is not None else None,
                         expected_penalty_eur=round(pen, 2), eta=eta.isoformat())
            first = 0 if item.vehicles else 1
            entry["legs"] = [
                {"kind": leg.kind, "corridor": leg.corridor,
                 "wave": ctx.wave(first + index).date().isoformat()}
                for index, leg in enumerate(item.legs)
            ]
        parcels = [entries[key] for key in sorted(entries)]
        retention_loss, protected = 0.0, 0.0
        by_account = defaultdict(lambda: {"parcels_active": 0, "parcels_planned": 0,
                                          "parcels_deferred": 0, "parcels_flagged": 0,
                                          "value_protected_eur": 0.0,
                                          "expected_value_lost_eur": 0.0})
        for entry in parcels:
            share = entry["retention_share_eur"]
            lost = share * (1 - p_wave.get(entry["parcel_id"], 1.0)) if (
                entry["status"] == "planned") else share
            entry["expected_value_lost_eur"] = round(entry["expected_penalty_eur"] + lost, 2)
            retention_loss += lost
            if entry["account_id"] in self._accounts:
                stats = by_account[entry["account_id"]]
                stats["parcels_active"] += 1
                stats[f"parcels_{entry['status']}"] += 1
                stats["value_protected_eur"] += share - lost
                stats["expected_value_lost_eur"] += entry["expected_value_lost_eur"]
                protected += share - lost
        accounts = []
        for account_id, account in sorted(self._accounts.items()):
            stats = by_account[account_id]
            accounts.append({
                "account_id": account_id, "name": account.name, "signal": account.signal,
                "retention_value_eur": round(account.retention_value_eur(self.policy), 2),
                **{key: round(value, 2) if isinstance(value, float) else value
                   for key, value in stats.items()},
            })
        # Corridor closed today: hold at the depot, rank for the reopening by value at stake.
        held = sorted((e for e in parcels if e.get("held_for_reopening")),
                      key=lambda e: (-e["value_at_stake_eur"], e["parcel_id"]))
        for rank, entry in enumerate(held, 1):
            entry["reopening_rank"] = rank
        notices = 0
        for entry in parcels:
            account = self._accounts.get(entry["account_id"])
            if account and entry["status"] != "planned":
                notices += 1
                when = (entry["eta"] or "")[:10] or "à confirmer"
                entry["proactive_notice"] = {
                    "to_role": "Relation client",
                    "message": (f"Compte à risque {account.name} : le colis {entry['parcel_id']} "
                                f"ne part pas dans cette vague ; arrivée estimée {when}. "
                                "Prévenir le client avant sa relance (aucun envoi automatique)."),
                }
        for account in accounts:
            account["held_for_reopening"] = sum(
                1 for e in held if e["account_id"] == account["account_id"])
        active = [m for m in missions if m["kind"] != "reserve"]
        km = sum(m["km"] for m in missions)
        cap = self.policy["van"]["capacity_m3"]
        penalty = sum(e["expected_penalty_eur"] for e in parcels)
        kpis = {
            "parcels_planned": sum(e["status"] == "planned" for e in parcels),
            "parcels_deferred": sum(e["status"] == "deferred" for e in parcels),
            "flagged_too_big": sum(e["status"] == "flagged" for e in parcels),
            "same_region_direct": sum(1 for e in parcels
                                      if e["status"] == "planned" and e["next_leg"] == "direct"),
            "relays": sum(1 for m in missions for s in m["stops"]
                          if s["kind"] == "relay_meet") // 2,
            "expected_penalty_eur": round(penalty, 2),
            "expected_retention_loss_eur": round(retention_loss, 2),
            "expected_value_lost_eur": round(penalty + retention_loss, 2),
            "account_value_protected_eur": round(protected, 2),
            "held_for_reopening": len(held),
            "proactive_notices": notices,
            "km": round(km, 1),
            "km_cost_eur": round(km * self.policy["cost_eur_per_km"], 2),
            "co2_kg": round(sum(m["co2_kg"] for m in missions), 2),
            "fill_rate_m3": round(sum(m["fill_max_m3"] for m in active) / (cap * len(active)), 3)
            if active else 0.0,
            "vans_active": len(active),
            "vans_reserve": len(missions) - len(active),
        }
        diff = self._diff(ctx, missions, previous, previous_sig, notes)
        return {
            "hypotheses": sorted(self.policy["hypotheses"]),
            "wave_start": ctx.waves[0].isoformat(),
            "missions": missions,
            "parcels": parcels,
            "kpis": kpis,
            "accounts_at_risk": accounts,
            "m3_value_by_corridor": self._m3_values(deferred),
            "diff": diff,
        }

    @staticmethod
    def _m3_values(deferred):
        """HYP-F15: penalty avoided by one more m³ — fractional knapsack on deferred parcels."""
        by_corridor = defaultdict(list)
        for item in deferred:
            by_corridor[item.corridor].append(item)
        values = {}
        for corridor in sorted(by_corridor):
            room, value = 1.0, 0.0
            for item in sorted(by_corridor[corridor], key=_density):
                if room <= 0 or item.value <= 0:
                    break
                share = min(1.0, room / max(item.parcel.volume_m3, 1e-4))
                value += share * item.value
                room -= share * item.parcel.volume_m3
            values[corridor] = round(value, 2)
        return values

    @staticmethod
    def _diff(ctx, missions, previous, previous_sig, notes):
        diff = [{"vehicle_id": vehicle, "change": f"Véhicule {why} : mission retirée, en réserve."}
                for vehicle, why in notes]
        if not previous:
            return diff
        before = {m["vehicle_id"]: m for m in previous.get("missions", [])}
        for mission in missions:
            old = before.get(mission["vehicle_id"])
            if mission.get("locked"):
                next_stop = next((s for s in mission["stops"]
                                  if datetime.fromisoformat(s["eta"]) > ctx.as_of), None)
                alert = ("Signalé indisponible par la matrice d'impact. "
                         if ctx.vehicle_unavailable(mission["vehicle_id"]) else "")
                diff.append({"vehicle_id": mission["vehicle_id"], "change": (
                    f"{alert}En route : mission maintenue ; une modification ne prendra effet "
                    f"qu'au prochain arrêt ({next_stop['place'] if next_stop else 'dépôt'}) "
                    "après validation du superviseur.")})
                continue
            parcels_now = {pid for s in mission["stops"] for pid in s["parcels_in"]}
            parcels_old = {pid for s in (old or {}).get("stops", []) for pid in s["parcels_in"]}
            if old is None or old.get("signature") != mission["signature"]:
                mission["changed_from_previous"] = True
                was = old.get("signature") if old else "aucune"
                diff.append({"vehicle_id": mission["vehicle_id"],
                             "change": f"Mission {was} → {mission['signature']}."})
            elif parcels_now != parcels_old:
                mission["changed_from_previous"] = True
                diff.append({"vehicle_id": mission["vehicle_id"], "change": (
                    f"Même mission {mission['signature']} : +{len(parcels_now - parcels_old)} "
                    f"colis, −{len(parcels_old - parcels_now)} colis.")})
        return diff

    def _branches(self, parcels, vans, as_of, impact, previous, variable):
        outcomes = {}
        for label, forced in (("if_true", 1.0), ("if_false", 0.0)):
            solved = self._solve(parcels, vans, as_of, impact.with_value(variable, forced),
                                 previous)
            outcomes[label] = {key: solved["kpis"][key] for key in (
                "expected_penalty_eur", "expected_value_lost_eur", "km", "km_cost_eur",
                "parcels_planned", "parcels_deferred")}
        value_gap = abs(outcomes["if_true"]["expected_value_lost_eur"]
                        - outcomes["if_false"]["expected_value_lost_eur"])
        km_gap = abs(outcomes["if_true"]["km_cost_eur"] - outcomes["if_false"]["km_cost_eur"])
        return outcomes, value_gap, km_gap

    def _what_if(self, parcels, vans, as_of, impact, previous, plan, variable=None):
        """Decision 5: ONE closed question, on the uncertain variable whose answer moves the
        plan the most (value of information). A caller may force the variable.

        Candidates: corridor ``p_affected`` / vehicle ``p_unavailable`` variables that the
        impact matrix asks humans about, or ``human_validates`` entries whose probability is
        in the uncertain band [0,60 ; 0,85). Ties: asked first, then closest to 0.5, then name.
        """
        asked = [q.get("variable") for q in impact.questions]
        band = self.policy["uncertain_band"]
        candidates = []
        for section, entries in (("corridors", impact.corridors), ("vehicles", impact.vehicles)):
            for key, entry in sorted(entries.items()):
                attribute = "p_unavailable" if section == "vehicles" and entry.p_unavailable > 0 \
                    else "p_affected"
                name = f"{section}[{key}].{attribute}"
                probability = getattr(entry, attribute)
                uncertain = (entry.route == "human_validates"
                             and band[0] <= probability < band[1])
                if variable and name != variable:
                    continue
                if not variable and name not in asked and not uncertain:
                    continue
                candidates.append((0 if name in asked else 1, abs(probability - 0.5), name,
                                   probability))
        if not candidates:
            return None
        evaluated = []
        for rank, uncertainty, name, value in sorted(candidates):
            outcomes, value_gap, km_gap = self._branches(
                parcels, vans, as_of, impact, previous, name)
            evaluated.append((-(value_gap + km_gap), rank, uncertainty, name, value, outcomes,
                              value_gap, km_gap))
        _, _, _, variable, value, outcomes, penalty_gap, km_gap = min(evaluated)
        stake = penalty_gap + km_gap
        question = next((q for q in impact.questions if q.get("variable") == variable), {})
        subject = variable.split("[", 1)[1].split("]", 1)[0]
        default_question = (
            f"La circulation des véhicules R4T est-elle perturbée aujourd'hui sur {subject} ?"
            if variable.startswith("corridors[")
            else f"Le véhicule {subject} est-il indisponible aujourd'hui ?")
        return {
            "variable": variable,
            "current_probability": value,
            "question": question.get("question") or default_question,
            "to_role": question.get("to_role", "Tour de contrôle"),
            **outcomes,
            "stake_eur": round(stake, 2),
            "stake_breakdown_eur": {"value_at_stake": round(penalty_gap, 2),
                                    "km_cost": round(km_gap, 2)},
            "candidates": [{"variable": item[3], "stake_eur": round(-item[0], 2)}
                           for item in sorted(evaluated)],
            "ask_human": stake >= self.policy["what_if_min_stake_eur"],
        }


def plan_fleet(parcels, vans, as_of, *, geography, impact=None, previous=None, policy=None,
               computed_at=None, what_if=True, what_if_variable=None,
               accounts_at_risk=None) -> dict:
    """Convenience entry point: FleetPlan v1 for the wave at ``as_of``."""
    return FleetSolver(geography, policy).plan(
        parcels, vans, as_of, impact=impact, previous=previous, computed_at=computed_at,
        what_if=what_if, what_if_variable=what_if_variable, accounts_at_risk=accounts_at_risk,
    )
