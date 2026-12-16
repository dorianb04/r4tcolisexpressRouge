"""Render the reviewed process data as editable draw.io and accessible SVG.

Run from any directory with Python 3.12. PNG is rendered separately with Edge.
The JSON is the source of truth; this renderer never changes its evidence.
"""

from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
import json
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
IMAGES = DOCS / "images"
STEM = "matrice-processus-ia"
DATA = json.loads((DOCS / f"{STEM}.json").read_text(encoding="utf-8"))
PROCESSES = DATA["processes"]
STATUSES = {
    "I": ("Parcours complet vérifié", "#DCFCE7", "#15803D", "#166534"),
    "V": ("Sous-parcours exercé", "#DBEAFE", "#2563EB", "#1E40AF"),
    "C": ("Partiel / à recetter", "#FEF3C7", "#D97706", "#92400E"),
    "N": ("Parcours non démontré", "#F1F5F9", "#94A3B8", "#475569"),
}
SHORT_STATUS = {
    "I": "I · complet vérifié",
    "V": "V · partiel exercé",
    "C": "C · à recetter",
    "N": "N · non démontré",
}
PURPLE = "#7C3AED"
QUADRANTS = {
    "A": ("LEVIERS IMMÉDIATS", "Impact fort · effort limité", 90, 210, 480),
    "B": ("PARIS DE TRANSFORMATION", "Impact fort · effort structurant", 710, 210, 480),
    "C": ("GAINS DE CONFORT", "Impact plus modéré · effort limité", 90, 710, 390),
    "D": ("CHANTIERS À CIBLER", "Impact plus modéré · effort structurant", 710, 710, 390),
}
COUNTS = Counter(p["status"] for p in PROCESSES)
RECOMMENDED = sum(bool(p["priority"]) for p in PROCESSES)
if len(PROCESSES) != 24 or {p["id"] for p in PROCESSES} != set(range(1, 25)):
    raise ValueError("The matrix requires exactly the 24 unique process IDs.")
if any(p["status"] not in STATUSES or p["quadrant"] not in QUADRANTS for p in PROCESSES):
    raise ValueError("Unknown process status or quadrant.")
if any(p["priority"] not in ("", "P1", "P2") for p in PROCESSES):
    raise ValueError("Unknown recommendation priority.")
STAMP = datetime.fromisoformat(DATA["snapshot"])
DISPLAY_DATE = STAMP.strftime("%d/%m/%Y · %H:%M %z")

model = ET.Element(
    "mxGraphModel", adaptiveColors="auto", page="1", pageWidth="1400",
    pageHeight="1440", grid="1", gridSize="10",
)
root = ET.SubElement(model, "root")
ET.SubElement(root, "mxCell", id="0")
ET.SubElement(root, "mxCell", id="1", parent="0")
description = (
    f"24 processus spécifiés en brouillon. {COUNTS['I']} parcours complet vérifié, "
    f"{COUNTS['V']} sous-parcours exercés, {COUNTS['C']} partiels à recetter, "
    f"{COUNTS['N']} parcours non démontrés. Réception 06 et support 15 en ambre ; "
    "qualité 22 en gris. Réseau CO2 23 recommandé, non implémenté. "
    f"{RECOMMENDED} contours violets indiquent des recommandations indépendantes."
)
svg = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="1440" '
    'viewBox="0 0 1400 1440" role="img" aria-labelledby="title description">',
    "<title id=\"title\">R4T — Impact, effort et preuves métier</title>",
    f'<desc id="description">{escape(description)}</desc>',
    '<rect width="1400" height="1440" fill="#FFFFFF"/>',
]


def cell(cid, value, x, y, w, h, style, **attrs):
    el = ET.SubElement(
        root, "mxCell", id=cid, value=value,
        style=style + ";html=1;", vertex="1", parent="1", **attrs,
    )
    ET.SubElement(
        el, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h),
        **{"as": "geometry"},
    )
    return el


