import httpx
from azure.core.exceptions import AzureError
from fastapi import HTTPException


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
