from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from math import ceil, isfinite

import httpx
from azure.core.exceptions import AzureError
from fastapi import HTTPException


@dataclass(frozen=True)
class RoadMatrix:
    stops: tuple[int, ...]
    distance_m: tuple[tuple[int, ...], ...]
    duration_s: tuple[tuple[int, ...], ...]
    fetched_at: str
    source: str = "Azure Maps matrix 2025-01-01"

    def tour(self, order: list[int]) -> dict:
        indices = {stop: index for index, stop in enumerate(self.stops)}
        visits = [0, *order, 0]
        if not order or 0 in order or len(set(order)) != len(order):
            raise ValueError("Ordre de tournee invalide.")
        segments = []
        for origin, destination in pairwise(visits):
            i, j = indices[origin], indices[destination]
            segments.append({
                "origin_stop": origin, "destination_stop": destination,
                "distance_m": self.distance_m[i][j], "duration_seconds": self.duration_s[i][j],
            })
        return {
            "source": self.source, "fetched_at": self.fetched_at,
            "distance_m": sum(segment["distance_m"] for segment in segments),
            "duration_seconds": sum(segment["duration_seconds"] for segment in segments),
            "traffic": "historical", "departure_time": None, "travel_mode": "truck",
            "segments": segments,
        }


def parse_matrix(body: dict, stops: tuple[int, ...]) -> RoadMatrix:
    size = len(stops)
    cells = {}
    for cell in body["properties"]["matrix"]:
        origin, destination = cell["originIndex"], cell["destinationIndex"]
        distance = cell["distanceInMeters"]
        duration = cell["durationInSeconds"]
        if (cell["statusCode"] != 200 or type(origin) is not int
                or type(destination) is not int or not 0 <= origin < size
                or not 0 <= destination < size
                or any(type(value) not in (int, float) or not isfinite(value) or value < 0
                       for value in (distance, duration))
                or (origin, destination) in cells):
            raise ValueError("Matrice routiere incomplete ou invalide.")
        # OR-Tools requires integers; do not understate the provider's costs.
        cells[origin, destination] = (ceil(distance), ceil(duration))
    if len(cells) != size * size:
        raise ValueError("Matrice routiere incomplete.")
    return RoadMatrix(
        stops=stops, fetched_at=datetime.now(UTC).isoformat(),
        distance_m=tuple(tuple(cells[i, j][0] for j in range(size)) for i in range(size)),
        duration_s=tuple(tuple(cells[i, j][1] for j in range(size)) for i in range(size)),
    )


def matrix(client_id: str, stops: list[dict]) -> RoadMatrix:
    """One bounded, authenticated provider call; never a geodesic road substitute."""
    if not client_id:
        raise HTTPException(503, "Acces Azure Maps non configure pour le calcul automatique.")
    if not 2 <= len(stops) <= 10 or len({stop["stop"] for stop in stops}) != len(stops):
        raise ValueError("Calcul automatique borne a dix points uniques, depot inclus.")
    coordinates = [[stop["longitude"], stop["latitude"]] for stop in stops]
    body = {
        "type": "FeatureCollection", "travelMode": "truck",
        "traffic": "historical", "departAt": "any", "optimizeRoute": "fastest",
        "features": [
            {"type": "Feature", "geometry": {"type": "MultiPoint", "coordinates": coordinates},
             "properties": {"pointType": kind}}
            for kind in ("origins", "destinations")
        ],
    }
    try:
        with httpx.Client(timeout=10) as client:
            response = client.post(
                "https://atlas.microsoft.com/route/matrix",
                params={"api-version": "2025-01-01"},
                headers={**azure_headers(client_id), "Content-Type": "application/geo+json"},
                json=body,
            )
            response.raise_for_status()
            return parse_matrix(response.json(), tuple(stop["stop"] for stop in stops))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(502, "Matrice Azure Maps indisponible ou incomplete ; "
                            "aucun trajet de remplacement invente.") from exc


def azure_headers(client_id):
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token("https://atlas.microsoft.com/.default")
    return {"Authorization": f"Bearer {token.token}", "x-ms-client-id": client_id}


def route_path(body):
    paths = [
        feature
        for feature in body["features"]
        if feature.get("properties", {}).get("type") == "RoutePath"
    ]
    if not paths:
        raise ValueError("Azure Maps returned no RoutePath")
    return paths[0]


def parse_route(body):
    path = route_path(body)
    points = [point for line in path["geometry"]["coordinates"] for point in line]
    duration = path["properties"].get(
        "durationTrafficInSeconds", path["properties"]["durationInSeconds"]
    )
    if len(points) < 2 or duration <= 0:
        raise ValueError("Azure Maps returned an unusable route")
    return points, int(duration)


def parse_distance_km(body):
    meters = route_path(body)["properties"]["distanceInMeters"]
    if isinstance(meters, bool) or not isinstance(meters, int | float) or not 0 < meters < 4e7:
        raise ValueError("Azure Maps returned an unusable distance")
    return round(meters / 1000, 1)


def directions(settings, waypoints):
    body = {
        "type": "FeatureCollection",
        "travelMode": "truck",
        "routeOutputOptions": ["routePath"],
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": list(point)},
                "properties": {"pointIndex": i, "pointType": "waypoint"},
            }
            for i, point in enumerate(waypoints)
        ],
    }
    with httpx.Client(timeout=20) as client:
        response = client.post(
            "https://atlas.microsoft.com/route/directions",
            params={"api-version": "2025-01-01"},
            headers={
                **azure_headers(settings.maps_client_id),
                "Content-Type": "application/geo+json",
            },
            json=body,
        )
        response.raise_for_status()
        return response.json()


def route_distance_km(settings, waypoints):
    """Truck road distance for DEC-001, or None: a fixture route has no real distance."""
    if settings.maps_mode == "fixture" or not settings.maps_client_id:
        return None
    try:
        return parse_distance_km(directions(settings, waypoints))
    except (httpx.HTTPError, AzureError, ValueError, KeyError, TypeError):
        return None


def route(settings, waypoints):
    if settings.maps_mode == "fixture":
        return [list(point) for point in waypoints], 3600, "Fixture locale"
    if not settings.maps_client_id:
        raise HTTPException(503, "Azure Maps non configuré")
    try:
        points, duration = parse_route(directions(settings, waypoints))
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(502, "Calcul Azure Maps indisponible ; aucun trajet inventé") from exc
    return points, duration, "Azure Maps"