def text(cid, lines, x, y, w, h, size=16, color="#0F172A", bold=False, align="left"):
    value = "<br>".join(escape(line) for line in lines)
    cell(
        cid, value, x, y, w, h,
        "text;whiteSpace=wrap;fillColor=none;strokeColor=none;"
        f"align={align};verticalAlign=middle;fontFamily=Arial;fontSize={size};"
        f"fontColor={color};fontStyle={1 if bold else 0}",
    )
    anchor = "middle" if align == "center" else "start"
    sx = x + w / 2 if align == "center" else x
    sy = y + (h - len(lines) * (size + 5)) / 2 + size
    for index, line in enumerate(lines):
        svg.append(
            f'<text x="{sx}" y="{sy + index * (size + 5)}" '
            f'font-family="Arial,sans-serif" font-size="{size}" fill="{color}" '
            f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">'
            f"{escape(line)}</text>"
        )


def box(cid, x, y, w, h, fill, stroke, width=1, dash=False, radius=12):
    cell(
        cid, "", x, y, w, h,
        f"rounded=1;arcSize=12;fillColor={fill};strokeColor={stroke};"
        f"strokeWidth={width};dashed={1 if dash else 0};fontSize=16",
    )
    dashed = ' stroke-dasharray="6 4"' if dash else ""
    svg.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dashed}/>'
    )


text("heading", ["R4T · Où réinventer le métier avec l'IA ?"], 50, 26, 1300, 42, 30, bold=True)
text(
    "subheading", ["24 processus · spécifications MOA/MOE rédigées, non approuvées"],
    50, 76, 1300, 28, 19, "#475569",
)
text(
    "snapshot", [f"Revue du {DISPLAY_DATE} · code + Azure + confirmations des sessions"],
    50, 111, 1300, 25, 16, "#64748B",
)
box("banner", 50, 150, 1300, 40, "#EFF6FF", "#BFDBFE")
text(
    "banner-text",
    [f"{COUNTS['I']} complet vérifié   /   {COUNTS['V']} partiels exercés   /   "
     f"{COUNTS['C']} partiels à recetter   /   {COUNTS['N']} parcours non démontrés"],
    70, 155, 1260, 30, 18, "#1E40AF", True,
)

