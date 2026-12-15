import httpx
from fastapi import HTTPException


def azure_headers(client_id):
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token("https://atlas.microsoft.com/.default")
    return {"Authorization": f"Bearer {token.token}", "x-ms-client-id": client_id}


def parse_route(body):
    paths = [
        feature
        for feature in body["features"]
        if feature.get("properties", {}).get("type") == "RoutePath"
    ]
    if not paths:
        raise ValueError("Azure Maps returned no RoutePath")
    path = paths[0]
    points = [point for line in path["geometry"]["coordinates"] for point in line]
    duration = path["properties"].get(
        "durationTrafficInSeconds", path["properties"]["durationInSeconds"]
    )
    if len(points) < 2 or duration <= 0:
        raise ValueError("Azure Maps returned an unusable route")
    return points, int(duration)


def route(settings, waypoints):
    if settings.maps_mode == "fixture":
        return [list(point) for point in waypoints], 3600, "Fixture locale"
    if not settings.maps_client_id:
        raise HTTPException(503, "Azure Maps non configuré")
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
    try:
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
            points, duration = parse_route(response.json())
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(502, "Calcul Azure Maps indisponible ; aucun trajet inventé") from exc
    return points, duration, "Azure Maps"
