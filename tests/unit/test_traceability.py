import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_MODULE = importlib.util.spec_from_file_location("traceability", ROOT / "tools" / "traceability.py")
traceability = importlib.util.module_from_spec(_MODULE)
sys.modules["traceability"] = traceability
_MODULE.loader.exec_module(traceability)

MINI_SPEC = """---
version: "1.2.0"
fr_to_ac_coverage_threshold_pct: 75.0
---

# Démo

## Objectifs produit

**GOAL-001 — Répondre vite.**
- Cible : 100 %. Priorité : MUST.

**GOAL-002 — Indemniser juste.**
- Base : 0 %. Cible : 100 %. Priorité : SHOULD.

## Registre des décisions métier

| ID | Décision | Preuves utilisées | Décideur | Seuil et repli | Source |
|---|---|---|---|---|---|
| DEC-001 | Date limite | Dimensions | Règle déterministe | — | SLA |
| DEC-002 | [Second temps] Position du camion | Rang | Règle | — | CNIL |

## Exigences fonctionnelles

### A. Dépôt

| ID | Exigence | Acteur | Objectifs | Décisions | Priorité |
|---|---|---|---|---|---|
| FR-001 | Enregistrer la prise en charge. | Chauffeur | GOAL-001 | DEC-001 | MUST |
| FR-002 | [Second temps] Montrer le camion. | Destinataire | GOAL-001, GOAL-002 | DEC-002 | COULD |
| FR-003 | Tenir le dossier de preuve. | Tous | GOAL-002 | Toutes | SHOULD |

## Exigences de la fabrique

| ID | Exigence | Objectif |
|---|---|---|
| FAB-001 | Lier chaque exigence à un critère. | GOAL-001 |

## Exigences non fonctionnelles

### Sécurité

- **NFR-001** — Authentification Entra ID.
- **NFR-002** — [à décider] Conservation limitée
  à la tournée.

## Critères d'acceptation

**Date limite**

- **AC-001** — *Étant donné* un colis, *alors* sa date limite est calculée. Couvre : FR-001.
- **AC-002** — [hypothèse] *Étant donné* une remise à 17 h, DEC-001 tranche. Couvre : FR-001,
  NFR-001.

**Suivi**

- **AC-003** — [Second temps] *Étant donné* un arrêt proche, le camion est visible. Couvre : FR-002.

## Matrice de traçabilité

| Exigence | Critères | Exigence | Critères |
|---|---|---|---|
| FR-001 | AC-001 à AC-002 | FR-002 | AC-003 |
| FR-003 | — | | |

**Couverture : 2 exigences sur 3 (67 %).**

## Découpage en tranches

| Tranche | Contenu | Pourquoi à ce moment |
|---|---|---|
| 0 — Fondations | Spécification et journal | Règlement |
| 1 — Le fil d'or minimal | FR-001 ; DEC-001 | Base |
| 2 — Plus tard | FR-002 ; vue destinataire (DEC-002) | Élargissement |

Cette version 1.2.0 est la version de référence.
"""

PY_TESTS = '''import pytest


def test_ac001_deadline_is_computed():
    pass


@pytest.mark.parametrize("hour", [16, 17])
def test_cut_off_hour(hour):
    """Vérifie AC-002 et la règle FR-001."""


class TestAC003:
    def test_truck_visible(self):
        pass


def test_mapped_by_cartography():
    pass


def test_ac099_unknown_criterion():
    pass


def helper_ac001():
    pass
'''

