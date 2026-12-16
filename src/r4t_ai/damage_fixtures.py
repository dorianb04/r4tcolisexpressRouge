"""Reproducible, hand-labeled synthetic parcel images; no customer material."""

from io import BytesIO
from pathlib import Path
from random import Random

FIXTURES = ("intact", "crushed", "torn", "unusable")
EXPECTED = {"intact": "none_visible", "crushed": "crushed", "torn": "torn", "unusable": "unusable"}
PHOTO_CARDS = (
    ("intact", "Emballage intact", "Aucun défaut apparent"),
    ("crushed", "Colis écrasé", "Un coin du carton est déformé"),
    ("torn", "Emballage déchiré", "Une déchirure est visible"),
    ("unusable", "Photo inexploitable", "Image sombre et floue"),
)


def fixture_image(case: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFilter

    if case not in FIXTURES:
        raise ValueError("Choose a known synthetic fixture.")
    image = Image.new("RGB", (640, 480), "#cad2d5")
    draw = ImageDraw.Draw(image)
    if case == "unusable":
        draw.rectangle((0, 0, 639, 479), fill="#171413")
        draw.ellipse((386, 281, 656, 471), fill="#3c2b21")
        image = image.filter(ImageFilter.GaussianBlur(65))
    else:
        draw.rectangle((0, 245, 639, 479), fill="#a5a4a0")
        draw.ellipse((76, 329, 559, 439), fill="#77736d")
        ridge = (382, 209) if case == "crushed" else (428, 157)
        draw.polygon(((102, 167), (232, 92), (557, 124), ridge), fill="#d5aa70")
        draw.polygon((ridge, (557, 124), (554, 333), (428, 401)), fill="#97704a")
        draw.polygon(((102, 167), ridge, (428, 401), (101, 363)), fill="#be915d")
        draw.polygon(((159, 134), (487, 166), (509, 153), (184, 120)), fill="#dfc18d")
        draw.line(((102, 167), ridge, (428, 401)), fill="#7f5937", width=4)
        if case == "crushed":
            draw.polygon(((311, 194), (428, 158), (382, 209), (428, 265)), fill="#68513a")
            draw.line(((291, 223), (351, 233), (382, 209), (429, 289)), fill="#694929", width=6)
            draw.line(((320, 259), (391, 247), (428, 289)), fill="#e1b681", width=5)
        if case == "torn":
            tear = ((104, 217), (166, 252), (145, 277), (215, 307), (131, 295), (103, 322))
            draw.polygon(tear, fill="#392c23")
            draw.line(tear[1:5], fill="#e4bd8e", width=6)
    rnd = Random(31)
    pixels = bytearray(image.tobytes())
    for offset in range(0, len(pixels), 3):
        noise = rnd.randrange(-5, 6)
        for channel in range(offset, offset + 3):
            pixels[channel] = max(0, min(255, pixels[channel] + noise))
    image.frombytes(bytes(pixels))
    target = BytesIO()
    image.save(target, format="JPEG", quality=88)
    return target.getvalue()


def write_fixtures(directory: Path) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    for case in FIXTURES:
        path = directory / f"{case}.jpg"
        image = fixture_image(case)
        try:
            with path.open("xb") as file:
                file.write(image)
        except FileExistsError:
            if path.read_bytes() != image:
                raise
    return {"directory": str(directory), "synthetic": True, "expected": EXPECTED}
