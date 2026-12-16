"""Bounded multi-start 3D packing primitives, independent of seasonal policy."""
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from itertools import permutations

from .models import Parcel


def grams(kg: float) -> int:
    return int((Decimal(str(kg)) * 1000).to_integral_value(rounding=ROUND_CEILING))


def capacity_grams(kg: float) -> int:
    return int((Decimal(str(kg)) * 1000).to_integral_value(rounding=ROUND_FLOOR))


def volume(parcel: Parcel) -> int:
    return parcel.length_cm * parcel.width_cm * parcel.height_cm


def orientations(parcel: Parcel) -> list[tuple[int, int, int]]:
    original = (parcel.length_cm, parcel.width_cm, parcel.height_cm)
    if not parcel.can_rotate:
        return [original]
    allowed = (list(permutations(original)) if parcel.can_tilt else
               [original, (parcel.width_cm, parcel.length_cm, parcel.height_cm)])
    return list(dict.fromkeys(allowed))


@dataclass
class Box:
    parcel: Parcel
    x: int
    y: int
    z: int
    length: int
    width: int
    height: int
    supports: tuple[str, ...] = ()
    ancestors: frozenset[str] = field(default_factory=frozenset)
    above_g: int = 0

    @property
    def can_support(self) -> bool:
        # A permitted tilt does not certify the side wall's load capacity.
        return self.parcel.stackable and self.height == self.parcel.height_cm

    def serialize(self, priority: int) -> dict:
        return {
            "id": self.parcel.id, "x": self.x, "y": self.y, "z": self.z,
            "length": self.length, "width": self.width, "height": self.height,
            "weight_kg": self.parcel.weight_kg, "stop": self.parcel.stop,
            "priority": priority, "fragile": self.parcel.fragile,
            "stackable": self.can_support,
            "tilted": self.height != self.parcel.height_cm,
            "supported_load_kg": self.above_g / 1000,
            "max_supported_load_kg": self.parcel.max_supported_load_kg if self.can_support else 0,
            "supports": list(self.supports),
        }


def overlap(a: int, length_a: int, b: int, length_b: int) -> int:
    return max(0, min(a + length_a, b + length_b) - max(a, b))


def intersects(a: Box, b: Box) -> bool:
    return (overlap(a.x, a.length, b.x, b.length) > 0
            and overlap(a.y, a.width, b.y, b.width) > 0
            and overlap(a.z, a.height, b.z, b.height) > 0)


def support(box: Box, placed: list[Box]) -> tuple[tuple[str, ...], frozenset[str]] | None:
    if box.z == 0:
        return (), frozenset()
    contacts = [b for b in placed if b.z + b.height == box.z
                and overlap(box.x, box.length, b.x, b.length) > 0
                and overlap(box.y, box.width, b.y, b.width) > 0]
    if not contacts or any(not b.can_support for b in contacts):
        return None
    covered = sum(overlap(box.x, box.length, b.x, b.length)
                  * overlap(box.y, box.width, b.y, b.width) for b in contacts)
    # Top faces at the same elevation do not overlap in a valid packing.
    # Requiring 100% coverage forbids floating boxes and all overhangs.
    if covered != box.length * box.width:
        return None
    ancestors = frozenset().union(
        *(b.ancestors | {b.parcel.id} for b in contacts))
    # Conservative: each supporting ancestor must bear the ENTIRE added mass,
    # not a guessed proportional load split. Count shared ancestors only once.
    if any(b.above_g + grams(box.parcel.weight_kg)
           > capacity_grams(b.parcel.max_supported_load_kg)
           for b in placed if b.parcel.id in ancestors):
        return None
    return tuple(b.parcel.id for b in contacts), ancestors


def delivery_compatible(box: Box, placed: list[Box]) -> bool:
    # Conservative model: straight extraction through the rear, no temporary
    # unloading of another customer's parcel and no lateral/vertical manoeuvre.
    for other in placed:
        if other.parcel.id in box.ancestors and other.parcel.stop < box.parcel.stop:
            return False
        if (overlap(box.y, box.width, other.y, other.width)
                and overlap(box.z, box.height, other.z, other.height)):
            if box.x + box.length <= other.x and box.parcel.stop < other.parcel.stop:
                return False
            if other.x + other.length <= box.x and other.parcel.stop < box.parcel.stop:
                return False
    return True


