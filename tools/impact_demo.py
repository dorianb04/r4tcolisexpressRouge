"""Rejoue (ou appelle en direct) la matrice d'impact sur quatre imprévus réalistes et désordonnés.

Usage :
    python tools/impact_demo.py            # rejoue docs/demo/impact/*.json ("simulated": true)
    python tools/impact_demo.py --live     # un appel Microsoft-Decision-1.1 par imprévu
    python tools/impact_demo.py --live --record   # enregistre les réponses réelles
    python tools/impact_demo.py --json     # imprime les matrices ImpactMatrix v1 complètes
    python tools/impact_demo.py --live --record --palantir   # régénère la matrice Palantir réelle

Toutes les données sont fictives (CON-003) : immatriculations de démonstration, aucun nom.
"""

import argparse
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_ai.decisions import DecisionService  # noqa: E402
from r4t_ai.impact import (  # noqa: E402
    QUESTION_VERSION,
    assess_incident_impact,
    build_impact_questions,
)
from r4t_ai.settings import Settings  # noqa: E402

FIXTURES = ROOT / "docs" / "demo" / "impact"

CORRIDORS = [
    {"corridor": "Lyon>Marseille",
     "description": "A7 vers le sud par Vienne, Valence, Montélimar, Orange et Avignon"},
    {"corridor": "Marseille>Lyon",
     "description": "A7 vers le nord par Avignon, Orange, Montélimar, Valence et Vienne"},
    {"corridor": "Paris>Lyon", "description": "A6 par Évry, Fontainebleau, Auxerre et Mâcon"},
    {"corridor": "Lyon>Paris", "description": "A6 vers le nord par Mâcon, Auxerre et Évry"},
    {"corridor": "Paris>Tours", "description": "A10 vers le sud par Orléans et Blois"},
    {"corridor": "Tours>Paris", "description": "A10 vers le nord par Blois et Orléans"},
    {"corridor": "Paris>Bourges", "description": "A10 jusqu'à Orléans puis A71 par Vierzon"},
    {"corridor": "Tours>Bourges", "description": "A85 par Saint-Aignan et Vierzon puis A71"},
    {"corridor": "Issy-les-Moulineaux>Paris",
     "description": "navette urbaine par le périphérique sud et les quais de Seine"},
    {"corridor": "Bourges>Lyon", "description": "N151 et RCEA (N79) par Nevers, Moulins et Mâcon"},
]
VEHICLES = [
    {"vehicle_id": "GA-007-AA", "corridor": "Lyon>Marseille",
     "description": "porteur 19 t à hayon, navette Lyon vers Marseille"},
    {"vehicle_id": "GA-012-AB", "corridor": "Marseille>Lyon",
     "description": "porteur 19 t, navette Marseille vers Lyon"},
    {"vehicle_id": "GA-021-AC", "corridor": "Paris>Tours",
     "description": "porteur 12 t, navette Paris vers Tours"},
    {"vehicle_id": "GA-033-AD", "corridor": "Paris>Lyon",
     "description": "semi-remorque, navette Paris vers Lyon"},
    {"vehicle_id": "GA-044-AE", "corridor": "Tours>Bourges",
     "description": "fourgon 20 m³, navette Tours vers Bourges"},
    {"vehicle_id": "GA-055-AF", "corridor": "Issy-les-Moulineaux>Paris",
     "description": "fourgon électrique, navette urbaine"},
]
CASES = [
    {
        "id": "neige-a7",
        "incident_id": "INC-DEMO-0101",
        "received_at": "2026-12-16T10:41:00Z",
        "title": "Bulletin neige et verglas, poids lourds interdits sur l'A7",
        "text": (
            "BULLETIN VIGILANCE ORANGE NEIGE-VERGLAS (Drôme / Ardèche) - MAJ 11h35\n"
            "Arrêté préfectoral : interdiction de circulation des PL > 7,5 t sur l'A7 entre "
            "Montélimar-Nord et Valence-Sud, dans les 2 sens, à partir de 14h00. Stockage des "
            "PL sur l'aire de Saulce. Levée possible en soirée selon l'évolution. RN7 très "
            "déconseillée (verglas). Rien de signalé au nord de Valence pour l'instant."
        ),
        "why_regex_fails": "aucun dépôt n'est nommé : Montélimar et Valence ne sont pas des villes "
                           "R4T, mais elles coupent Lyon>Marseille et Marseille>Lyon",
    },
    {
        "id": "vienne-hayon",
        "incident_id": "INC-DEMO-0102",
        "received_at": "2026-12-16T10:58:00Z",
        "title": "Message chauffeur : bouchon vers Vienne et hayon défaillant",
        "text": (
            "slt la tour, ici GA-007-AA. gros bouchon a hauteur de Vienne sens sud, accident "
            "apparemment, ça roule au pas depuis 20 min. en + le hayon fait des siennes il "
            "remonte plus qu'à moitié, pas sûr de pouvoir décharger les palettes à Marseille. "
            "je continue ou je repasse au dépôt ?"
        ),
        "why_regex_fails": "deux faits dans un message (bouchon sur le corridor ET équipement du "
                           "véhicule) ; « Marseille » est la destination, pas le lieu de l'incident",
    },
    {
        "id": "a10-negation",
        "incident_id": "INC-DEMO-0103",
        "received_at": "2026-12-16T09:52:00Z",
        "title": "Rectificatif : l'A10 n'est finalement plus coupée",
        "text": (
            "RECTIFICATIF 10h52 - ignorer le message précédent annonçant la fermeture totale. "
            "L'A10 n'est finalement plus coupée entre Orléans et Blois : circulation rétablie, "
            "sauf voie de droite neutralisée en direction de Paris jusqu'à 16h (évacuation d'un "
            "PL accidenté). Ralentissements légers à prévoir."
        ),
        "why_regex_fails": "négation et rectificatif : « coupée » et « fermeture totale » sont "
                           "présents mais niés ; seul le sens vers Paris garde une gêne légère",
    },
    {
        "id": "neige-lyon",
        "incident_id": "evt-blizzard-lyon-20261217",
        "received_at": "2026-12-17T06:40:00Z",
        "title": "Blizzard secteur Lyon (flux grands comptes, jeudi 17/12 à 7 h 40)",
        "text": (
            "ALERTE METEO 07h40 - BLIZZARD SECTEUR LYON !! neige + verglas, visibilité < 50 m. "
            "Préfecture du Rhône : PL > 3,5 t interdits sur l'A89 (Balbigny > Lyon), sur l'A6 "
            "entre Villefranche-sur-Saône et Lyon et sur l'A47 Givors / St-Étienne ; route fermée "
            "secteur Lyon. Levée possible en fin d'après-midi pour les VL, réouverture PL annoncée "
            "lundi 21/12 au matin. Contrairement à ce qui circule, l'A7 au sud de Vienne n'est PAS "
            "fermée (ça roule vers Valence). RAS sur l'A10 et en IDF. Manif prévue au Vieux-Port "
            "à Marseille cet aprem, sans rapport avec nos quais."
        ),
        "why_regex_fails": "« fermée » est nié pour l'A7, Marseille et l'IDF sont cités sans être "
                           "touchés, et les routes d'accès (A89, A6, A47) ne sont pas des dépôts",
        "corridors": [
            {"corridor": "Tours>Lyon",
             "description": "A85 et A71 par Vierzon, puis A89 par Clermont-Ferrand et Balbigny"},
            {"corridor": "Bourges>Lyon",
             "description": "RCEA (N79) par Moulins et Mâcon, puis A6 par Villefranche-sur-Saône"},
            {"corridor": "Paris>Lyon",
             "description": "A6 par Auxerre, Mâcon et Villefranche-sur-Saône"},
            {"corridor": "Issy-les-Moulineaux>Lyon",
             "description": "A6 par Évry, Auxerre, Mâcon et Villefranche-sur-Saône"},
            {"corridor": "Lyon>Marseille",
             "description": "sortie de Lyon puis A7 vers le sud par Vienne, Valence et Orange"},
            {"corridor": "Lyon>Tours",
             "description": "A89 vers Clermont-Ferrand par Balbigny, puis A71 et A85 par Vierzon"},
            {"corridor": "Lyon>Lyon", "description": "tournées locales de l'agglomération lyonnaise"},
            {"corridor": "Marseille>Marseille",
             "description": "tournées locales de l'agglomération marseillaise"},
            {"corridor": "Tours>Tours", "description": "tournées locales de l'agglomération de Tours"},
            {"corridor": "Paris>Paris", "description": "tournées locales de Paris intra-muros"},
            {"corridor": "Tours>Paris", "description": "A10 vers le nord par Blois et Orléans"},
            {"corridor": "Tours>Issy-les-Moulineaux",
             "description": "A10 vers le nord par Blois et Orléans, puis A10 et N118 jusqu'à "
                            "Issy-les-Moulineaux"},
            {"corridor": "Marseille>Tours",
             "description": "A9 et A75 par Clermont-Ferrand, puis A71 et A85 par Vierzon, sans "
                            "passer par Lyon"},
        ],
        "vehicles": [
            {"vehicle_id": "VAN-TRS-01", "corridor": "Tours>Lyon",
             "description": "fourgon de la tournée TOUR-TRS-LYO-20261217"},
            {"vehicle_id": "VAN-LYO-01", "corridor": "Lyon>Lyon",
             "description": "fourgon de tournée locale à Lyon"},
            {"vehicle_id": "VAN-MRS-01", "corridor": "Marseille>Marseille",
             "description": "fourgon de tournée locale à Marseille"},
        ],
    },
]
PALANTIR = ROOT / "docs" / "demo" / "palantir" / "impact-neige-lyon.json"

