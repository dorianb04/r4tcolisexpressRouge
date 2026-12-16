"""Génère la console « Palantir des colis » : ``docs/demo/palantir.html``.

Base : le template de tour de contrôle fourni par un collègue de l'équipe
(``tools/demo_palantir_assets/tour-de-controle.html``, carte Azure Maps, camions
animés, panneaux d'exploitation). Le générateur garde son ``DATA`` tel quel et y
greffe la couche « Palantir des colis » : un parcours court, piloté par le
présentateur, tourné vers la valeur pour l'entreprise (``docs/ROI.md``) : deux
grands comptes menacent de partir, le diagnostic des interfaces, le système
repensé interface par interface, l'avant/après et le solde du ROI.

Les briques produites en parallèle (matrice d'impact, plans du solveur, croyances,
ontologie) sont lues dans ``docs/demo/palantir/`` ; à défaut, le générateur se
replie sur des fixtures marquées ``fixture`` et la page les badge comme telles.

La clé Azure Maps n'est jamais écrite dans la page : elle est lue au chargement
depuis ``maps.config.local.js`` (ignoré par git) ou le ``localStorage``. Sans clé
ou sans réseau, la page bascule sur une carte SVG intégrée.

Usage : ``python tools/demo_palantir.py [--output CHEMIN] [--check]``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent / "demo_palantir_assets"
JS_PARTS = ("pz-core.js", "pz-map.js", "pz-beliefs.js", "pz-impact.js", "pz-fx.js", "pz-queue.js")
OUTPUT = ROOT / "docs" / "demo" / "palantir.html"
STATIC = ROOT / "web" / "tour-controle"
SOURCES_JS = ("source-locale.js", "source-rayfin.js")

# Fichiers attendus des autres briques, avec leur fixture de repli.
SOURCES = {
    "impact": ("docs/demo/palantir/impact-neige-lyon.json", "impact-neige-lyon.json"),
    "plan_avant": ("docs/demo/palantir/plan-avant.json", "plan-avant.json"),
    "plan_oui": ("docs/demo/palantir/plan-si-oui.json", "plan-si-oui.json"),
    "plan_non": ("docs/demo/palantir/plan-si-non.json", "plan-si-non.json"),
    "croyance_zara": ("docs/demo/palantir/croyance-zara-360.json", "croyance-zara-360.json"),
    "croyance_silence": ("docs/demo/palantir/croyance-sans-nouvelles.json", "croyance-sans-nouvelles.json"),
}
REPO_SOURCES = {
    "sla": "docs/tableau-de-bord-sla.json",
}

FICTIF = "données fictives du jeu fourni"
# Faits du récit, sourcés dans docs/ROI.md (sections entre parenthèses).
RECIT = {
    "support": {"messages": 52, "forts": 13, "annulation": 3, "colere": 10,
                "citation": ("Sans solution rapide, je demanderai l'annulation de ma commande "
                             "et son remboursement."),
                "colis": [["360", "Zara"], ["1475", "Vertbaudet"], ["2868", "Benoit Valaurore"]],
                "source": "ROI §4 · analyse de la boîte du support (Work IQ)"},
    "comptes": {
        "zara": {"nom": "Zara", "sender_id": 10, "ville": "Tours", "cp": "37000", "classe": "Grand compte",
                 "colis_periode": 146, "ca_periode": 1938.30, "colis_an": 507.52, "ca_an": 6737.90,
                 "presentations_ratees": 40, "presentations_ratees_pct": 27, "en_transit": 17,
                 "colis_phare": "360", "destination_phare": "Le Plessis-Robinson", "interfaces": [2, 3]},
        "vertbaudet": {"nom": "Vertbaudet", "sender_id": 25, "ville": "Saint-Mandé", "cp": "94160",
                       "classe": "Grand compte", "colis_periode": 46, "ca_periode": 735.40, "colis_an": 159.90,
                       "ca_an": 2556.39, "attente_enlevement": 41, "interfaces": [1]},
        "particulier": {"nom": "Benoit Valaurore", "ca_an": 96.15, "colis_an": 3.48},
    },
    "cac": {"entreprise": 500, "particulier": 40, "source": "ROI §1"},
    "periode": "du 1er septembre au 14 décembre 2026 (105 jours)",
    "etats": {"Enregistre": 472, "EnTransit": 767, "EnLivraison": 151, "Livre": 2002, "Annule": 343,
              "Retourne": 284, "Perdu": 283},
    "transitions": [["Enregistre", "EnTransit", 3444], ["EnTransit", "EnLivraison", 3277],
                    ["EnLivraison", "Livre", 2003], ["EnLivraison", "EnTransit", 840],
                    ["Enregistre", "Annule", 343], ["Enregistre", "Perdu", 43], ["EnLivraison", "Retourne", 283],
                    ["EnTransit", "Perdu", 240]],
    "hors_sla": {"colis": 86, "jours_min": 5, "jours_max": 8, "novembre_pct": 8.49, "source": "ROI §5"},
    "ambition": [["Colis hors SLA", "9 % en novembre", "0 %"], ["Colis perdus", "6 % en novembre", "0"],
                 ["Remise en livraison", "~30 %", "5 %"]],
    "decision": {"latence_ms": 181, "latence_neuve_s": 1, "questions": 32, "jetons": 3,
                 "source": "microsoft-decision-1.1, appel réel · docs/demo/palantir/impact-neige-lyon.json"},
    "face_a_face": [
        {"cas": "Neige sur l'A7", "extrait": "« Interdiction des PL > 7,5 t sur l'A7 entre Montélimar-Nord et Valence-Sud »",
         "if_else": "aucun corridor touché", "modele": "Lyon>Marseille touché à 0,77",
         "pourquoi": "aucun dépôt n'est nommé : Montélimar et Valence coupent pourtant Lyon>Marseille"},
        {"cas": "Message du chauffeur à Vienne", "extrait": "« gros bouchon à hauteur de Vienne… le hayon remonte plus qu'à moitié »",
         "if_else": "« route non bloquée »", "modele": "camionnette GA-007-AA indisponible à 0,93 (hayon)",
         "pourquoi": "deux faits dans un message ; « Marseille » est la destination, pas le lieu"},
        {"cas": "Démenti sur l'A10", "extrait": "« RECTIFICATIF : l'A10 n'est finalement plus coupée »",
         "if_else": "6 corridors parisiens bloqués", "modele": "Paris>Lyon sous 0,15",
         "pourquoi": "« coupée » est présent, mais nié"},
        {"cas": "Neige sur Lyon", "extrait": "« Manif au Vieux-Port à Marseille, sans rapport avec nos quais »",
         "if_else": "Marseille>Marseille signalé", "modele": "Marseille>Marseille à 0,02",
         "pourquoi": "« Marseille » est cité, mais hors sujet"},
    ],
    "face_source": "tools/impact_demo.py · if/else par mots-clés contre réponses de Decision-1.1",
    "garde": {"fausses_alertes_regle_pct": 85.9, "fausses_alertes_croyance_pct": 36.5, "pertes_reperees": 240,
              "pertes_transit": 240, "avance_h": 8, "declaration_h": 14,
              "source": "docs/backtest-garde.md · croyance : brique feat/croyance-colis"},
    "roi": {
        "lignes": [
            {"id": "ca", "label": "Chiffre d'affaires des deux comptes protégés", "eur": round((6737.90 + 2556.39) / 12, 2),
             "detail": "9 294,29 €/an (Zara 6 737,90 € + Vertbaudet 2 556,39 €), soit un douzième par mois",
             "nature": "mensuel", "source": "ROI §4"},
            {"id": "cac", "label": "Coût d'acquisition évité", "eur": 1000.0,
             "detail": "2 grands comptes × 500 €, si leur départ et leur remplacement sont évités",
             "nature": "ponctuel", "source": "ROI §1 et §8"},
            {"id": "sla", "label": "Exposition aux dépassements de SLA", "eur": 744.0,
             "detail": "86 colis hors SLA au barème v1.1, si chaque retard était réclamé",
             "nature": "période", "source": "tableau de bord SLA (base Fabric)"},
            {"id": "rep", "label": "Représentations", "eur": None, "count": 840,
             "detail": "passages « En livraison → En transit » : charge évitable, non valorisée ici",
             "nature": "volume", "source": "ROI §6"},
            {"id": "perdus", "label": "Colis perdus remboursés à 100 %", "eur": 4306.0,
             "detail": "1er au 14 décembre ; 4 606 € sur la période ; 203 des 283 colis perdus sont des grands comptes",
             "nature": "2 semaines", "source": "base Fabric · hypothèse de remboursement à 100 % (ROI §5)"},
        ],
        "infra": {"s1_min": 864.84, "s1_max": 1115.89, "s2": 398.94, "source": "ROI §7"},
        "prudent": {"total": 1340.0, "solde_min": 475.16, "solde_max": 224.11, "source": "ROI §8"},
    },
}

# Centres approximatifs (lon, lat) : dépôts, villes du fil d'or et communes des fixtures.
GEO = {
    "paris": (2.37, 48.90), "issy-les-moulineaux": (2.27, 48.82), "tours": (0.69, 47.39),
    "bourges": (2.40, 47.08), "lyon": (4.84, 45.76), "marseille": (5.37, 43.30),
    "vierzon": (2.07, 47.22), "moulins": (3.33, 46.57), "roanne": (4.07, 46.04),
    "macon": (4.83, 46.31), "orleans": (1.91, 47.90), "blois": (1.33, 47.59),
    "auxerre": (3.57, 47.80), "valence": (4.89, 44.93), "avignon": (4.81, 43.95),
    "clermont-ferrand": (3.08, 45.78), "le puy-en-velay": (3.88, 45.04),
    "mehun-sur-yevre": (2.22, 47.15), "villeurbanne": (4.88, 45.77), "bron": (4.91, 45.735),
    "ecully": (4.77, 45.775), "tassin-la-demi-lune": (4.76, 45.76), "villefranche-sur-saone": (4.72, 45.99),
    "saint-mande": (2.42, 48.84), "le plessis-robinson": (2.26, 48.78), "meudon": (2.235, 48.813),
    "montreuil": (2.443, 48.861), "saint-priest": (4.945, 45.70), "venissieux": (4.887, 45.697),
    "joue-les-tours": (0.66, 47.35), "la riche": (0.66, 47.39),
}
DEPOT_CODES = {"PAR": "paris", "ISY": "issy-les-moulineaux", "TRS": "tours", "BOU": "bourges",
               "LYO": "lyon", "MRS": "marseille"}
# Itinéraires schématiques entre dépôts (villes étapes), pour dessiner les corridors.
VIAS = {
    ("tours", "lyon"): ["vierzon", "bourges", "moulins", "roanne"],
    ("bourges", "lyon"): ["moulins", "roanne"],
    ("paris", "lyon"): ["auxerre", "macon"],
    ("issy-les-moulineaux", "lyon"): ["auxerre", "macon"],
    ("lyon", "marseille"): ["valence", "avignon"],
    ("bourges", "marseille"): ["clermont-ferrand", "le puy-en-velay", "avignon"],
    ("paris", "bourges"): ["orleans", "vierzon"],
    ("tours", "bourges"): ["vierzon"],
    ("paris", "tours"): ["orleans", "blois"],
    ("issy-les-moulineaux", "tours"): ["orleans", "blois"],
}
# Contour simplifié de la France métropolitaine (lat, lon), dans le sens horaire.
FRANCE = [
    (51.05, 2.37), (50.80, 2.95), (50.70, 3.30), (50.30, 4.05), (50.15, 4.20), (49.95, 4.80),
    (49.55, 5.80), (49.47, 6.37), (49.20, 6.80), (49.15, 7.40), (48.97, 8.20), (48.60, 7.80),
    (48.00, 7.58), (47.58, 7.56), (47.45, 7.00), (47.00, 6.75), (46.60, 6.15), (46.40, 6.10),
    (46.40, 6.60), (46.15, 6.80), (45.92, 7.00), (45.50, 7.10), (45.10, 6.90), (44.85, 6.95),
    (44.40, 6.90), (44.10, 7.65), (43.78, 7.50), (43.70, 7.25), (43.55, 7.00), (43.42, 6.75),
    (43.10, 6.20), (43.20, 5.60), (43.30, 5.35), (43.40, 4.85), (43.45, 4.40), (43.55, 4.10),
    (43.40, 3.60), (43.20, 3.25), (42.95, 3.05), (42.45, 3.15), (42.45, 2.70), (42.55, 2.00),
    (42.50, 1.70), (42.70, 1.00), (42.85, 0.70), (42.70, 0.00), (42.85, -0.30), (43.00, -0.80),
    (43.25, -1.40), (43.37, -1.78), (43.50, -1.52), (44.00, -1.35), (44.65, -1.25), (45.10, -1.15),
    (45.60, -1.20), (46.15, -1.20), (46.50, -1.80), (47.00, -2.10), (47.25, -2.20), (47.50, -2.60),
    (47.70, -3.40), (47.80, -4.20), (48.00, -4.70), (48.35, -4.78), (48.65, -4.50), (48.72, -3.90),
    (48.85, -3.20), (48.55, -2.70), (48.65, -2.00), (48.65, -1.50), (49.00, -1.60), (49.40, -1.85),
    (49.70, -1.95), (49.65, -1.60), (49.68, -1.25), (49.40, -1.15), (49.35, -0.90), (49.30, -0.30),
    (49.45, 0.10), (49.70, 0.20), (49.92, 1.10), (50.10, 1.50), (50.40, 1.58), (50.73, 1.60),
    (50.95, 1.85),
]
CORSE = [(43.00, 9.40), (42.70, 9.50), (42.00, 9.55), (41.40, 9.25), (41.60, 8.80), (42.10, 8.60),
         (42.60, 8.70)]


def norm(text: str) -> str:
    """Nom de lieu sans accents ni casse, pour les rapprochements."""
    raw = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return raw.strip().lower().replace("’", "'")


def load_template_geo(template: str) -> None:
    """Ajoute à ``GEO`` les centres de communes connus du template (``const LL={...}``)."""
    start = template.find("const LL={")
    end = template.find("};", start)
    for name, lon, lat in re.findall(r"'([^']+)':\[([-\d.]+),([-\d.]+)\]", template[start:end]):
        GEO.setdefault(norm(name), (float(lon), float(lat)))


def place_ll(place: str) -> list[float] | None:
    """Coordonnées d'un lieu ``cp|commune``, d'un dépôt ou d'une ville connue."""
    if not place:
        return None
    name = norm(place.split("|")[-1]).replace("entrepot ", "").replace("relais ", "")
    if name.upper() in DEPOT_CODES:
        name = DEPOT_CODES[name.upper()]
    for key in (name, name.replace(" ", "-")):
        if key in GEO:
            return list(GEO[key])
    for key, value in GEO.items():
        if key in name:
            return list(value)
    return None


