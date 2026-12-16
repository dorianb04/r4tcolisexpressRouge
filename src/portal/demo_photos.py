"""Synthetic photo catalogue shared by the local and Azure dev portals."""

from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

PHOTO_DIRECTORY = Path(__file__).with_name("demo-photos")
PHOTOS = {
    "intact": ("01-carton-intact.jpg", "Emballage intact", "Aucun défaut apparent"),
    "crushed": ("02-coin-ecrase.jpg", "Coin écrasé", "Un coin du carton est déformé"),
    "torn": ("03-carton-dechire.jpg", "Emballage déchiré", "Une déchirure est visible"),
    "wet": ("04-carton-humide.jpg", "Trace d’humidité", "Tache sombre à faire vérifier"),
    "unusable": ("05-photo-inexploitable.jpg", "Photo inexploitable", "Image sombre et floue"),
}


def photo_cards() -> list[dict[str, str]]:
    return [
        {"id": case, "label": label, "description": description,
         "url": f"/demo/photos/{case}.jpg?v=2"}
        for case, (_, label, description) in PHOTOS.items()
    ]


def photo_response(case: str, *, cache_control: str) -> FileResponse:
    if case not in PHOTOS:
        raise HTTPException(404, "Visuel de démonstration inconnu")
    return FileResponse(
        PHOTO_DIRECTORY / PHOTOS[case][0], media_type="image/jpeg",
        headers={"X-R4T-Synthetic": "true", "Cache-Control": cache_control},
    )