_DEPOTS = ("Paris", "Issy-les-Moulineaux", "Lyon", "Marseille", "Tours", "Bourges")


def naive_baseline(text, corridors=CORRIDORS):
    """Ce que ferait un if/else à mots-clés : sert seulement de contre-exemple."""
    blocked = bool(re.search(r"coup|ferm|bloqu|interdi", text, re.IGNORECASE))
    kind = "weather" if re.search(r"neige|verglas", text, re.I) else (
        "road" if re.search(r"bouchon|accident|A\d+", text) else "other")
    named = {city for city in _DEPOTS if city.lower() in text.lower()}
    hits = [item["corridor"] for item in corridors
            if named & set(item["corridor"].split(">"))]
    return {"type": kind, "blocked": blocked, "corridors": hits}


class ReplayClient:
    """Rejoue une réponse enregistrée ou écrite à la main ; refuse un jeu de questions différent."""

    def __init__(self, recorded):
        self.recorded = recorded

    def request(self, method, url, *, scope, json=None, params=None):
        if set(json["questions"]) != set(self.recorded["answers"]):
            raise RuntimeError("Recorded answers do not match impact-questions.v1 keys.")
        return self.recorded


class RecordingClient:
    def __init__(self, client):
        self.client, self.response = client, None

    def request(self, *args, **kwargs):
        self.response = self.client.request(*args, **kwargs)
        return self.response