def read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_sources(root: Path) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    """Charge les JSON des briques (réels, sinon fixtures) et ceux du dépôt."""
    data: dict[str, Any] = {}
    origin: dict[str, dict[str, str]] = {}
    for key, (live, fixture) in SOURCES.items():
        for kind, path in (("réel", root / live), ("fixture", ASSETS / "fixtures" / fixture)):
            value = read_json(path)
            if value is not None:
                if kind == "réel" and isinstance(value, dict) and value.get("fixture"):
                    kind = "fixture"
                data[key] = value
                origin[key] = {"kind": kind, "path": live if kind == "réel" else
                               f"tools/demo_palantir_assets/fixtures/{fixture}",
                               "sha256": hashlib.sha256(path.read_bytes()).hexdigest()[:12],
                               "simulated": value.get("simulated", True) if isinstance(value, dict) else True}
                break
        else:
            data[key] = None
            origin[key] = {"kind": "absent", "path": live, "sha256": ""}
    for key, rel in REPO_SOURCES.items():
        value = read_json(root / rel)
        data[key] = value
        origin[key] = {"kind": "réel" if value is not None else "absent", "path": rel,
                       "sha256": hashlib.sha256((root / rel).read_bytes()).hexdigest()[:12]
                       if value is not None else ""}
    return data, origin


