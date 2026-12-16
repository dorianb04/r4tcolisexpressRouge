"""Tableau de bord du SLA (FR-023, AC-027) et indicateurs de référence de la spécification.

Applique le moteur ``r4t_rules`` (DEC-001, DEC-002, FR-004, SLA art. 7) à une extraction en
lecture seule de la base ``R4TColisExpress`` (``tools/sql/extraction_sla.sql``). L'extraction ne
contient aucune donnée personnelle : identifiants techniques, typologie du client, dimensions,
codes postaux, communes et pays, dates des événements. Elle n'est pas versionnée ; seuls le
tableau de bord généré et les distances routières entre communes le sont.

    sqlcmd -S <serveur> -d <base> --authentication-method ActiveDirectoryAzCli \\
        -W -s "|" -w 4000 -i tools/sql/extraction_sla.sql -o extraction.psv
    python tools/sla_dashboard.py --extract extraction.psv --write
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from r4t_rules import codes  # noqa: E402
from r4t_rules.alerts import RegisteredParcel, unpicked_parcels  # noqa: E402
from r4t_rules.compliance import ComplianceParcel, monthly_compliance  # noqa: E402
from r4t_rules.deadline import (  # noqa: E402
    DeadlineRequest,
    Dimensions,
    compute_deadline,
    sla_status,
)
from r4t_rules.indemnity import estimate_exposure  # noqa: E402
from r4t_rules.policy import default_policy  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DISTANCES = ROOT / "docs" / "donnees" / "distances-routieres.json"
OUTPUT_MD = ROOT / "docs" / "tableau-de-bord-sla.md"
OUTPUT_JSON = ROOT / "docs" / "tableau-de-bord-sla.json"

# Fin des données : le dernier événement de la base date du 14/12/2026 à 23 h 57.
DEFAULT_AS_OF = datetime(2026, 12, 14, 23, 59, 59)

# Le jeu de test nomme les pays en toutes lettres ; la règle attend des codes ISO 3166-1.
COUNTRIES = {
    "allemagne": "DE", "belgique": "BE", "canada": "CA", "espagne": "ES", "etats-unis": "US",
    "france": "FR", "italie": "IT", "pays-bas": "NL", "portugal": "PT", "royaume-uni": "GB",
    "suisse": "CH",
}

# Repli sans distance routière (hypothèse H-DIST) : une route n'est jamais plus courte que la
# distance à vol d'oiseau, et l'on suppose qu'elle ne dépasse pas 1,5 fois cette distance.
DETOUR_MAX = 1.5
# Une distance routière à moins de 10 km du seuil peut basculer avec les adresses exactes.
MARGINAL_KM = 10

COLUMNS = (
    "colis_id", "expediteur_id", "typologie_client", "colis_annuels_estimes", "longueur_cm",
    "largeur_cm", "hauteur_cm", "poids_kg", "cp_enlevement", "ville_enlevement",
    "pays_enlevement", "cp_livraison", "ville_livraison", "pays_livraison", "etat_courant",
    "enregistre_le", "pris_en_charge_le", "premiere_presentation_le", "livre_le",
    "a_eu_absence", "a_eu_acces_impossible", "a_eu_refus", "cout_bareme_vue_ht",
)

HYPOTHESES = {
    "HYP-005": "La prise en charge est datée par le premier passage « EnTransit » : les données "
    "n'ont pas de scan d'enlèvement.",
    "HYP-006": "Les dates de la base sont lues comme des heures de Paris.",
    "H-DIST": "Distance : itinéraire routier le plus court (Azure Maps, voiture) entre les centres "
    "des communes d'enlèvement et de livraison, les adresses exactes n'étant pas géocodées. À "
    "défaut, borne à vol d'oiseau : 200 km ou plus si la distance à vol d'oiseau atteint 200 km, "
    "moins de 200 km si 1,5 fois cette distance reste sous 200 km, sinon date limite non "
    "calculable.",
    "H-PRES": "La première présentation est la première issue d'une mise en livraison : livré, "
    "destinataire absent, accès impossible ou refus. Un colis perdu ou retourné sans "
    "présentation n'est jamais présenté.",
    "H-PROFIL": "Profil du barème lu dans dbo.TypologieClients : « particulier » donne un envoi "
    "entre particuliers (25 %), « grand compte » un envoi entre entreprises d'un grand compte "
    "(75 %) ; « a confirmer » n'est pas chiffré. Le volume annuel estimé tient lieu des colis "
    "des douze mois précédents (aucun client ne dépasse 1 000).",
    "H-PRIX": "Prix du transport : grille fictive de la spécification (HYP-002). La vue "
    "dbo.v_TarificationColis tarife autrement (5 € pour un petit colis en France, le poids en "
    "euros pour un gros colis, 20 € à l'international) : écart à soumettre aux coachs.",
    "H-EXPO": "Aucune réclamation n'est enregistrée et dbo.Colis.MontantRemboursementHT est vide : "
    "l'exposition est ce qui serait dû si chaque retard était réclamé dans les 30 jours, sans "
    "exclusion de l'article 6. Ce n'est ni une dette constatée ni une décision.",
    "H-ATTENTE": "Seuls les colis encore « Enregistre » attendent leur enlèvement ; un colis annulé "
    "ou perdu avant sa prise en charge n'est pas en attente.",
}


class Row:
    def __init__(self, values: dict):
        self.values = values

    def text(self, key) -> str:
        value = self.values.get(key)
        return "" if value in (None, "NULL") else str(value).strip()

    def number(self, key) -> float | None:
        value = self.text(key)
        return float(value) if value else None

    def moment(self, key) -> datetime | None:
        value = self.text(key)
        return datetime.fromisoformat(value) if value else None


def read_extract(path: Path) -> list[Row]:
    """Read the sqlcmd output (``-s "|"``: header, dashes, then rows)."""
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) != len(COLUMNS) or not cells[0].isdigit():
            continue
        rows.append(Row(dict(zip(COLUMNS, cells, strict=True))))
    if not rows:
        raise ValueError(f"Aucune ligne exploitable dans {path}")
    return rows


def load_distances(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def place(row: Row, side: str) -> str:
    suffix = "enlevement" if side == "from" else "livraison"
    return f"{row.text('cp_' + suffix)}|{row.text('ville_' + suffix)}"


def crow_km(a: dict, b: dict) -> float:
    radius = 6371.0088
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


def country(name: str) -> str | None:
    return COUNTRIES.get(name.strip().lower()) if name else None


def distance_for_rule(row: Row, distances: dict, threshold: float) -> tuple[float | None, str]:
    """Distance used by DEC-001 for a national parcel, and how it was obtained."""
    origin, destination = place(row, "from"), place(row, "to")
    road = distances.get("road_km", {}).get(f"{origin}>{destination}")
    if road is not None:
        return float(road), "route_marginale" if abs(road - threshold) < MARGINAL_KM else "route"
    communes = distances.get("communes", {})
    if origin not in communes or destination not in communes:
        return None, "commune_inconnue"
    crow = crow_km(communes[origin], communes[destination])
    if crow >= threshold:
        return round(crow, 1), "vol_d_oiseau"
    if crow * DETOUR_MAX < threshold:
        return round(crow * DETOUR_MAX, 1), "vol_d_oiseau"
    return None, "ambigue"


def profile(row: Row) -> dict:
    kind = row.text("typologie_client").lower()
    volume = row.number("colis_annuels_estimes")
    volume = None if volume is None else int(volume)
    if kind == "particulier":
        return {"sender_kind": codes.INDIVIDUAL, "recipient_kind": codes.INDIVIDUAL,
                "key_account": False, "client_parcels_last_12_months": volume}
    if kind == "grand compte":
        return {"sender_kind": codes.BUSINESS, "recipient_kind": codes.BUSINESS,
                "key_account": True, "client_parcels_last_12_months": volume}
    return {}


def analyse(rows: list[Row], distances: dict, as_of: datetime) -> dict:
    policy = default_policy()
    threshold = float(policy.long_distance_min_km)
    results, statuses, by_category = {}, Counter(), defaultdict(Counter)
    distance_basis, not_computable, marginal = Counter(), Counter(), []
    compliance_parcels, exposures, registered = [], [], []

    for row in rows:
        parcel_id = row.text("colis_id")
        picked = row.moment("pris_en_charge_le")
        registered.append(RegisteredParcel(
            parcel_id=parcel_id,
            registered_at=row.moment("enregistre_le"),
            picked_up_at=picked,
            cancelled=picked is None and row.text("etat_courant") != "Enregistre",
        ))
        if picked is None:
            continue
        origin_country = country(row.text("pays_enlevement"))
        delivery_country = country(row.text("pays_livraison"))
        sizes = [row.number(k) for k in ("longueur_cm", "largeur_cm", "hauteur_cm")]
        measured = Dimensions(*sizes) if all(s and s > 0 for s in sizes) else None
        distance, basis = None, "sans_objet"
        small = measured is not None and measured.cumulative_cm <= policy.small_parcel_max_cm
        if small and origin_country and origin_country == delivery_country:
            distance, basis = distance_for_rule(row, distances, threshold)
            if basis == "route_marginale":
                marginal.append((row.text("ville_enlevement"), row.text("ville_livraison"),
                                 distance))
        distance_basis[basis] += 1
        result = compute_deadline(DeadlineRequest(
            pickup_at=picked, measured=measured, distance_km=distance,
            pickup_country=origin_country, delivery_country=delivery_country,
            parcel_id=f"COLIS-{parcel_id}",
        ), policy)
        results[parcel_id] = result
        presented = row.moment("premiere_presentation_le")
        if result.computed:
            status = sla_status(result.deadline, presented, as_of=as_of, policy=policy)
        else:
            status = "not_computable"
            not_computable[", ".join(result.missing) or "autre"] += 1
        statuses[status] += 1
        by_category[result.category or "inconnue"][status] += 1
        compliance_parcels.append(ComplianceParcel.from_deadline(result, presented))
        if status == "breached":
            facts = profile(row)
            estimate = (estimate_exposure(service_code=result.service_code, policy=policy,
                                          **facts) if facts else None)
            exposures.append((row.text("typologie_client") or "inconnue", estimate))

    months = sorted({f"{p.pickup_date:%Y-%m}" for p in compliance_parcels if p.pickup_date})
    monthly = [monthly_compliance(compliance_parcels, month=month, as_of=as_of, policy=policy)
               for month in months]
    return {
        "policy": policy,
        "as_of": as_of,
        "rows": len(rows),
        "picked_up": len(results),
        "computed": sum(1 for result in results.values() if result.computed),
        "statuses": statuses,
        "by_category": by_category,
        "not_computable": not_computable,
        "distance_basis": distance_basis,
        "marginal": sorted(set(marginal)),
        "monthly": monthly,
        "unpicked": unpicked_parcels(registered, as_of, policy),
        "exposures": exposures,
        "distances_source": distances.get("source", ""),
    }


def euros(cents: int) -> str:
    return f"{cents / 100:,.2f} €".replace(",", " ").replace(".", ",")


def pct(numerator: int, denominator: int) -> str:
    return "—" if not denominator else f"{100 * numerator / denominator:.1f} %".replace(".", ",")


def rate(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f} %".replace(".", ",")


def summarise_exposures(exposures, policy) -> dict:
    totals = defaultdict(lambda: {"count": 0, "cents": 0, "human": 0, "unestimated": 0})
    for kind, estimate in exposures:
        bucket = totals[kind]
        bucket["count"] += 1
        cents = None if estimate is None else estimate.amount_cents
        if cents is None:
            bucket["unestimated"] += 1
            continue
        bucket["cents"] += cents
        if cents > policy.human_validation_above_cents:
            bucket["human"] += 1
    return dict(sorted(totals.items()))


def overall(report: dict, category: str) -> tuple[int, int, int]:
    counts = report["by_category"].get(category, Counter())
    return counts["met"], counts["breached"], sum(counts.values())


def chart(report: dict, category: str) -> list[str]:
    points = [(m.month, m.category(category)) for m in report["monthly"]]
    points = [(month, c) for month, c in points if c.picked_up and c.rate_percent is not None]
    if not points:
        return []
    target = report["policy"].compliance_target_percent
    label = codes.CATEGORY_LABELS[category]
    months = ", ".join(f'"{month}"' for month, _ in points)
    values = ", ".join(f"{c.rate_percent:.1f}" for _, c in points)
    return [
        "```mermaid",
        "xychart-beta",
        f'    title "{label.capitalize()} : taux mensuel (barres) et engagement {target} % (ligne)"',
        f"    x-axis [{months}]",
        '    y-axis "Colis présentés dans le délai (%)" 0 --> 100',
        f"    bar [{values}]",
        f"    line [{', '.join(str(target) for _ in points)}]",
        "```",
        "",
    ]


def render_markdown(report: dict) -> str:
    policy, as_of = report["policy"], report["as_of"]
    picked, computed, unpicked = report["picked_up"], report["computed"], report["unpicked"]
    oldest = min((alert.registered_at for alert in unpicked.alerts), default=None)
    exposures = summarise_exposures(report["exposures"], policy)
    target = policy.compliance_target_percent
    lines = [
        "# Tableau de bord du SLA et indicateurs de référence",
        "",
        "> Généré par `tools/sla_dashboard.py` à partir d'une extraction en lecture seule de la "
        "base `R4TColisExpress` (`tools/sql/extraction_sla.sql`) ; ne pas éditer à la main.",
        f"> Données arrêtées au {as_of:%d/%m/%Y à %H h %M} (heure de Paris, fin des données) · "
        f"règles `{policy.policy_version}` · FR-023, AC-027, FR-004, DEC-001, DEC-002.",
        "",
        "## 1. Indicateurs de référence",
        "",
        "Les indicateurs de la spécification (« Indicateurs de réussite ») mesurés par le moteur "
        "de règles sur tout le jeu de données.",
        "",
        "| Indicateur | Base de la spécification | Mesuré | Cible |",
        "|---|---|---|---|",
        f"| Colis avec date limite (GOAL-002) | 0 % | {computed} sur {picked} colis pris en "
        f"charge ({pct(computed, picked)}) | 100 % |",
        f"| Colis non enlevés visibles (FR-004, AC-006) | 0 sur 276 | **{len(unpicked.alerts)}** "
        "colis en attente depuis plus de 24 h"
        + (f", le plus ancien enregistré le {oldest:%d/%m}" if oldest else "") + " | 276 sur 276 |",
    ]
    for category in codes.CATEGORIES:
        met, breached, total = overall(report, category)
        lines.append(
            f"| Respect du SLA, {codes.CATEGORY_LABELS[category]} (GOAL-003) | non calculable | "
            f"{met} dans le délai, {breached} en retard sur {total} ({pct(met, total)} au moins) "
            f"| au moins {target} % par mois |")
    lines += [
        "",
        "## 2. Respect du SLA par catégorie et par mois (article 7)",
        "",
        "Taux = colis présentés dans le délai / colis pris en charge dans le mois (date de prise en "
        f"charge réputée). Engagement : au moins {target} % par catégorie et par mois. La borne "
        "basse compte comme hors délai les colis encore en cours ou non calculables ; la borne "
        "haute les compte comme dans le délai.",
        "",
    ]
    for category in codes.CATEGORIES:
        lines += chart(report, category)
    lines += [
        "| Mois | Catégorie | Pris en charge | Dans le délai | En retard | En cours | "
        "Non calculable | Borne basse | Borne haute | Engagement |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    verdicts = {True: "✅ tenu", False: "❌ non tenu", None: "à confirmer"}
    for month in report["monthly"]:
        for cat in month.categories:
            if not cat.picked_up:
                continue
            lines.append(
                f"| {month.month} | {codes.CATEGORY_LABELS[cat.category]} | {cat.picked_up} | "
                f"{cat.on_time} | {cat.late} | {cat.pending} | {cat.not_computable} | "
                f"{rate(cat.rate_percent)} | {rate(cat.best_case_percent)} | "
                f"{verdicts[cat.meets_target]} |")
    lines += [
        "",
        "## 3. Indemnités de retard (barème v1.1)",
        "",
        "Aucune réclamation n'est enregistrée dans les données : aucune indemnité n'est due, en "
        "attente de validation ni validée. Le tableau donne l'**exposition**, ce que coûterait "
        "chaque retard s'il était réclamé dans les 30 jours (grille fictive de la spécification ; "
        f"validation humaine au-delà de {euros(policy.human_validation_above_cents)}).",
        "",
        "| Typologie du client | Colis en retard | Exposition | Dont validation humaine | "
        "Non chiffrés |",
        "|---|---|---|---|---|",
    ]
    for kind, bucket in exposures.items():
        lines.append(f"| {kind} | {bucket['count']} | {euros(bucket['cents'])} | "
                     f"{bucket['human']} | {bucket['unestimated']} |")
    lines += [
        f"| **Total** | **{sum(b['count'] for b in exposures.values())}** | "
        f"**{euros(sum(b['cents'] for b in exposures.values()))}** | | |",
        "",
        "## 4. Distances et dates limites non calculables",
        "",
        "La règle ne devine jamais (DEC-001) : une donnée manquante rend la date limite « non "
        "calculable ». Distances des petits colis nationaux :",
        "",
        "| Origine de la distance | Colis |",
        "|---|---|",
    ]
    labels = {
        "route": "itinéraire routier le plus court",
        "route_marginale": f"itinéraire routier à moins de {MARGINAL_KM} km du seuil",
        "vol_d_oiseau": "borne à vol d'oiseau",
        "ambigue": "indéterminée (à calculer par la route)",
        "commune_inconnue": "commune inconnue",
    }
    for basis, label in labels.items():
        if report["distance_basis"].get(basis):
            lines.append(f"| {label} | {report['distance_basis'][basis]} |")
    if report["marginal"]:
        lines += [
            "",
            f"Itinéraires à moins de {MARGINAL_KM} km du seuil de 200 km : les adresses exactes "
            "peuvent faire changer la catégorie.",
            "",
            "| Enlèvement | Livraison | Distance |",
            "|---|---|---|",
        ]
        for origin, destination, km in report["marginal"]:
            lines.append(f"| {origin} | {destination} | {km:.1f} km |".replace(f"{km:.1f}", f"{km:.1f}".replace(".", ",")))
    if report["not_computable"]:
        lines += ["", "| Données manquantes | Colis |", "|---|---|"]
        for cause, count in report["not_computable"].most_common():
            lines.append(f"| {cause} | {count} |")
    else:
        lines += ["", "Aucune date limite non calculable."]
    lines += [
        "",
        "## 5. Méthode et hypothèses",
        "",
        "| Code | Hypothèse |",
        "|---|---|",
    ]
    lines += [f"| {code} | {text} |" for code, text in HYPOTHESES.items()]
    lines += [
        "",
        f"Distances : {report['distances_source']}. Les règles du contrat (SLA v1.0, barème "
        "v1.1), le calendrier et la grille sont des données versionnées "
        f"(`{policy.policy_version}`, NFR-009), détaillées dans "
        "[`moteur-regles.md`](moteur-regles.md).",
        "",
        "Régénérer, avec un accès en lecture à la base :",
        "",
        "```bash",
        'sqlcmd -S <serveur> -d <base> --authentication-method ActiveDirectoryAzCli -W -s "|" '
        "-w 4000 -i tools/sql/extraction_sla.sql -o extraction.psv",
        "python tools/sla_dashboard.py --extract extraction.psv --write",
        "```",
        "",
    ]
    return "\n".join(lines)


def render_json(report: dict) -> str:
    policy = report["policy"]
    data = {
        "policy_version": policy.policy_version,
        "as_of": report["as_of"].isoformat(),
        "rows": report["rows"],
        "picked_up": report["picked_up"],
        "deadline_computed": report["computed"],
        "sla_status": dict(sorted(report["statuses"].items())),
        "sla_status_by_category": {category: dict(sorted(counts.items()))
                                   for category, counts in sorted(report["by_category"].items())},
        "not_computable": dict(report["not_computable"].most_common()),
        "distance_basis": dict(sorted(report["distance_basis"].items())),
        "unpicked_over_threshold": len(report["unpicked"].alerts),
        "monthly": [
            {"month": month.month, "categories": [cat.to_dict() for cat in month.categories]}
            for month in report["monthly"]
        ],
        "exposure": summarise_exposures(report["exposures"], policy),
        "hypotheses": HYPOTHESES,
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tableau de bord du SLA (FR-023, AC-027).")
    parser.add_argument("--extract", type=Path, required=True,
                        help="sortie de tools/sql/extraction_sla.sql (séparateur |)")
    parser.add_argument("--distances", type=Path, default=DISTANCES)
    parser.add_argument("--as-of", type=datetime.fromisoformat, default=DEFAULT_AS_OF)
    parser.add_argument("--write", action="store_true",
                        help="écrire docs/tableau-de-bord-sla.md et .json")
    args = parser.parse_args(argv)
    report = analyse(read_extract(args.extract), load_distances(args.distances), args.as_of)
    markdown = render_markdown(report)
    if not args.write:
        print(markdown)
        return 0
    OUTPUT_MD.write_text(markdown, encoding="utf-8", newline="\n")
    OUTPUT_JSON.write_text(render_json(report), encoding="utf-8", newline="\n")
    print(f"Écrits : {OUTPUT_MD.relative_to(ROOT)}, {OUTPUT_JSON.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