JS_TESTS = """// it("AC-001 commenté", () => {});
/* test("AC-001 bloc commenté") */
describe("AC-002 groupe", () => {
  it("AC-002 affiche la date", () => {});
  it.each([[1, (2)], [")", 3]])("ac003 cas %s", (value) => {});
  it.todo("AC-001 plus tard");
  test.describe("AC-001 sous-groupe", () => {});
  const url = "https://exemple.test/a//b"; test("AC-001 après une URL", () => {});
  test(`ac003 modèle ${url}`, () => {});
});
"""

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
<testcase classname="tests.unit.test_demo" name="test_ac001_deadline_is_computed"/>
<testcase classname="tests.unit.test_demo" name="test_cut_off_hour[16]"/>
<testcase classname="tests.unit.test_demo" name="test_cut_off_hour[17]"><failure/></testcase>
<testcase classname="tests.unit.test_demo.TestAC003" name="test_truck_visible"><skipped/></testcase>
<testcase classname="unit.test_demo" name="test_mapped_by_cartography"/>
</testsuite></testsuites>
"""


def make_repo(tmp_path, spec=MINI_SPEC, files=None, mapping=None):
    files = {"docs/specification.md": spec, **(files or {})}
    if mapping is not None:
        files["tests/traceability-map.json"] = json.dumps(mapping, ensure_ascii=False)
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content, encoding="utf-8")
    return tmp_path


def edit(text, *replacements):
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    return text


def test_spec_tables_bullets_flags_and_versions_are_parsed():
    spec = traceability.parse_spec(MINI_SPEC)
    assert (spec.version, spec.front_version, spec.target, spec.claim) == (
        "1.2.0", "1.2.0", 75.0, (2, 3))
    assert {g.id: (g.title, g.priority) for g in spec.goals.values()} == {
        "GOAL-001": ("Répondre vite", "MUST"), "GOAL-002": ("Indemniser juste", "SHOULD")}
    first, deferred, generic = (spec.requirements[f"FR-00{n}"] for n in (1, 2, 3))
    assert (first.group, first.actor, first.goals, first.decisions, first.priority) == (
        "A. Dépôt", "Chauffeur", ["GOAL-001"], ["DEC-001"], "MUST")
    assert deferred.deferred and deferred.text == "Montrer le camion."
    assert deferred.goals == ["GOAL-001", "GOAL-002"] and deferred.priority == "COULD"
    assert generic.all_decisions and generic.decisions == []
    assert (spec.decisions["DEC-002"].title, spec.decisions["DEC-002"].deferred) == (
        "Position du camion", True)
    assert spec.decisions["DEC-001"].decider == "Règle déterministe"
    assert (spec.nfrs["NFR-002"].category, spec.nfrs["NFR-002"].undecided,
            spec.nfrs["NFR-002"].text) == ("Sécurité", True, "Conservation limitée à la tournée.")
    assert spec.fabs["FAB-001"].goals == ["GOAL-001"]
    ac1, ac2, ac3 = (spec.criteria[f"AC-00{n}"] for n in (1, 2, 3))
    assert (ac1.theme, ac1.text, ac1.covers) == (
        "Date limite", "Étant donné un colis, alors sa date limite est calculée.", ["FR-001"])
    assert ac2.hypothesis and not ac2.deferred
    assert (ac2.covers, ac2.mentions) == (["FR-001", "NFR-001"], ["DEC-001"])
    assert ac3.deferred and not ac3.hypothesis and (ac3.theme, ac3.covers) == ("Suivi", ["FR-002"])


def test_ranges_with_a_are_expanded_in_spec_and_test_texts():
    assert traceability.spec_ids("AC-014 à AC-016, AC-028 ; FR-011 à FR-010") == [
        "AC-014", "AC-015", "AC-016", "AC-028", "FR-010", "FR-011"]
    assert traceability.spec_ids("FR-001, DEC-003 et NFR-006", ("DEC",)) == ["DEC-003"]
    sliced = edit(MINI_SPEC, ("| FR-001 ; DEC-001 |", "| FR-001 à FR-003 ; DEC-001 |"))
    spec = traceability.parse_spec(sliced)
    assert spec.matrix == {"FR-001": ["AC-001", "AC-002"], "FR-002": ["AC-003"], "FR-003": []}
    assert [(s.number, s.title, s.requirements, s.decisions) for s in spec.slices] == [
        ("0", "Fondations", [], []),
        ("1", "Le fil d'or minimal", ["FR-001", "FR-002", "FR-003"], ["DEC-001"]),
        ("2", "Plus tard", ["FR-002"], ["DEC-002"]),
    ]
    assert traceability.ids_in_test_text("test_ac012_x TestAC013 test_ac_014 fr004 nfr006") == [
        "AC-012", "AC-013", "AC-014", "FR-004", "NFR-006"]
    assert traceability.ids_in_test_text("Vérifie AC-014 à AC-016.") == [
        "AC-014", "AC-015", "AC-016"]
    assert traceability.ids_in_test_text("test_load_reaches001 test_fraud001 test_s1") == []


def test_tests_are_linked_by_name_class_docstring_cartography_and_js_title(tmp_path):
    mapping = {
        "_comment": "ignoré",
        "tests/unit/test_demo.py::test_mapped_by_cartography": {
            "ids": ["AC-001"], "why": "Vérifie la date limite."},
        "tests/unit/test_demo.py::test_cut_off_hour[17]": ["fr-001"],
        "tests/unit/test_demo.py::test_missing": {"ids": ["AC-002"], "why": "Renommé ?"},
        "tests/unit/test_demo.py::test_ac001_deadline_is_computed": {
            "ids": ["bad id"], "why": "Identifiant mal formé."},
    }
    root = make_repo(tmp_path, mapping=mapping, files={
        "tests/unit/test_demo.py": PY_TESTS,
        "web/src/a.test.ts": JS_TESTS,
        "web/node_modules/pkg/b.test.ts": 'it("AC-001 dépendance", () => {});',
        "src/terrain/e2e/helpers.ts": 'test("AC-003 parcours e2e", async () => {});',
    })
    assert [test.name for test in traceability.scan_python_tests(root)] == [
        "test_ac001_deadline_is_computed", "test_cut_off_hour", "TestAC003::test_truck_visible",
        "test_mapped_by_cartography", "test_ac099_unknown_criterion"]
    assert [test.id for test in traceability.scan_js_tests(root)] == [
        "src/terrain/e2e/helpers.ts::AC-003 parcours e2e",
        "web/src/a.test.ts::AC-001 après une URL",
        "web/src/a.test.ts::AC-002 affiche la date",
        "web/src/a.test.ts::ac003 cas %s",
        "web/src/a.test.ts::ac003 modèle ${url}",
    ]
    report, scanned = traceability.analyse(root)
    assert scanned == 10
    links = {test["name"]: test["links"] for test in report["tests"]}
    assert links["test_cut_off_hour"] == [
        {"id": "AC-002", "sources": ["docstring"], "known": True},
        {"id": "FR-001", "sources": ["docstring", "cartographie"], "known": True}]
    assert links["TestAC003::test_truck_visible"] == [
        {"id": "AC-003", "sources": ["nom"], "known": True}]
    criteria = {item["id"]: item for item in report["criteria"]}
    assert [(t["test"].split("::")[-1], t["sources"]) for t in criteria["AC-001"]["tests"]] == [
        ("test_ac001_deadline_is_computed", ["nom"]),
        ("test_mapped_by_cartography", ["cartographie"]),
        ("AC-001 après une URL", ["nom"])]
    assert report["orphans"] == {
        "links": [{"test": "tests/unit/test_demo.py::test_ac099_unknown_criterion",
                   "sources": ["nom"], "id": "AC-099"}],
        "map": [
            {"test": "tests/unit/test_demo.py::test_ac001_deadline_is_computed",
             "problem": "identifiant invalide : BAD ID"},
            {"test": "tests/unit/test_demo.py::test_cut_off_hour",
             "problem": "justification (why) absente"},
            {"test": "tests/unit/test_demo.py::test_missing", "problem": "test introuvable"},
        ],
    }
    indicators = {item["key"]: (item["covered"], item["total"]) for item in report["indicators"]}
    assert indicators["ac_automated"] == (3, 3)
    assert indicators["fr_automated"] == (2, 3)
    assert indicators["golden_automated"] == (1, 1)
    requirement = next(item for item in report["requirements"] if item["id"] == "FR-001")
    assert [test["test"] for test in requirement["direct_tests"]] == [
        "tests/unit/test_demo.py::test_cut_off_hour"]


def test_junit_marks_linked_tests_and_verified_indicators(tmp_path):
    mapping = {"tests/unit/test_demo.py::test_mapped_by_cartography": {
        "ids": ["AC-001"], "why": "Classname JUnit relatif à tests/."}}
    root = make_repo(tmp_path, mapping=mapping, files={
        "tests/unit/test_demo.py": PY_TESTS, "test-results.xml": JUNIT,
        "web/src/a.test.ts": JS_TESTS})
    report, _ = traceability.analyse(root, root / "test-results.xml")
    statuses = {test["name"]: test["status"] for test in report["tests"]}
    assert statuses["test_ac001_deadline_is_computed"] == "réussi"
    assert statuses["test_mapped_by_cartography"] == "réussi"
    assert statuses["test_cut_off_hour"] == "échoué"
    assert statuses["TestAC003::test_truck_visible"] == "ignoré"
    assert statuses["AC-002 affiche la date"] == "non exécuté"
    assert {item["id"]: item["status"] for item in report["criteria"]} == {
        "AC-001": "réussi", "AC-002": "échoué", "AC-003": "ignoré"}
    indicators = {item["key"]: (item["covered"], item["total"]) for item in report["indicators"]}
    assert indicators["fr_verified"] == (1, 3) and indicators["ac_verified"] == (1, 3)
    markdown = traceability.render_markdown(report)
    assert "✅ [`test_ac001_deadline_is_computed`](../tests/unit/test_demo.py)" in markdown
    assert "❌ [`test_cut_off_hour`]" in markdown
    assert "⚠️ [`TestAC003::test_truck_visible`]" in markdown
    assert "[`AC-002 affiche la date`](../web/src/a.test.ts) (non exécuté)" in markdown
    without_junit, _ = traceability.analyse(root)
    assert {test["status"] for test in without_junit["tests"]} == {"non exécuté"}


def test_consistency_findings_are_reported(tmp_path):
    spec = edit(
        MINI_SPEC,
        ("| Tous | GOAL-002 | Toutes |", "| Tous | — | Toutes |"),
        ("| FR-001 | Enregistrer la prise en charge. | Chauffeur | GOAL-001 | DEC-001 | MUST |\n",
         "| FR-001 | Enregistrer la prise en charge. | Chauffeur | GOAL-001 | DEC-001 | MUST |\n"
         "| FR-001 | Doublon. | Chauffeur | GOAL-001 | DEC-001 | MUST |\n"),
        ("| CNIL |\n", "| CNIL |\n| DEC-003 | Plan | Colis | Optimiseur | — | — |\n"),
        ("Couvre : FR-002.\n", "Couvre : FR-002.\n"
         "- **AC-004** — *Étant donné* un ajout. Couvre : FR-001, FR-002, FR-099.\n"
         "- **AC-005** — *Étant donné* un critère sans liste.\n"),
        ("| FR-002 | AC-003 |", "| FR-002 | AC-001, AC-003 |"),
        ("2 exigences sur 3", "3 exigences sur 3"),
        ("| Élargissement |\n", "| Élargissement |\n| 3 — Bonus | FR-077 ; DEC-009 | Hors |\n"),
        ("Cette version 1.2.0", "Cette version 1.3.0"),
    )
    report, _ = traceability.analyse(make_repo(tmp_path, spec=spec))
    assert {item["check"]: item["items"] for item in report["findings"]} == {
        "couvre_hors_matrice": ["AC-004 → FR-001", "AC-004 → FR-002"],
        "matrice_hors_couvre": ["FR-002 → AC-001"],
        "fr_sans_critere": ["FR-003"],
        "dec_sans_critere": ["DEC-003"],
        "critere_sans_couvre": ["AC-005"],
        "identifiant_inconnu": [
            "AC-004 cite FR-099", "tranche 3 cite DEC-009", "tranche 3 cite FR-077"],
        "fr_sans_tranche": ["FR-003 (SHOULD)"],
        "dec_sans_tranche": ["DEC-003"],
        "fr_sans_objectif": ["FR-003"],
        "second_temps": ["AC-004 → FR-002"],
        "couverture_annoncee": ["annoncé 3 / 3, calculé 2 / 3"],
        "version": ["front matter 1.2.0, texte 1.3.0"],
        "doublons": ["FR-001"],
    }
    assert "| Exigences FR sans objectif | ⚠️ FR-003 |" in traceability.render_markdown(report)


def test_write_is_deterministic_and_check_detects_stale_files(tmp_path, capsys):
    root = make_repo(tmp_path, files={"tests/unit/test_demo.py": PY_TESTS})
    arguments = ["--root", str(root)]
    assert traceability.main([*arguments, "--check"]) == 1
    assert traceability.main([*arguments, "--write"]) == 0
    md_path, json_path = root / "docs/tracabilite.md", root / "docs/tracabilite.json"
    markdown, snapshot = md_path.read_bytes(), json_path.read_bytes()
    assert markdown.decode("utf-8").startswith(
        "# Traçabilité des exigences\n\n> Généré par `tools/traceability.py` — ne pas éditer")
    assert b"\r\n" not in markdown and json.loads(snapshot)["specification"]["version"] == "1.2.0"
    assert traceability.main([*arguments, "--write"]) == 0
    assert md_path.read_bytes() == markdown and json_path.read_bytes() == snapshot
    md_path.write_bytes(markdown.replace(b"\n", b"\r\n"))
    assert traceability.main([*arguments, "--check"]) == 0
    tests_file = root / "tests/unit/test_demo.py"
    tests_file.write_text(PY_TESTS + "\n\ndef test_unrelated():\n    pass\n", encoding="utf-8")
    assert traceability.main([*arguments, "--check"]) == 0
    tests_file.write_text(PY_TESTS + "\n\ndef test_ac003_new():\n    pass\n", encoding="utf-8")
    capsys.readouterr()
    assert traceability.main([*arguments, "--check"]) == 1
    assert "docs/tracabilite.md, docs/tracabilite.json" in capsys.readouterr().err


def test_summary_min_coverage_and_unreadable_junit(tmp_path, capsys):
    root = make_repo(tmp_path, files={"tests/unit/test_demo.py": PY_TESTS})
    arguments = ["--root", str(root)]
    assert traceability.main([*arguments, "--min-coverage", "60"]) == 0
    summary = capsys.readouterr().out
    assert summary.startswith("### Traçabilité des exigences — spécification 1.2.0")
    assert ("| Exigences FR reliées à au moins un critère automatisé | 2 / 3 (66,7 %) | ≥ 75 % "
            "| ❌ |") in summary
    assert "- Tests analysés : 5, dont 4 reliés à un identifiant" in summary
    assert traceability.main([*arguments, "--min-coverage", "70"]) == 2
    assert "66,7 %" in capsys.readouterr().err
    assert traceability.main([*arguments, "--junit", str(tmp_path / "absent.xml")]) == 3


def test_real_repository_specification_and_cartography(capsys):
    spec = traceability.parse_spec((ROOT / "docs/specification.md").read_text(encoding="utf-8"))
    assert re.fullmatch(r"\d+\.\d+\.\d+", spec.version)
    assert all((spec.goals, spec.requirements, spec.decisions, spec.nfrs, spec.criteria,
                spec.matrix, spec.slices))
    report, scanned = traceability.analyse(ROOT)
    assert report["targets"]["golden_thread_slice"] is not None
    assert scanned >= len(report["tests"]) > 0
    assert not report["orphans"]["map"], "Corriger tests/traceability-map.json"
    assert not [item for item in report["orphans"]["links"] if "cartographie" in item["sources"]]
    assert traceability.main(["--summary"]) == 0
    assert "Exigences FR reliées à au moins un critère automatisé" in capsys.readouterr().out