class TimedSession(requests.Session):
    """Measures only the HTTP round trip, not the Azure CLI token acquisition."""

    latency_ms = None

    def request(self, *args, **kwargs):
        start = time.perf_counter()
        try:
            return super().request(*args, **kwargs)
        finally:
            self.latency_ms = round((time.perf_counter() - start) * 1000)


def _summary(case, matrix):
    lines = [f"\n=== {case['id']} : {case['title']}", case["text"]]
    naive = naive_baseline(case["text"], _network(case)[0])
    lines.append(f"-- if/else : type={naive['type']} bloqué={naive['blocked']} "
                 f"corridors={naive['corridors'] or 'aucun'}")
    lines.append(f"   pourquoi il échoue : {case['why_regex_fails']}")
    if matrix.get("incident") is None:
        lines.append(f"-- Decision-1.1 indisponible : {matrix.get('error', {}).get('code')}")
        return "\n".join(lines)
    incident = matrix["incident"]
    lines.append(
        f"-- matrice ({'SIMULÉE' if matrix['simulated'] else 'réelle'}) : "
        f"type={incident['type']['choice']} p={incident['type']['p']} "
        f"gravité={incident['severity_score']} durée={incident['duration']['choice']} "
        f"route globale={matrix['route']}"
    )
    for corridor in matrix["corridors"]:
        if corridor["p_affected"] >= 0.15:
            lines.append(f"   {corridor['corridor']:<28} p={corridor['p_affected']:.2f} "
                         f"retard≈{corridor['expected_delay_min']:.0f} min  {corridor['route']}")
    for vehicle in matrix["vehicles"]:
        if vehicle["p_unavailable"] >= 0.15:
            lines.append(f"   {vehicle['vehicle_id']:<28} indisponible p="
                         f"{vehicle['p_unavailable']:.2f}  {vehicle['route']}")
    quiet = sum(item["p_affected"] < 0.15 for item in matrix["corridors"])
    lines.append(f"   ({quiet} corridors écartés avec p < 0,15)")
    for question in matrix["questions_for_humans"]:
        lines.append(f"   ? [{question['to_role']}] {question['question']} ({question['reason']})")
    return "\n".join(lines)