def corridor_geometry(name: str) -> list[list[float]] | None:
    parts = [norm(x) for x in str(name).split(">")]
    if len(parts) != 2:
        return None
    a, b = parts
    if a not in GEO or b not in GEO or a == b:
        return None
    via = VIAS.get((a, b)) or list(reversed(VIAS.get((b, a), [])))
    return [list(GEO[x]) for x in [a, *via, b] if x in GEO]


def shape_impact(impact: dict | None) -> dict | None:
    if not impact:
        return None
    out = dict(impact)
    corridors = []
    for c in impact.get("corridors") or []:
        item = dict(c)
        item["geom"] = corridor_geometry(c.get("corridor", ""))
        corridors.append(item)
    corridors.sort(key=lambda c: -(c.get("p_affected") or 0))
    out["corridors"] = corridors
    out["vehicles"] = sorted(impact.get("vehicles") or [], key=lambda v: -(v.get("p_affected") or 0))
    count = 0
    inc = impact.get("incident") or {}
    count += len((inc.get("type") or {}).get("p") or {}) + len(inc.get("severity_levels") or {})
    count += 1 if inc.get("severity_score") is not None else 0
    for c in corridors:
        count += 1 + len(c.get("delay_levels") or {})
    for v in out["vehicles"]:
        count += 2 + len(v.get("delay_levels") or {})
    out["variables"] = count
    return out


