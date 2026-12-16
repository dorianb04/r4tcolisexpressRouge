"""Box Radar parcel ontology: the single source of truth for object, link, action and function types.

``ontology.json`` is plain data; this module only loads it and checks its internal consistency.
Checks needing other packages (importable modules, OpenAPI routes, ORM columns) live in the tests
so that loading the ontology never imports the services it describes.
"""

import json
from functools import cache
from pathlib import Path

PATH = Path(__file__).with_name("ontology.json")
CARDINALITIES = {"1:1", "1:N", "N:1", "N:N"}
STATUSES = {"existing", "proposed"}
FUNCTION_STATUSES = {"existing", "planned"}
KINDS = {"entity", "event", "epistemic"}
BINDINGS = ("sql", "engine", "action", "derived")


class OntologyError(ValueError):
    pass


@cache
def _cached():
    return json.loads(PATH.read_text(encoding="utf-8"))


def load(path=None):
    """Return the ontology as a fresh dict, after validating it."""
    data = json.loads(Path(path).read_text(encoding="utf-8")) if path else json.loads(
        json.dumps(_cached())
    )
    errors = validate(data)
    if errors:
        raise OntologyError("; ".join(errors))
    return data


def _duplicates(ids):
    seen, dup = set(), []
    for item in ids:
        if item in seen:
            dup.append(item)
        seen.add(item)
    return dup


def _sql_errors(where, refs, sources):
    errors = []
    for ref in refs:
        table, _, column = ref.rpartition(".")
        if table not in sources:
            errors.append(f"{where}: unknown table {table}")
        elif column not in sources[table]["columns"]:
            errors.append(f"{where}: unknown column {ref}")
    return errors


def _binding_errors(where, item, functions, actions, sources):
    errors = []
    if not any(item.get(key) for key in BINDINGS):
        errors.append(f"{where}: no source of truth ({', '.join(BINDINGS)})")
    errors += _sql_errors(where, item.get("sql", []), sources)
    if item.get("engine") and item["engine"] not in functions:
        errors.append(f"{where}: unknown engine {item['engine']}")
    if item.get("action") and item["action"] not in actions:
        errors.append(f"{where}: unknown action {item['action']}")
    return errors


def validate(data):
    """Return the list of consistency errors (empty when the ontology is coherent)."""
    errors = []
    types = set(data["property_types"])
    sources = data["sources"]
    objects = {o["id"]: o for o in data["object_types"]}
    links = {link["id"]: link for link in data["link_types"]}
    actions = {a["id"]: a for a in data["action_types"]}
    functions = {f["id"]: f for f in data["functions"]}
    personas = {p["id"] for p in data["personas"]}
    roles = set(data["roles"])
    for kind, items in (
        ("object", data["object_types"]), ("link", data["link_types"]),
        ("action", data["action_types"]), ("function", data["functions"]),
        ("persona", data["personas"]),
    ):
        errors += [f"duplicate {kind} {i}" for i in _duplicates(x["id"] for x in items)]
    errors += [f"id collision {i}" for i in sorted(set(objects) & set(links))]
    for persona in data["personas"]:
        errors += [f"persona {persona['id']}: unknown role {r}" for r in persona["roles"]
                   if r not in roles]

    for obj in data["object_types"]:
        oid = obj["id"]
        if obj["status"] not in STATUSES:
            errors.append(f"object {oid}: bad status {obj['status']}")
        if obj["kind"] not in KINDS:
            errors.append(f"object {oid}: bad kind {obj['kind']}")
        if obj.get("parent") and obj["parent"] not in objects:
            errors.append(f"object {oid}: unknown parent {obj['parent']}")
        names = [p["name"] for p in obj["properties"]]
        errors += [f"object {oid}: duplicate property {n}" for n in _duplicates(names)]
        if not obj.get("parent") and obj["key"] not in names:
            errors.append(f"object {oid}: key {obj['key']} is not a property")
        for table in obj.get("sql_filters", {}):
            if table not in sources:
                errors.append(f"object {oid}: filter on unknown table {table}")
        for prop in obj["properties"]:
            where = f"property {oid}.{prop['name']}"
            if prop["type"] not in types:
                errors.append(f"{where}: unknown type {prop['type']}")
            errors += _binding_errors(where, prop, functions, actions, sources)

    for link in data["link_types"]:
        where = f"link {link['id']}"
        for end in ("from", "to"):
            if link[end] not in objects:
                errors.append(f"{where}: unknown endpoint {link[end]}")
        if link["cardinality"] not in CARDINALITIES:
            errors.append(f"{where}: bad cardinality {link['cardinality']}")
        if link["status"] not in STATUSES:
            errors.append(f"{where}: bad status {link['status']}")
        if not isinstance(link["probabilistic"], bool):
            errors.append(f"{where}: probabilistic must be a boolean")
        if link["probabilistic"] and link.get("engine") not in functions:
            errors.append(f"{where}: a probabilistic link needs the engine that sets p")
        errors += _binding_errors(where, link, functions, actions, sources)

    for action in data["action_types"]:
        where = f"action {action['id']}"
        if action["status"] not in STATUSES:
            errors.append(f"{where}: bad status {action['status']}")
        if action["status"] == "existing" and not (
            action.get("route") or action.get("implementation")
        ):
            errors.append(f"{where}: an existing action needs a route or an implementation")
        if action["status"] == "proposed" and (action.get("route") or action.get("implementation")):
            errors.append(f"{where}: a proposed action must not claim a route")
        for ref in action["applies_to"]:
            if ref not in objects:
                errors.append(f"{where}: applies to unknown object {ref}")
        errors += [f"{where}: unknown persona {p}" for p in action["personas"] if p not in personas]
        errors += [f"{where}: unknown role {r}" for r in action["roles"] if r not in roles]
        effects = action["effects"]
        for ref in effects["creates"] + effects["updates"]:
            if ref not in objects:
                errors.append(f"{where}: effect on unknown object {ref}")
        for ref in action["rules"] + effects["notifications"]:
            if ref not in functions:
                errors.append(f"{where}: unknown function {ref}")
        errors += [f"{where}: unknown table {t}" for t in effects["tables"] if t not in sources]

    for function in data["functions"]:
        where = f"function {function['id']}"
        if function["status"] not in FUNCTION_STATUSES:
            errors.append(f"{where}: bad status {function['status']}")
        if function["status"] == "existing" and not function.get("callable"):
            errors.append(f"{where}: an existing function needs a callable")
        if function["status"] == "planned" and not function.get("branch"):
            errors.append(f"{where}: a planned function needs its branch")
    return errors


def summary(data):
    """Counts used by reports and documentation."""
    actions = data["action_types"]
    return {
        "object_types": len(data["object_types"]),
        "link_types": len(data["link_types"]),
        "probabilistic_links": sum(link["probabilistic"] for link in data["link_types"]),
        "action_types": len(actions),
        "existing_actions": sum(a["status"] == "existing" for a in actions),
        "proposed_actions": sum(a["status"] == "proposed" for a in actions),
        "functions": len(data["functions"]),
        "planned_functions": sum(f["status"] == "planned" for f in data["functions"]),
    }
