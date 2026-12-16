"""Places, regions and travel times: offline and deterministic (HYP-F01, HYP-F06)."""

from __future__ import annotations

import json
import math
import unicodedata
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "docs" / "donnees"


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return "".join(char for char in plain.casefold() if char.isalnum())


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0 * math.asin(math.sqrt(h))


class Geography:
    """Commune centres, a road matrix (Azure Maps results) and the nearest-depot regions."""

    def __init__(self, coords, road_km, depots, *, detour_factor=1.3, detour_factor_long=None,
                 detour_long_from_km=100.0):
        if not depots:
            raise ValueError("Au moins un dépôt est requis.")
        self.coords = {key: (float(lat), float(lon)) for key, (lat, lon) in coords.items()}
        self.road_km = {key: float(value) for key, value in road_km.items()}
        self.depots = dict(sorted(depots.items()))
        for city, place in self.depots.items():
            if place not in self.coords:
                raise ValueError(f"Dépôt {city} : coordonnées inconnues pour {place}.")
        self.detour_factor = float(detour_factor)
        self.detour_factor_long = float(detour_factor_long or detour_factor)
        self.detour_long_from_km = float(detour_long_from_km)
        self._folded = {}
        for key in sorted(self.coords):
            cp, _, name = key.partition("|")
            self._folded.setdefault((cp, _fold(name)), key)
            self._folded.setdefault((cp, ""), key)
        self._regions: dict[str, str] = {}
        self._km: dict[tuple[str, str], tuple[float, str]] = {}

    @classmethod
    def from_files(cls, depots=None, *, communes=None, distances=None, detour_factor=1.3,
                   detour_factor_long=None, detour_long_from_km=100.0, policy=None):
        if policy is not None:
            depots = policy["depots"]
            detour_factor = policy["detour_factor"]
            detour_factor_long = policy.get("detour_factor_long")
            detour_long_from_km = policy.get("detour_long_from_km", detour_long_from_km)
        communes_path = Path(communes) if communes else DATA_DIR / "communes.json"
        distances_path = Path(distances) if distances else DATA_DIR / "distances-routieres.json"
        with communes_path.open(encoding="utf-8") as stream:
            raw = json.load(stream)["communes"]
        with distances_path.open(encoding="utf-8") as stream:
            matrix = json.load(stream)
        coords = {key: (value["lat"], value["lon"]) for key, value in raw.items()}
        for key, value in matrix.get("communes", {}).items():
            if isinstance(value, dict) and "lat" in value:
                coords.setdefault(key, (value["lat"], value["lon"]))
        return cls(coords, matrix["road_km"], depots, detour_factor=detour_factor,
                   detour_factor_long=detour_factor_long, detour_long_from_km=detour_long_from_km)

    def resolve(self, cp: str, commune: str) -> str | None:
        """Return the known place key for a postcode and commune (case/accents tolerant)."""
        cp = (cp or "").strip()
        key = f"{cp}|{(commune or '').strip()}"
        if key in self.coords:
            return key
        return self._folded.get((cp, _fold(commune or ""))) or self._folded.get((cp, ""))

    def km(self, a: str, b: str) -> tuple[float, str]:
        """Road km and its source: 'azure_maps' matrix or 'haversine_x_detour' (HYP-F06)."""
        if a == b:
            return 0.0, "same_place"
        pair = (a, b) if a <= b else (b, a)
        cached = self._km.get(pair)
        if cached is None:
            road = self.road_km.get(f"{a}>{b}")
            road = self.road_km.get(f"{b}>{a}") if road is None else road
            if road is not None:
                cached = (road, "azure_maps")
            else:
                crow = haversine_km(self.coords[a], self.coords[b])
                factor = (self.detour_factor_long if crow >= self.detour_long_from_km
                          else self.detour_factor)
                cached = (round(crow * factor, 1), "haversine_x_detour")
            self._km[pair] = cached
        return cached

    def region(self, place: str) -> str:
        """Region = nearest depot city, by crow distance between commune centres."""
        region = self._regions.get(place)
        if region is None:
            point = self.coords[place]
            region = min(
                self.depots, key=lambda city: (haversine_km(point, self.coords[self.depots[city]]),
                                               city),
            )
            self._regions[place] = region
        return region

    def depot_place(self, city: str) -> str:
        return self.depots[city]