BELIEF_META = ("notice", "parcel_id", "route", "account", "contract_deadline", "stake", "question_to_ask",
               "question_asked", "answer", "real_events_until", "simulated_continuation")


def shape_belief(raw: Any) -> dict | None:
    """Accepte une liste de Belief v1 ou un dossier ``{snapshots: [{label, simulated, belief}]}``."""
    if not raw:
        return None
    if isinstance(raw, list):
        return {"snaps": [dict(s, label=None) for s in raw if isinstance(s, dict)]}
    snaps = []
    for item in raw.get("snapshots") or []:
        belief = item.get("belief") if isinstance(item, dict) and "belief" in item else item
        if isinstance(belief, dict):
            snaps.append(dict(belief, label=item.get("label"), simulated=item.get("simulated", True)))
    return {**{k: raw.get(k) for k in BELIEF_META if k in raw}, "snaps": snaps}


def shape_plan(plan: dict | None, limit: int = 40) -> dict | None:
    if not plan:
        return None
    out = {k: plan.get(k) for k in ("schema", "computed_at", "as_of", "inputs_sha256", "hypotheses", "kpis",
                                    "m3_value_by_corridor", "diff", "what_if", "simulated", "fixture",
                                    "policy_version", "wave_start")}
    missions = []
    for m in plan.get("missions") or []:
        item = dict(m)
        stops = sorted(m.get("stops") or [], key=lambda s: s.get("seq") or 0)[:14]
        for s in stops:
            s["ll"] = place_ll(s.get("place", ""))
        item["stops"] = stops
        item["geom"] = [s["ll"] for s in stops if s["ll"]]
        missions.append(item)
    missions.sort(key=lambda m: (not m.get("changed_from_previous"), -(m.get("km") or 0)))
    out["missions_total"] = len(missions)
    out["missions"] = missions[:limit]
    parcels = plan.get("parcels") or []
    hist = [0] * 10
    for p in parcels:
        value = p.get("p_on_time")
        if isinstance(value, (int, float)):
            hist[min(9, max(0, int(value * 10)))] += 1
    accounts: dict[str, dict] = {}
    for p in parcels:
        acc = p.get("account_id")
        if not acc:
            continue
        a = accounts.setdefault(acc, {"parcels": 0, "planned": 0, "value_at_stake_eur": 0.0,
                                      "expected_penalty_eur": 0.0, "p_on_time_sum": 0.0})
        a["parcels"] += 1
        a["planned"] += 1 if p.get("status") == "planned" else 0
        a["value_at_stake_eur"] = round(a["value_at_stake_eur"] + (p.get("value_at_stake_eur") or 0), 2)
        a["expected_penalty_eur"] = round(a["expected_penalty_eur"] + (p.get("expected_penalty_eur") or 0), 2)
        a["p_on_time_sum"] += p.get("p_on_time") or 0
    for a in accounts.values():
        a["p_on_time_mean"] = round(a.pop("p_on_time_sum") / max(1, a["parcels"]), 3)
    top = sorted(parcels, key=lambda p: -(p.get("value_at_stake_eur") or 0))[:12]
    out["parcels_total"] = len(parcels)
    out["p_on_time_hist"] = hist
    keys = {str(v["sender_id"]): k for k, v in RECIT["comptes"].items() if "sender_id" in v}
    for acc in plan.get("accounts_at_risk") or []:
        key = keys.get(str(acc.get("account_id")))
        if key:
            accounts[key] = {**accounts.get(key, {}), **acc}
    out["accounts"] = accounts
    out["parcels"] = top + [p for p in parcels if p.get("account_id") in ("10", "25") and p not in top]
    out["flagged"] = [p for p in parcels if p.get("status") == "flagged"]
    return out


