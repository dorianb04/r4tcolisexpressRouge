import copy
import importlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

import r4t_ontology
from parcel_core.auth import ROLES
from parcel_core.database import Base
from r4t_ai.http import SUPPORT_ROLE, TOUR_ROLE

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = {
    "Colis", "Expediteur", "Destinataire", "Commune", "Entrepot", "Camion", "Mission", "Arret",
    "Trajet", "Relais", "Passation", "Preuve", "Imprevu", "Corridor", "Reclamation", "Indemnite",
    "Notification", "Decision", "Question", "Croyance",
}

spec = importlib.util.spec_from_file_location("ontology_export", ROOT / "tools" / "ontology_export.py")
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


@pytest.fixture(scope="module")
def ontology():
    return r4t_ontology.load()


def resolve(reference):
    module, _, qualname = reference.partition(":") if ":" in reference else (reference, "", "")
    target = importlib.import_module(module)
    for part in filter(None, qualname.split(".")):
        target = getattr(target, part)
    return target


def openapi():
    return {
        path.name.removesuffix(".openapi.json"): json.loads(path.read_text(encoding="utf-8"))
        for path in (ROOT / "infra" / "api").glob("*.openapi.json")
    }


def command_enum(document, operation):
    ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    schema = document["components"]["schemas"][ref.rpartition("/")[2]]
    return set(schema["properties"]["action"]["enum"])


def test_ontology_is_self_consistent_and_covers_the_target_process(ontology):
    assert r4t_ontology.validate(ontology) == []
    assert REQUIRED <= {o["id"] for o in ontology["object_types"]}
    assert set(ontology["roles"]) == ROLES | {SUPPORT_ROLE, TOUR_ROLE}
    proposed = {a["id"] for a in ontology["action_types"] if a["status"] == "proposed"}
    assert {"ValiderReplanification", "ProposerCreneau", "PoserQuestion"} <= proposed


def test_validator_reports_broken_references(ontology):
    broken = copy.deepcopy(ontology)
    broken["link_types"][0]["to"] = "Fantome"
    broken["object_types"][0]["properties"][0]["type"] = "money"
    broken["object_types"][0]["properties"][1]["sql"] = ["dbo.Colis.C99"]
    del broken["action_types"][0]["route"], broken["action_types"][0]["implementation"]
    broken["link_types"][1]["probabilistic"] = True
    errors = "\n".join(r4t_ontology.validate(broken))
    for expected in ("unknown endpoint Fantome", "unknown type money", "unknown column dbo.Colis.C99",
                     "needs a route or an implementation", "needs the engine that sets p"):
        assert expected in errors


def test_existing_actions_reference_real_routes_commands_or_code(ontology):
    documents = openapi()
    for action in (a for a in ontology["action_types"] if a["status"] == "existing"):
        route = action.get("route")
        if route:
            document = documents[route["api"]]
            operation = document["paths"][route["path"]][route["method"].lower()]
            commands = set(action.get("commands", []))
            if route.get("command"):
                commands.add(route["command"])
            if commands:
                assert commands <= command_enum(document, operation), action["id"]
        if action.get("implementation"):
            assert callable(resolve(action["implementation"])), action["id"]


def test_existing_functions_are_importable_and_planned_ones_name_their_branch(ontology):
    for function in ontology["functions"]:
        if function["status"] == "existing":
            assert callable(resolve(f"{function['module']}:{function['callable']}")), function["id"]
        else:
            assert function["branch"].startswith("feat/")


def test_demonstrator_bindings_exist_in_the_orm_model(ontology):
    for table, source in ontology["sources"].items():
        if source["origin"] == "demonstrator":
            columns = Base.metadata.tables[table.removeprefix("dbo.")].columns.keys()
            assert set(source["columns"]) <= set(columns), table


def test_export_is_deterministic_and_committed(ontology):
    first, second = export.outputs(ontology), export.outputs(r4t_ontology.load())
    assert first == second
    for path, content in first.items():
        assert path.read_text(encoding="utf-8") == content, f"{path.name} : relancer l'export"


def test_turtle_declares_every_class_property_and_reified_link(ontology):
    ttl = export.turtle(ontology)
    for obj in ontology["object_types"]:
        assert f"\nr4t:{obj['id']} a owl:Class ;" in ttl
        for prop in obj["properties"]:
            assert f"\nr4t:{obj['id']}_{prop['name']} a owl:DatatypeProperty ;" in ttl
    for link in ontology["link_types"]:
        assert f"\nr4t:{link['id']} a owl:ObjectProperty ;" in ttl
        if link["probabilistic"]:
            assert f"\nr4t:{export.reified(link)} a owl:Class ;\n    rdfs:subClassOf r4t:LienProbabiliste" in ttl
    assert "\nr4t:probability a owl:DatatypeProperty ;" in ttl
    for line in filter(None, ttl.splitlines()):
        assert line.startswith(("#", "@prefix ")) or (
            re.match(r"(<https://[^>]+>|r4t:\w+|    [\w:]+) ", line) and line.endswith((" ;", " ."))
        ), line