def pack(parcels: list[Parcel], vehicle: dict, compact: bool,
         stacking: bool = True, door_first: bool = False) -> tuple[list[Box], list[Parcel]]:
    placed: list[Box] = []
    excluded = []
    points = {(0, 0, 0)}
    left_edges = {(vehicle["length_cm"], 0, 0)}
    used_g = 0
    for parcel in parcels:
        if used_g + grams(parcel.weight_kg) > capacity_grams(vehicle["payload_kg"]):
            excluded.append(parcel)
            continue
        candidates = points
        if door_first:
            candidates = points | {
                (x - length, y, z) for x, y, z in left_edges
                for length, _, _ in orientations(parcel) if x >= length
            }
        direction = -1 if door_first else 1
        positions = sorted(candidates, key=(lambda p: (direction * p[0], p[1], p[2]))
                           if compact else (lambda p: (p[2], direction * p[0], p[1])))
        chosen = None
        for x, y, z in positions:
            if z and not stacking:
                continue
            for length, width, height in orientations(parcel):
                if (x + length > vehicle["length_cm"]
                        or y + width > vehicle["width_cm"]
                        or z + height > vehicle["height_cm"]):
                    continue
                box = Box(parcel, x, y, z, length, width, height)
                if any(intersects(box, b) for b in placed):
                    continue
                supported = support(box, placed)
                if supported is not None:
                    box.supports, box.ancestors = supported
                    if delivery_compatible(box, placed):
                        chosen = box
                        break
            if chosen:
                break
        if chosen is None:
            excluded.append(parcel)
            continue
        for b in placed:
            if b.parcel.id in chosen.ancestors:
                b.above_g += grams(parcel.weight_kg)
        placed.append(chosen)
        left_edges.add((chosen.x, chosen.y, chosen.z))
        used_g += grams(parcel.weight_kg)
        points.update((
            (chosen.x + chosen.length, chosen.y, chosen.z),
            (chosen.x, chosen.y + chosen.width, chosen.z),
            (chosen.x, chosen.y, chosen.z + chosen.height),
        ))
        points = {p for p in points
                  if p[0] < vehicle["length_cm"] and p[1] < vehicle["width_cm"]
                  and p[2] < vehicle["height_cm"]
                  and not any(b.x <= p[0] < b.x + b.length
                              and b.y <= p[1] < b.y + b.width
                              and b.z <= p[2] < b.z + b.height for b in placed)}
    return placed, excluded


def loading_sequence(boxes: list[Box]) -> list[str] | None:
    # Origin x=0 is the cab. Place supports before supported boxes, and boxes
    # deeper in the vehicle before boxes that obstruct them on the rear-door axis.
    predecessors = {b.parcel.id: set(b.supports) for b in boxes}
    for a in boxes:
        for b in boxes:
            if (a.x + a.length <= b.x
                    and overlap(a.y, a.width, b.y, b.width)
                    and overlap(a.z, a.height, b.z, b.height)):
                predecessors[b.parcel.id].add(a.parcel.id)
    order: list[str] = []
    while len(order) < len(boxes):
        ready = [b for b in boxes if b.parcel.id not in order
                 and predecessors[b.parcel.id].issubset(order)]
        if not ready:
            return None
        chosen = min(ready, key=lambda b: (b.x, b.z, b.y, b.parcel.id))
        order.append(chosen.parcel.id)
    return order


def unloading_sequence(boxes: list[Box]) -> list[str] | None:
    remaining = list(boxes)
    order = []
    while remaining:
        stop = min(b.parcel.stop for b in remaining)
        accessible = [
            a for a in remaining if a.parcel.stop == stop and not any(
                a.parcel.id in b.ancestors or a.parcel.id in b.supports
                or (a.x + a.length <= b.x
                    and overlap(a.y, a.width, b.y, b.width)
                    and overlap(a.z, a.height, b.z, b.height))
                for b in remaining if b is not a)
        ]
        if not accessible:
            return None
        chosen = min(accessible, key=lambda b: (-b.x, -b.z, b.y, b.parcel.id))
        remaining.remove(chosen)
        order.append(chosen.parcel.id)
    return order