ETATS = ["Enregistré", "En transit", "En livraison", "Livré", "Annulé", "Retourné", "Perdu"]


def template_facts(template: str) -> dict:
    """Recompte, dans le ``DATA`` du template, les faits des deux comptes et du colis n° 360."""
    start = template.find("const DATA=")
    end = template.find(";\n", start)
    if start < 0 or end < 0:
        return {}
    data = json.loads(template[start + len("const DATA="):end])
    names = data.get("snd") or []
    cities = data.get("cities") or []
    facts: dict[str, Any] = {"comptes": {}}
    for key, sender in (("zara", 10), ("vertbaudet", 25)):
        rows = [p for p in data.get("p") or [] if p[9] == sender]
        states: dict[str, int] = {}
        for p in rows:
            states[ETATS[p[1]]] = states.get(ETATS[p[1]], 0) + 1
        transit = sorted({cities[p[8]][0] for p in rows if p[1] == 1})
        facts["comptes"][key] = {"nom": names[sender] if sender < len(names) else key, "colis": len(rows),
                                 "etats": states, "destinations_transit": transit}
    parcel = next((p for p in data.get("p") or [] if p[0] == 360), None)
    if parcel:
        facts["colis_360"] = {"id": "360", "etat": ETATS[parcel[1]], "cm": parcel[4:7], "kg": parcel[7],
                              "destination": cities[parcel[8]][0], "expediteur": names[parcel[9]]}
    return facts


def build_payload(root: Path, template: str) -> dict:
    load_template_geo(template)
    data, origin = load_sources(root)
    sla = data["sla"] or {}
    return {
        "schema": "r4t.palantir-demo.v2",
        "tagline": ("Nous n'avons pas ajouté de l'IA dans nos processus : nous les avons repensés. "
                    "À chaque interface, on arbitre selon la valeur en jeu."),
        "fictif": FICTIF,
        "recit": RECIT,
        "tour": template_facts(template),
        "sources": origin,
        "impact": shape_impact(data["impact"]),
        "plans": {"avant": shape_plan(data["plan_avant"]), "oui": shape_plan(data["plan_oui"]),
                  "non": shape_plan(data["plan_non"])},
        "croyances": {"zara": shape_belief(data["croyance_zara"]), "silence": shape_belief(data["croyance_silence"])},
        "sla": {k: sla.get(k) for k in ("policy_version", "as_of", "sla_status", "exposure",
                                        "unpicked_over_threshold")},
        "geo": {"france": [[lon, lat] for lat, lon in FRANCE], "corse": [[lon, lat] for lat, lon in CORSE],
                "depots": {code: list(GEO[name]) for code, name in DEPOT_CODES.items()},
                "relays": {"BOU": list(GEO["bourges"]), "LYO": list(GEO["lyon"])},
                "places": {k: list(GEO[k]) for k in ("saint-mande", "le plessis-robinson", "tours",
                                                     "issy-les-moulineaux", "saint-priest")}},
    }


def patch(html: str, old: str, new: str) -> str:
    """Remplace un fragment du template, qui doit y figurer exactement une fois."""
    count = html.count(old)
    if count != 1:
        raise SystemExit(f"template : fragment attendu une fois, trouvé {count} fois : {old[:60]!r}")
    return html.replace(old, new)