for q, (title, subtitle, x, y, height) in QUADRANTS.items():
    box(
        f"quadrant-{q}", x, y, 600, height,
        "#FAFBFE" if q in ("A", "B") else "#FFFFFF", "#CBD5E1", dash=True,
    )
    text(f"qtitle-{q}", [title], x + 20, y + 12, 560, 28, 19, bold=True)
    text(f"qsubtitle-{q}", [subtitle], x + 20, y + 44, 560, 24, 15, "#64748B")
    group = [p for p in PROCESSES if p["quadrant"] == q]
    if len(group) > ((height - 76) // 98) * 3:
        raise ValueError(f"Too many process cards in quadrant {q}.")
    for index, p in enumerate(group):
        px = x + 18 + index % 3 * 190
        py = y + 84 + index // 3 * 98
        _, fill, stroke, font = STATUSES[p["status"]]
        outline = PURPLE if p["priority"] else stroke
        cid = f"process-{p['id']:02}"
        el = cell(
            cid, "", px, py, 180, 86,
            f"rounded=1;arcSize=12;whiteSpace=wrap;fillColor={fill};"
            f"strokeColor={outline};strokeWidth={3 if p['priority'] else 1.4};"
            "fontFamily=Arial;fontSize=16",
            processId=str(p["id"]), maturity=p["status"], priority=p["priority"],
            recommendation=p["reason"], tooltip=p["evidence"],
        )
        svg.append(
            f'<g><title>{escape(p["evidence"])}</title>'
            f'<rect x="{px}" y="{py}" width="180" height="86" rx="10" '
            f'fill="{fill}" stroke="{outline}" '
            f'stroke-width="{3 if p["priority"] else 1.4}"/></g>'
        )
        lines, current = [], ""
        for word in p["name"].split():
            limit = 16 if not lines else 20
            if len(current + " " + word) > limit and current:
                lines.append(current)
                current = word
            else:
                current = (current + " " + word).strip()
        if current:
            lines.append(current)
        if len(lines) > 2:
            raise ValueError(f"Process {p['id']} needs a shorter display name.")
        name_lines = [f"{p['id']:02}  {lines[0]}", *lines[1:]]
        status_text = SHORT_STATUS[p["status"]]
        label = "<b>" + "<br>".join(escape(v) for v in name_lines) + "</b>"
        label += f'<br><span style="font-size:12px;color:{font}">{escape(status_text)}</span>'
        if p["priority"]:
            label += (
                f'<br><b><span style="font-size:11px;color:{PURPLE}">'
                f'{escape(p["priority"] + " · " + p["reason"])}</span></b>'
            )
        el.set("value", label)
        for li, line in enumerate(name_lines):
            svg.append(
                f'<text x="{px+10}" y="{py+21+li*19}" font-family="Arial,sans-serif" '
                f'font-size="15" font-weight="700" fill="#0F172A">{escape(line)}</text>'
            )
        svg.append(
            f'<text x="{px+10}" y="{py+61}" font-family="Arial,sans-serif" '
            f'font-size="12" fill="{font}">{escape(status_text)}</text>'
        )
        if p["priority"]:
            svg.append(
                f'<text x="{px+10}" y="{py+77}" font-family="Arial,sans-serif" '
                f'font-size="11" font-weight="700" fill="{PURPLE}">'
                f'{escape(p["priority"]+" · "+p["reason"])}</text>'
            )
    if q == "A":
        text(
            "scope-note",
            ["Le dossier Support et l'indemnisation complète",
             "ne sont plus considérés comme de simples quick wins.",
             "Ils passent à droite : données, décisions, intégrations."],
            x + 20, y + 225, 560, 90, 16, "#475569",
        )

text("impact-up", ["IMPACT", "FORT ↑"], 9, 390, 75, 65, 14, "#334155", True, "center")
text("impact-low", ["IMPACT", "MODÉRÉ"], 9, 840, 75, 65, 13, "#64748B", True, "center")
text(
    "effort", ["EFFORT LIMITÉ                    →  EFFORT DE REFONTE ET D'INTÉGRATION  →                    STRUCTURANT"],
    90, 1110, 1220, 35, 16, "#334155", True, "center",
)
for index, code in enumerate(("I", "V", "C", "N")):
    label, fill, stroke, font = STATUSES[code]
    x = 70 + index * 330
    box(f"legend-swatch-{code}", x, 1160, 23, 23, fill, stroke, radius=4)
    text(f"legend-{code}", [f"{code} · {label}"], x + 32, 1156, 290, 32, 14, font, True)

box("recommendation-swatch", 70, 1204, 23, 23, "#FFFFFF", PURPLE, 3, radius=4)
text(
    "recommendation-legend",
    ["Violet = recommandé · P1 : prochain candidat / consolidation · P2 : préparer · décision encore requise"],
    102, 1197, 1200, 36, 16, PURPLE, True,
)
text(
    "boundaries",
    ["06 : gestes manuels ≠ contrôle complet. 15 : assistants ≠ dossier réclamation. 22 : audit IA ≠ qualité métier.",
     "23 : comparateur réseau / CO2 proposé, non implémenté. Gains simulés seulement, jamais bilan certifié.",
     "Le fond indique la preuve du parcours ; le contour une recommandation. Bleu reste partiel, souvent local.",
     "Impact et effort sont qualitatifs, sans durée ni gain mesuré. Aucun ordre quantitatif à l'intérieur d'un quadrant.",
     "Azure : APIM présente ; quatre applications encore sur image d'exemple au contrôle. Pas de parcours cloud prouvé."],
    70, 1245, 1280, 130, 15, "#475569",
)
text(
    "references", ["Détails, preuves et 24 fiches : docs/matrice-processus-ia.md · docs/specifications-metier/README.md"],
    70, 1382, 1280, 28, 15, "#64748B",
)
svg.append("</svg>")

mxfile = ET.Element("mxfile", host="app.diagrams.net", modified=DATA["snapshot"])
diagram = ET.SubElement(mxfile, "diagram", id="r4t-impact-effort", name="Impact et effort")
diagram.append(model)
ET.indent(mxfile, space="  ")
(DOCS / f"{STEM}.drawio").write_text(ET.tostring(mxfile, encoding="unicode"), encoding="utf-8")
(IMAGES / f"{STEM}.svg").write_text("\n".join(svg), encoding="utf-8")
print(json.dumps({"processes": len(PROCESSES), "counts": dict(COUNTS), "recommended": RECOMMENDED}))