def _network(case):
    return case.get("corridors", CORRIDORS), case.get("vehicles", VEHICLES)


def run(live=False, record=False, as_json=False, case_ids=None, palantir=False, out=print):
    matrices = []
    for case in CASES:
        if case_ids and case["id"] not in case_ids:
            continue
        corridors, vehicles = _network(case)
        questions, *_ = build_impact_questions(case["text"], corridors, vehicles)
        if live:
            from r4t_ai.transport import AzureTransport

            session = TimedSession()
            client = RecordingClient(AzureTransport(session=session))
            service = DecisionService(client, Settings.from_env())
        else:
            fixture = json.loads((FIXTURES / f"{case['id']}.json").read_text(encoding="utf-8"))
            client = ReplayClient(fixture["response"])
            service = DecisionService(client, Settings("https://replay.services.ai.azure.com",
                                                       "", ""))
        matrix = assess_incident_impact(
            case["text"], corridors, vehicles, received_at=case["received_at"],
            incident_id=case["incident_id"], service=service, simulated=not live,
        )
        matrices.append(matrix)
        latency = session.latency_ms if live else fixture.get("latency_ms")
        if live and record and client.response is not None and matrix.get("incident"):
            (FIXTURES / f"{case['id']}.json").write_text(json.dumps({
                "case": case["id"], "origin": "live Microsoft-Decision-1.1 response",
                "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "latency_ms": latency, "question_version": QUESTION_VERSION,
                "response": client.response,
            }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if palantir and case["id"] == "neige-lyon" and matrix.get("incident"):
            PALANTIR.parent.mkdir(parents=True, exist_ok=True)
            PALANTIR.write_text(json.dumps({"text": case["text"], **matrix},
                                           ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        out(json.dumps(matrix, ensure_ascii=False, indent=1) if as_json
            else _summary(case, matrix) + f"\n   ({len(questions)} questions en 1 requête, "
            f"aller-retour HTTP {latency if latency is not None else '?'} ms)")
    return matrices


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="appeler Microsoft-Decision-1.1")
    parser.add_argument("--record", action="store_true", help="avec --live : enregistrer")
    parser.add_argument("--json", action="store_true", help="imprimer les matrices complètes")
    parser.add_argument("--case", action="append", choices=[case["id"] for case in CASES])
    parser.add_argument("--palantir", action="store_true",
                        help=f"écrire {PALANTIR.relative_to(ROOT).as_posix()}")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    matrices = run(live=args.live, record=args.record, as_json=args.json,
                   case_ids=args.case, palantir=args.palantir)
    return 0 if all(matrix.get("incident") for matrix in matrices) else 1


if __name__ == "__main__":
    sys.exit(main())