def render(root: Path = ROOT, inline_sources: bool = True) -> str:
    template = (ASSETS / "tour-de-controle.html").read_text(encoding="utf-8")
    css = (ASSETS / "palantir.css").read_text(encoding="utf-8")
    js = "".join((ASSETS / name).read_text(encoding="utf-8") for name in JS_PARTS)
    boot = (ASSETS / "pz-boot.js").read_text(encoding="utf-8")
    payload = build_payload(root, template)
    payload["as_of"] = max(filter(None, [str((payload["impact"] or {}).get("received_at") or ""),
                                         str((payload["plans"]["avant"] or {}).get("computed_at") or "")]),
                           default=None)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    if inline_sources:
        sources = "".join(f"<script>\n{(ASSETS / n).read_text(encoding='utf-8')}</script>\n" for n in SOURCES_JS)
    else:
        sources = "".join(f'<script src="assets/{n}"></script>\n' for n in SOURCES_JS)
    html = template
    html = patch(html, "<title>R4T Colis Express — Tour de contrôle</title>",
                 "<title>R4T Colis Express — Tour de contrôle</title>")
    html = patch(html, "</style>\n</head>", f"</style>\n<style id=\"palantir-css\">\n{css}</style>\n</head>")
    html = patch(html, '<script src="maps.config.local.js" onerror="void 0"></script>',
                 '<script src="maps.config.local.js" onerror="void 0"></script>\n'
                 '<script src="r4t.config.js" onerror="void 0"></script>\n' + sources +
                 "<script>window.PALANTIR_FALLBACK=function(r){window.__PZ_FALLBACK=r;"
                 "if(window.PZ&&window.PZ.fallback)window.PZ.fallback(r)};</script>")
    # La clé est relue à l'initialisation de la carte, avec une seconde tentative après DOMContentLoaded.
    html = patch(html, "const KEY=(window.R4T_CONFIG&&window.R4T_CONFIG.mapsKey)||localStorage.getItem('r4t.mapsKey')||'';",
                 "let KEY=(window.R4T_CONFIG&&window.R4T_CONFIG.mapsKey)||localStorage.getItem('r4t.mapsKey')||'';")
    html = patch(html, "if(typeof atlas==='undefined'){",
                 "KEY=KEY||(window.R4T_CONFIG&&window.R4T_CONFIG.mapsKey)||localStorage.getItem('r4t.mapsKey')||'';"
                 "if((typeof atlas==='undefined'||!KEY)&&!initMap.retried){initMap.retried=1;"
                 "const again=()=>setTimeout(()=>{if(PAGE==='map'||!MAP)initMap()},400);"
                 "document.readyState==='loading'?document.addEventListener('DOMContentLoaded',again):again();return}"
                 "if(typeof atlas==='undefined'){if(window.PALANTIR_FALLBACK){window.PALANTIR_FALLBACK('sdk');"
                 "return}")
    html = patch(html, "if(!KEY){askKey();return}",
                 "if(!KEY){if(window.PALANTIR_FALLBACK){window.PALANTIR_FALLBACK('key');return}askKey();return}")
    # La tour pilote la caméra et reste silencieuse : pas de zoom ni de toasts de routine du template.
    html = patch(html, "if(MAPOK&&inc.rect&&PAGE==='map')MAP.setCamera(",
                 "if(MAPOK&&inc.rect&&PAGE==='map'&&!window.PZ_NOFLY)MAP.setCamera(")
    html = patch(html, "if(!sim.paused&&Math.random()<.5)toast(txt)",
                 "if(!sim.paused&&!window.PZ_QUIET&&Math.random()<.5)toast(txt)")
    html = patch(html, "badge:()=>[CNT.np.length+CNT.risk.length,'bad']}",
                 "badge:()=>window.PZ_TODO_COUNT?[window.PZ_TODO_COUNT(),'bad']:[CNT.np.length+CNT.risk.length,'bad']}")
    html = patch(html, "if(/401|403|auth/i.test(m))mapMsg(",
                 "if(/401|403|auth/i.test(m)&&window.PALANTIR_FALLBACK){window.PALANTIR_FALLBACK('auth');return}"
                 "if(/401|403|auth/i.test(m))mapMsg(")
    # Le jeudi 17/12 à 07:30 : l'imprévu neige arrive à 07:40 sur l'horloge de simulation.
    html = patch(html, "NOW0=Date.UTC(2026,11,15,8,0)", "NOW0=Date.UTC(2026,11,17,7,30)")
    # Points d'extension : tiroirs, indicateurs, pages et imprévus de la couche Palantir.
    html = patch(html, "else if(v.t==='hub'){",
                 "else if(window.PZ_DRAWER&&window.PZ_DRAWER[v.t]){const r=window.PZ_DRAWER[v.t](v);title=r.title;"
                 "body=r.body}\n  else if(v.t==='hub'){")
    html = patch(html, "body=parcelView(p)}", "body=parcelView(p)+(window.PZ_PARCEL?window.PZ_PARCEL(p):'')}")
    html = patch(html, "cl&&(cl.onclick=()=>{go('sup');toast('Réclamation à ouvrir depuis le Support')});",
                 "cl&&(cl.onclick=()=>{go('sup');toast('Réclamation à ouvrir depuis le Support')});"
                 "window.PZ_DRAWER_BIND&&window.PZ_DRAWER_BIND(v,drawer);")
    html = patch(html, '<div class="row"><span>Expéditeur</span><b>${esc(snd)}</b></div>',
                 '<div class="row"><span>Expéditeur</span><b>${window.PZ_SND?window.PZ_SND(p.snd,snd):esc(snd)}</b>'
                 '</div>')
    html = patch(html, "+k('inc','Imprévus actifs',inc,inc?'bad':'');",
                 "+k('inc','Imprévus actifs',inc,inc?'bad':'')+(window.PZ_KPIS?window.PZ_KPIS():'');")
    html = patch(html, "/* ================= BOUCLE PRINCIPALE ================= */",
                 "Object.keys(RENDER).forEach(k=>{const f=RENDER[k];RENDER[k]=(...a)=>{f(...a);"
                 "window.PZ_PAGE&&window.PZ_PAGE(k)}});\n"
                 "{const f=renderInc;renderInc=function(){f();window.PZ_PAGE&&window.PZ_PAGE('inc')}}\n"
                 "/* ================= BOUCLE PRINCIPALE ================= */")
    html = patch(html, "window.__R4T={go,",
                 "window.__R4T={toast,log,flyTo,closeDrawer,showZone,setPause,HUBS,HUBLL,hubBy,truckBy,"
                 "renderFleet,renderKpis,refreshAll,askKey,renderDrawer,refuseInc,PM,DR,RENDER,"
                 "get PAGE(){return PAGE},get dsInc(){return dsInc},get incSel(){return incSel},"
                 "set incSel(v){incSel=v},go,")
    html = patch(html, "</body>\n</html>",
                 f"<script id=\"palantir-data\" type=\"application/json\">{data}</script>\n"
                 f"<script>\nwindow.__PZ_MAIN=function(){{'use strict';\nif(!window.__R4T)return;\n{js}}};\n</script>\n"
                 f"<script>\n{boot}</script>\n</body>\n</html>")
    return html


