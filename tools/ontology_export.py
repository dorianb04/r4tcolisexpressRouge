"""Export the parcel ontology (src/r4t_ontology/ontology.json) to OWL/Turtle, Mermaid and SQL views.

Deterministic: same JSON, same bytes. Standard library only.

    python tools/ontology_export.py          # rewrite the generated files
    python tools/ontology_export.py --check  # fail if a generated file is stale
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_ontology import load, summary  # noqa: E402

TTL = ROOT / "docs" / "ontologie" / "r4t-colis.ttl"
DOC = ROOT / "docs" / "ontologie.md"
SQL = ROOT / "tools" / "sql" / "vues-ontologie.sql"
BEGIN = "<!-- DEBUT GENERE : tools/ontology_export.py — ne pas modifier à la main -->"
END = "<!-- FIN GENERE -->"
BASE_LINK = "LienProbabiliste"
ANNOTATIONS = {
    "status": "Statut : existing (existe dans le code), proposed ou planned (pas encore construit).",
    "kind": "Nature du type d'objet : entity, event ou epistemic.",
    "unit": "Unité de mesure de la propriété.",
    "sourceOfTruth": "Colonne SQL (schéma.table.colonne) qui fait foi.",
    "engine": "Fonction (moteur) qui calcule la valeur ou la probabilité.",
    "cardinality": "Cardinalité du lien (1:1, 1:N, N:1, N:N).",
    "probabilistic": "Vrai si le lien porte une probabilité p fixée par un moteur.",
    "actionType": "Type d'action gouvernée applicable à ce type d'objet.",
    "function": "Fonction (logique de code) qui alimente ce type d'objet.",
}


def literal(value):
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{text}"'


def all_properties(data, obj):
    objects = {o["id"]: o for o in data["object_types"]}
    parent = objects.get(obj.get("parent"))
    return (all_properties(data, parent) if parent else []) + obj["properties"]


def reified(link):
    return f"Lien{link['id'][0].upper()}{link['id'][1:]}"


def action_ref(action):
    route = action.get("route")
    if route:
        command = f" ({route['command']})" if route.get("command") else ""
        where = f"{route['api']} {route['method']} {route['path']}{command}"
    else:
        where = action.get("implementation") or "à construire"
    return f"{action['id']} [{action['status']}] — {action['label']} — {where}"


def function_ref(function):
    target = function["module"] + (f".{function['callable']}" if function.get("callable") else "")
    branch = f" ({function['branch']})" if function.get("branch") else ""
    return f"{function['id']} [{function['status']}] — {target}{branch}"


def block(subject, pairs):
    lines = [f"{subject} {pairs[0][0]} {pairs[0][1]}"]
    lines += [f"    {p} {o}" for p, o in pairs[1:]]
    return " ;\n".join(lines) + " .\n"


def turtle(data):
    ns, xsd = data["namespace"], data["property_types"]
    functions = {f["id"]: f for f in data["functions"]}
    out = [
        f"# Généré par tools/ontology_export.py depuis src/r4t_ontology/ontology.json "
        f"(version {data['version']}) — ne pas modifier à la main.\n",
        f"@prefix r4t: <{ns}> .\n",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .\n",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n",
        "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n\n",
        block(f"<{ns.rstrip('#')}>", [
            ("a", "owl:Ontology"), ("rdfs:label", literal(data["label"])),
            ("rdfs:comment", literal(data["comment"])),
            ("owl:versionInfo", literal(data["version"])),
            ("r4t:process", literal(data["process"])),
        ]),
        "\n# Propriétés d'annotation (ignorées ou conservées comme métadonnées à l'import)\n",
    ]
    out.append(block("r4t:process", [("a", "owl:AnnotationProperty"),
                                     ("rdfs:label", literal("processus cible"))]))
    for name, comment in ANNOTATIONS.items():
        out.append(block(f"r4t:{name}", [
            ("a", "owl:AnnotationProperty"), ("rdfs:label", literal(name)),
            ("rdfs:comment", literal(comment)),
        ]))

    out.append("\n# Classe de base des liens probabilistes réifiés\n")
    out.append(block(f"r4t:{BASE_LINK}", [
        ("a", "owl:Class"), ("rdfs:label", literal("Lien probabiliste")),
        ("rdfs:comment", literal(
            "Réification d'un lien incertain : source, cible, probabilité p et moteur qui l'a fixée."
        )),
    ]))
    for name, label, rng in (
        ("probability", "Probabilité", xsd["probability"]),
        (f"{BASE_LINK}_moteur", "Moteur", xsd["string"]),
        (f"{BASE_LINK}_evalueLe", "Évalué le", xsd["datetime"]),
    ):
        out.append(block(f"r4t:{name}", [
            ("a", "owl:DatatypeProperty"), ("rdfs:label", literal(label)),
            ("rdfs:domain", f"r4t:{BASE_LINK}"), ("rdfs:range", rng),
        ]))

    actions_by_object, functions_by_object = {}, {}
    for action in data["action_types"]:
        for ref in action["applies_to"]:
            actions_by_object.setdefault(ref, []).append(action_ref(action))
    for obj in data["object_types"]:
        engines = [p["engine"] for p in obj["properties"] if p.get("engine")]
        engines += [link["engine"] for link in data["link_types"]
                    if link["from"] == obj["id"] and link.get("engine")]
        functions_by_object[obj["id"]] = [function_ref(functions[e]) for e in dict.fromkeys(engines)]

    out.append("\n# Types d'objets\n")
    for obj in data["object_types"]:
        pairs = [("a", "owl:Class"), ("rdfs:label", literal(obj["label"])),
                 ("rdfs:comment", literal(obj["comment"]))]
        if obj.get("parent"):
            pairs.append(("rdfs:subClassOf", f"r4t:{obj['parent']}"))
        pairs += [("r4t:status", literal(obj["status"])), ("r4t:kind", literal(obj["kind"]))]
        pairs += [("r4t:actionType", literal(a)) for a in actions_by_object.get(obj["id"], [])]
        pairs += [("r4t:function", literal(f)) for f in functions_by_object[obj["id"]]]
        out.append(block(f"r4t:{obj['id']}", pairs))

    out.append("\n# Propriétés (owl:DatatypeProperty)\n")
    for obj in data["object_types"]:
        for prop in obj["properties"]:
            pairs = [("a", "owl:DatatypeProperty"), ("rdfs:label", literal(prop["label"]))]
            if prop.get("comment"):
                pairs.append(("rdfs:comment", literal(prop["comment"])))
            pairs += [("rdfs:domain", f"r4t:{obj['id']}"), ("rdfs:range", xsd[prop["type"]])]
            if prop.get("unit"):
                pairs.append(("r4t:unit", literal(prop["unit"])))
            pairs += [("r4t:sourceOfTruth", literal(ref)) for ref in prop.get("sql", [])]
            if prop.get("engine"):
                pairs.append(("r4t:engine", literal(prop["engine"])))
            out.append(block(f"r4t:{obj['id']}_{prop['name']}", pairs))

    out.append("\n# Liens (owl:ObjectProperty)\n")
    for link in data["link_types"]:
        pairs = [("a", "owl:ObjectProperty"), ("rdfs:label", literal(link["label"]))]
        if link.get("comment"):
            pairs.append(("rdfs:comment", literal(link["comment"])))
        pairs += [
            ("rdfs:domain", f"r4t:{link['from']}"), ("rdfs:range", f"r4t:{link['to']}"),
            ("r4t:cardinality", literal(link["cardinality"])),
            ("r4t:probabilistic", "true" if link["probabilistic"] else "false"),
            ("r4t:status", literal(link["status"])),
        ]
        pairs += [("r4t:sourceOfTruth", literal(ref)) for ref in link.get("sql", [])]
        if link.get("engine"):
            pairs.append(("r4t:engine", literal(link["engine"])))
        out.append(block(f"r4t:{link['id']}", pairs))

    out.append("\n# Liens probabilistes réifiés (un type d'objet par lien, porteur de r4t:probability)\n")
    for link in (x for x in data["link_types"] if x["probabilistic"]):
        name = reified(link)
        out.append(block(f"r4t:{name}", [
            ("a", "owl:Class"), ("rdfs:subClassOf", f"r4t:{BASE_LINK}"),
            ("rdfs:label", literal(f"Lien probabiliste « {link['label']} »")),
            ("rdfs:comment", literal(
                f"{link['from']} {link['label']} {link['to']} avec une probabilité p "
                f"fixée par {link['engine']}."
            )),
            ("r4t:status", literal(link["status"])), ("r4t:engine", literal(link["engine"])),
        ]))
        for end, label in (("from", "source"), ("to", "cible")):
            out.append(block(f"r4t:{name}_{label}", [
                ("a", "owl:ObjectProperty"), ("rdfs:label", literal(label)),
                ("rdfs:domain", f"r4t:{name}"), ("rdfs:range", f"r4t:{link[end]}"),
            ]))
    return "".join(out)


def mermaid(data):
    lines = ["```mermaid", "classDiagram", "  direction LR"]
    for obj in data["object_types"]:
        lines.append(f"  class {obj['id']} {{")
        lines.append(f"    <<{obj['status']}>>")
        lines += [f"    {p['type']} {p['name']}" for p in obj["properties"]]
        lines.append("  }")
    for obj in data["object_types"]:
        if obj.get("parent"):
            lines.append(f"  {obj['parent']} <|-- {obj['id']}")
    for link in data["link_types"]:
        left, right = link["cardinality"].split(":")
        arrow = "..>" if link["probabilistic"] else "-->"
        label = link["label"] + (" · p" if link["probabilistic"] else "")
        label += " · proposé" if link["status"] == "proposed" else ""
        lines.append(f'  {link["from"]} "{left}" {arrow} "{right}" {link["to"]} : {label}')
    lines.append("```")
    return "\n".join(lines)


def cell(text):
    return str(text).replace("|", "\\|")


def generated_doc(data):
    counts = summary(data)
    functions = {f["id"]: f for f in data["functions"]}
    personas = {p["id"]: p["label"] for p in data["personas"]}
    parts = [
        BEGIN, "",
        f"Version {data['version']} : **{counts['object_types']}** types d'objets, "
        f"**{counts['link_types']}** types de liens (dont **{counts['probabilistic_links']}** "
        f"probabilistes), **{counts['action_types']}** types d'actions "
        f"(**{counts['existing_actions']}** existants, **{counts['proposed_actions']}** proposés), "
        f"**{counts['functions']}** fonctions (dont **{counts['planned_functions']}** prévues).",
        "", "### Diagramme de classes", "",
        "Flèche pleine : lien déterministe ; flèche pointillée : lien probabiliste (p). "
        "Stéréotype `<<proposed>>` : type pas encore adossé à une table.", "",
        mermaid(data), "", "### Types d'objets", "",
        "| Type | Statut | Nature | Source de vérité |", "|---|---|---|---|",
    ]
    for obj in data["object_types"]:
        tables = dict.fromkeys(
            ref.rpartition(".")[0] for p in obj["properties"] for ref in p.get("sql", [])
        )
        engines = dict.fromkeys(p["engine"] for p in obj["properties"] if p.get("engine"))
        where = ", ".join([f"`{t}`" for t in tables] + [f"*{e}*" for e in engines]) or "—"
        parts.append(f"| {obj['label']} | {obj['status']} | {obj['kind']} | {cell(where)} |")
    parts += ["", "### Types d'actions", "",
              "| Action | Statut | Route ou code | Personas | Règles et fonctions | Décisions |",
              "|---|---|---|---|---|---|"]
    for action in data["action_types"]:
        route = action.get("route")
        if route:
            command = f" `{route['command']}`" if route.get("command") else ""
            where = f"`{route['api']}` {route['method']} `{route['path']}`{command}"
        elif action.get("implementation"):
            where = f"`{action['implementation']}`"
        else:
            where = "à construire"
        parts.append(
            f"| {action['label']} | {action['status']} | {cell(where)} | "
            f"{', '.join(personas[p] for p in action['personas'])} | "
            f"{', '.join(action['rules']) or '—'} | {', '.join(action['decisions']) or '—'} |"
        )
    parts += ["", "### Fonctions", "", "| Fonction | Statut | Module | Décisions |",
              "|---|---|---|---|"]
    for function in functions.values():
        target = function["module"] + (f".{function['callable']}" if function.get("callable") else "")
        branch = f" (branche `{function['branch']}`)" if function.get("branch") else ""
        parts.append(
            f"| {function['label']} | {function['status']} | `{target}`{branch} | "
            f"{', '.join(function['decisions']) or '—'} |"
        )
    parts += ["", END]
    return "\n".join(parts)


def document(data, current):
    start, end = current.index(BEGIN), current.index(END) + len(END)
    return current[:start] + generated_doc(data) + current[end:]


def views(data):
    out = [
        "-- Généré par tools/ontology_export.py depuis src/r4t_ontology/ontology.json — "
        "ne pas modifier à la main.",
        "-- Vues de noms métier sur les colonnes codées, pour lier l'ontologie Fabric IQ et "
        "son agent de données.",
        "-- NON EXÉCUTÉ : à relire puis appliquer par le responsable des données (CON-007).",
        "-- Une vue par (type d'objet, table source) ; les jointures restent à définir.",
        "IF SCHEMA_ID(N'ontologie') IS NULL EXEC(N'CREATE SCHEMA ontologie');",
        "GO",
    ]
    objects = {o["id"]: o for o in data["object_types"]}
    link_columns = {}
    for link in data["link_types"]:
        for ref in link.get("sql", []):
            table, _, column = ref.rpartition(".")
            for owner in (link["from"], link["to"]):
                owned = {r.rpartition(".")[0] for p in all_properties(data, objects[owner])
                         for r in p.get("sql", [])}
                if table in owned:
                    link_columns.setdefault((owner, table), []).append((column, link["id"]))
                    break
    for obj in data["object_types"]:
        by_table, types = {}, {}
        for prop in all_properties(data, obj):
            for ref in prop.get("sql", []):
                table, _, column = ref.rpartition(".")
                by_table.setdefault(table, []).append((column, prop["name"]))
                types.setdefault(table, set()).add(prop["type"])
        key = next(p for p in all_properties(data, obj) if p["name"] == obj["key"])
        primary = key["sql"][0].rpartition(".")[0] if key.get("sql") else None
        for table, columns in by_table.items():
            columns = columns + link_columns.get((obj["id"], table), [])
            selected = ",\n".join(f"    t.[{c}] AS [{alias}]" for c, alias in columns)
            schema, name = table.split(".")
            lookup = table != primary and "json" not in types[table]
            distinct = " DISTINCT" if obj.get("distinct") or lookup else ""
            where = obj.get("sql_filters", {}).get(table)
            out += [
                f"-- {obj['label']} ← {table}",
                f"CREATE OR ALTER VIEW ontologie.[{obj['id']}_{name}] AS",
                f"SELECT{distinct}\n{selected}",
                f"FROM {schema}.[{name}] AS t" + (f"\nWHERE t.{where}" if where else "") + ";",
                "GO",
            ]
    return "\n".join(out) + "\n"


def outputs(data):
    current = DOC.read_text(encoding="utf-8")
    return {TTL: turtle(data), DOC: document(data, current), SQL: views(data)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="échouer si un fichier est périmé")
    args = parser.parse_args(argv)
    stale = []
    for path, content in outputs(load()).items():
        existing = path.read_text(encoding="utf-8") if path.exists() else None
        if existing == content:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    if args.check and stale:
        print("Fichiers périmés : " + ", ".join(stale), file=sys.stderr)
        return 1
    print("\n".join(stale) if stale else "À jour")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