def write_static(root: Path, target: Path) -> None:
    """Dossier statique servable tel quel (Rayfin ou serveur local) : index.html + assets/."""
    (target / "assets").mkdir(parents=True, exist_ok=True)
    (target / "index.html").write_text(render(root, inline_sources=False), encoding="utf-8", newline="\n")
    for name in SOURCES_JS:
        (target / "assets" / name).write_text((ASSETS / name).read_text(encoding="utf-8"), encoding="utf-8",
                                              newline="\n")
    example = root / "docs" / "demo" / "maps.config.example.js"
    if example.exists():
        (target / "maps.config.example.js").write_text(example.read_text(encoding="utf-8"), encoding="utf-8",
                                                      newline="\n")


def vue_etat(root: Path, mode: str = "instantane") -> dict:
    """État au format de R4T_SOURCE.etat() : sorties des moteurs mises en forme pour l'interface."""
    data, origin = load_sources(root)
    plans = {k: shape_plan(data[f"plan_{v}"]) for k, v in (("avant", "avant"), ("si_oui", "oui"), ("si_non", "non"))}
    impact = shape_impact(data["impact"])
    stamps = [str((impact or {}).get("received_at") or ""), str((plans["avant"] or {}).get("computed_at") or "")]
    return {"plans": plans,
            "croyances": [shape_belief(data["croyance_zara"]), shape_belief(data["croyance_silence"])],
            "impact": impact, "comptes": read_json(root / "docs" / "demo" / "palantir" / "comptes-a-risque.json"),
            "as_of": max(filter(None, stamps), default=None), "mode": mode, "sources": origin}


LIMITE_S = 8.0
SQLCMD = os.environ.get("R4T_SQLCMD", r"C:\Users\dboucher\.copilot\session-state\7504e9ff-4672-4d46-8e0a-69758e772af4"
                        r"\files\tools\sqlcmd\sqlcmd.exe")
FABRIC_SERVER = os.environ.get("R4T_FABRIC_SERVER",
                               "qzovzsba4mme5lekugg2h4vvju-yafhkf35mzmeplznvdd7tu2ffa.database.fabric.microsoft.com,1433")
FABRIC_DB = os.environ.get("R4T_FABRIC_DB", "R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb")
POSITIONS_SQL = ("SET NOCOUNT ON; SELECT truck, tour, latitude, longitude, CONVERT(varchar(33), occurred_at, 127), "
                 "CONVERT(varchar(33), eta, 127), simulated FROM (SELECT truck, tour, latitude, longitude, occurred_at, "
                 "eta, simulated, ROW_NUMBER() OVER (PARTITION BY truck ORDER BY occurred_at DESC) AS rn "
                 "FROM dbo.r4t_position) x WHERE rn <= 2 ORDER BY truck, occurred_at DESC")


def fabric_select(query: str) -> list[list[str]]:
    """Exécute un SELECT en lecture seule sur Fabric via go-sqlcmd (authentification az CLI)."""
    if not query.lstrip().upper().startswith(("SET NOCOUNT ON; SELECT", "SELECT")):
        raise ValueError("lecture seule : SELECT uniquement")
    import subprocess

    out = subprocess.run([SQLCMD, "-S", FABRIC_SERVER, "-d", FABRIC_DB, "--authentication-method",
                          "ActiveDirectoryAzCli", "-W", "-s", "|", "-h", "-1", "-Q", query],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LIMITE_S)
    if out.returncode != 0:
        raise RuntimeError(f"sqlcmd a échoué (code {out.returncode})")
    return [line.split("|") for line in out.stdout.splitlines() if line.strip() and "|" in line]


def live_positions() -> dict:
    """Dernière position (et la précédente) de chaque camion, lue en direct dans dbo.r4t_position."""
    from datetime import datetime, timezone

    try:
        rows = _with_timeout(lambda: fabric_select(POSITIONS_SQL))
    except Exception as exc:  # noqa: BLE001
        return {"mode": "instantane", "positions": [], "erreur": f"Fabric indisponible ({type(exc).__name__})"}
    trucks: dict[str, dict] = {}
    for truck, tour, lat, lon, occurred, eta, simulated in (r[:7] for r in rows if len(r) >= 7):
        point = {"lat": float(lat), "lon": float(lon), "occurred_at": occurred}
        if truck not in trucks:
            trucks[truck] = {"truck": truck, "tour": tour, **point, "eta": eta,
                             "simulated": simulated.strip() in ("1", "True", "true"), "prev": None}
        elif trucks[truck]["prev"] is None:
            trucks[truck]["prev"] = point
    return {"mode": "direct", "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "positions": list(trucks.values()), "source": "dbo.r4t_position"}


def _with_timeout(fn, seconds: float = LIMITE_S):
    """Exécute ``fn`` dans un fil ; lève TimeoutError au-delà de ``seconds``."""
    import threading

    box: dict = {}

    def run():
        try:
            box["ok"] = fn()
        except Exception as exc:  # noqa: BLE001 - toute panne déclenche le repli
            box["err"] = exc

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise TimeoutError(f"plus de {seconds:.0f} s")
    if "err" in box:
        raise box["err"]
    return box.get("ok")


def live_imprevu(root: Path, text: str) -> dict:
    """Lit le texte en direct avec Decision-1.1 (r4t_ai.impact) ; repli sur la matrice enregistrée."""
    import importlib.util
    import time
    from datetime import datetime, timezone

    def call():
        sys.path.insert(0, str(root / "src"))
        from r4t_ai.decisions import DecisionService
        from r4t_ai.impact import assess_incident_impact
        from r4t_ai.settings import Settings
        from r4t_ai.transport import AzureTransport

        spec = importlib.util.spec_from_file_location("impact_demo", root / "tools" / "impact_demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        service = DecisionService(AzureTransport(), Settings.from_env())
        received = datetime.now(timezone.utc).isoformat(timespec="seconds")
        incident = "evt-tour-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        t0 = time.perf_counter()
        matrix = assess_incident_impact(text, demo.CORRIDORS, demo.VEHICLES, received_at=received,
                                        incident_id=incident, service=service)
        return matrix, (time.perf_counter() - t0) * 1000

    try:
        matrix, ms = _with_timeout(call)
        if not matrix.get("incident"):
            raise RuntimeError((matrix.get("error") or {}).get("code") or "réponse vide")
        return {"impact": shape_impact({"text": text, **matrix}), "latency_ms": round(ms), "mode": "direct"}
    except Exception as exc:  # noqa: BLE001
        data, _ = load_sources(root)
        return {"impact": shape_impact(data["impact"]), "mode": "instantane",
                "erreur": f"Decision-1.1 indisponible ({type(exc).__name__}) : matrice enregistrée"}


def serve(root: Path, port: int) -> None:
    """Repli local : sert web/tour-controle et l'API de R4T_SOURCE, sur 127.0.0.1 uniquement."""
    import functools
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    write_static(root, STATIC)
    answers: list[dict] = []

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, fmt, *args):
            sys.stderr.write("[tour] " + (fmt % args) + "\n")

        def _json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.split("?")[0] == "/api/etat":
                return self._json(200, vue_etat(root, "instantane"))
            if self.path.split("?")[0] == "/api/positions":
                return self._json(200, live_positions())
            return super().do_GET()

        def do_POST(self):
            size = min(int(self.headers.get("Content-Length") or 0), 200_000)
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self._json(400, {"erreur": "JSON invalide"})
            path = self.path.split("?")[0]
            if path == "/api/imprevu":
                return self._json(200, live_imprevu(root, str(body.get("texte") or "")[:4000]))
            if path == "/api/reponse":
                answers.append({"question_id": str(body.get("question_id"))[:120],
                                "reponse": str(body.get("reponse"))[:40]})
                return self._json(200, {"ok": True, "mode": "local", "reponses": len(answers)})
            return self._json(404, {"erreur": "route inconnue"})

    httpd = ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(STATIC)))
    print(f"Tour de contrôle (repli local) : http://127.0.0.1:{port}/   Ctrl+C pour arrêter")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="échoue si la page générée diffère")
    parser.add_argument("--serve", action="store_true", help="repli local sur http://127.0.0.1:PORT")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if args.serve:
        serve(args.root, args.port)
        return 0
    html = render(args.root)
    if args.check:
        current = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
        if current != html:
            print(f"{args.output} n'est pas à jour", file=sys.stderr)
            return 1
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8", newline="\n")
    write_static(args.root, STATIC)
    print(f"{args.output} : {len(html.encode('utf-8')) // 1024} Ko ; dossier statique : {STATIC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
