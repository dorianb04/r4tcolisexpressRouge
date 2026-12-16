#!/usr/bin/env python3
"""Matrice de traçabilité vivante : spécification → critères d'acceptation → tests.

Lit ``docs/specification.md``, relie chaque identifiant (AC, FR, DEC, NFR…) aux tests qui le
vérifient, puis génère ``docs/tracabilite.md`` et ``docs/tracabilite.json``. Un test est relié
à un identifiant par son nom (``test_ac012_…``, classe ``TestAC012``), sa docstring
(« AC-012 ») ou une entrée justifiée de ``tests/traceability-map.json``. Un critère
d'acceptation est automatisé dès qu'au moins un test lui est relié.

    python tools/traceability.py                 # résumé Markdown (défaut)
    python tools/traceability.py --write         # régénère les deux fichiers
    python tools/traceability.py --check         # code 1 s'ils sont obsolètes
    python tools/traceability.py --summary --junit test-results.xml --min-coverage 80

Codes de sortie : 0 succès ; 1 fichiers obsolètes ; 2 couverture automatisée inférieure à
``--min-coverage`` ; 3 entrée illisible. Bibliothèque standard uniquement.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC_FILE = "docs/specification.md"
MAP_FILE = "tests/traceability-map.json"
MD_FILE = "docs/tracabilite.md"
JSON_FILE = "docs/tracabilite.json"

DEFAULT_TARGET = 80.0  # GOAL-007, si le front matter ne fixe pas fr_to_ac_coverage_threshold_pct.
GOLDEN_TARGET = 100.0  # GOAL-007 : 100 % sur le fil d'or.
EXIT_STALE, EXIT_COVERAGE, EXIT_INPUT = 1, 2, 3

PASSED, FAILED, SKIPPED, NOT_RUN = "réussi", "échoué", "ignoré", "non exécuté"
ICONS = {PASSED: "✅", FAILED: "❌", SKIPPED: "⚠️"}
BY_NAME, BY_DOCSTRING, BY_MAP = "nom", "docstring", "cartographie"

SPEC_ID = re.compile(r"\b([A-Z]{2,4})-(\d{3})\b(?:\s+(?:à|au)\s+\1-(\d{3})\b)?")
# Dans un nom de test, « ac012 » commence le nom, suit un séparateur ou une minuscule
# (TestAC012) : « reaches001 » ne contient donc pas AC-001.
TEST_ID = re.compile(
    r"(?:^|(?<=[^A-Za-z])|(?<=[a-z])(?=[A-Z]))"
    r"((?i:nfr|goal|fab|dec|ac|fr))[-_]?(\d{3})(?!\d)"
    r"(?:\s+(?:à|au)\s+\1[-_]?(\d{3})(?!\d))?"
)
CANONICAL_ID = re.compile(r"[A-Z]{2,4}-\d{3}")
OTHER_ID = re.compile(r"(?:CON|DD|HYP|RSK)-\d{3}")
DASH = r"\s*[—–-]\s*"
DEFERRED = re.compile(r"\[\s*second\s+temps\s*\]", re.IGNORECASE)
HYPOTHESIS = re.compile(r"\[\s*hypoth[eè]se\s*\]", re.IGNORECASE)
UNDECIDED = re.compile(r"\[\s*[àa]\s+d[ée]cider\s*\]", re.IGNORECASE)
PRIORITY = re.compile(r"\b(MUST|SHOULD|COULD|WON'?T)\b")
GOAL_HEADING = re.compile(r"^\*\*(GOAL-\d{3})" + DASH + r"(.+?)\*\*$")
GOAL_PRIORITY = re.compile(r"Priorit[ée]\s*:\s*(MUST|SHOULD|COULD|WON'?T)")
BULLET = re.compile(r"^[-*]\s+\*\*([A-Z]{2,4}-\d{3})\*\*" + DASH + r"(.*)$")
THEME = re.compile(r"^\*\*([^*]+)\*\*$")
EMPHASIS = re.compile(r"\*{1,2}([^*]+)\*{1,2}")
COVERS = re.compile(r"Couvre\s*:\s*(.+)$")
SLICE = re.compile(r"^(\d+)" + DASH + r"(.+)$")
CLAIM = re.compile(r"Couverture\s*:\s*(\d+)\s+exigences?\s+sur\s+(\d+)")
BODY_VERSION = re.compile(r"Cette version\s+(\d+(?:\.\d+)+)\s+est la version de r[ée]f[ée]rence")
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
FRONT_VERSION = re.compile(r"^version:\s*[\"']?([^\"'\s]+)", re.MULTILINE)
FRONT_TARGET = re.compile(r"^fr_to_ac_coverage_threshold_pct:\s*(\d+(?:\.\d+)?)", re.MULTILINE)

JS_SUFFIXES = (
    ".test.ts", ".test.tsx", ".test.js", ".test.jsx", ".test.mjs",
    ".spec.ts", ".spec.tsx", ".spec.js", ".spec.mjs",
)
JS_PRUNED = {
    "node_modules", "dist", "build", "coverage", "playwright-report", "test-results",
    "__pycache__",
}
JS_CALL = re.compile(r"(?<![\w$.])(?:it|test)((?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*\(")
JS_NOT_TESTS = {
    "describe", "step", "use", "extend", "todo", "info", "expect", "setTimeout", "slow",
    "beforeEach", "afterEach", "beforeAll", "afterAll",
}
OPEN_PAREN = re.compile(r"\s*\(")
OPEN_QUOTE = re.compile(r"\s*(['\"`])")


class InputError(Exception):
    """Entrée illisible : spécification, fichier de test, cartographie ou rapport JUnit."""


@dataclass
class Goal:
    id: str
    title: str
    priority: str | None = None


@dataclass
class Requirement:
    id: str
    text: str
    group: str
    actor: str
    goals: list[str]
    decisions: list[str]
    all_decisions: bool
    priority: str | None
    deferred: bool


@dataclass
class Decision:
    id: str
    title: str
    decider: str
    deferred: bool


@dataclass
class Nfr:
    id: str
    text: str
    category: str
    undecided: bool


@dataclass
class Fab:
    id: str
    text: str
    goals: list[str]


@dataclass
class Criterion:
    id: str
    theme: str
    text: str
    covers: list[str]
    mentions: list[str]
    hypothesis: bool
    deferred: bool


@dataclass
class Slice:
    number: str
    title: str
    content: str
    reason: str
    requirements: list[str]
    decisions: list[str]


@dataclass
class Spec:
    front_version: str | None = None
    body_version: str | None = None
    target: float = DEFAULT_TARGET
    goals: dict[str, Goal] = field(default_factory=dict)
    requirements: dict[str, Requirement] = field(default_factory=dict)
    decisions: dict[str, Decision] = field(default_factory=dict)
    nfrs: dict[str, Nfr] = field(default_factory=dict)
    fabs: dict[str, Fab] = field(default_factory=dict)
    criteria: dict[str, Criterion] = field(default_factory=dict)
    matrix: dict[str, list[str]] = field(default_factory=dict)
    claim: tuple[int, int] | None = None
    slices: list[Slice] = field(default_factory=list)
    others: set[str] = field(default_factory=set)
    duplicates: list[str] = field(default_factory=list)

    @property
    def version(self) -> str | None:
        return self.body_version or self.front_version

    @property
    def known(self) -> set[str]:
        registries = (
            self.goals, self.requirements, self.decisions, self.nfrs, self.fabs, self.criteria,
        )
        return set(self.others).union(*registries)

    def define(self, registry: dict, item) -> None:
        if item.id in registry:
            self.duplicates.append(item.id)
        else:
            registry[item.id] = item


@dataclass
class ScannedTest:
    id: str
    path: str
    name: str
    kind: str
    name_ids: list[str]
    doc_ids: list[str]
    junit_class: str = ""


@dataclass
class MapEntry:
    test: str
    ids: list[str]
    why: str


def clean(text: str) -> str:
    return " ".join(text.split())


def fold(text: str) -> str:
    """Forme comparable d'un titre : sans accents ni casse, apostrophe droite."""
    ascii_text = unicodedata.normalize("NFKD", text.replace("’", "'")).encode("ascii", "ignore")
    return ascii_text.decode("ascii").casefold()


def _expand(prefix: str, first: str, last: str | None) -> list[str]:
    start, stop = sorted((int(first), int(last or first)))
    return [f"{prefix}-{number:03d}" for number in range(start, stop + 1)]


def spec_ids(text: str, prefixes: tuple[str, ...] = ()) -> list[str]:
    """Identifiants canoniques d'un texte de la spécification, plages « AC-001 à AC-005 »."""
    found: set[str] = set()
    for match in SPEC_ID.finditer(text):
        if not prefixes or match.group(1) in prefixes:
            found.update(_expand(*match.groups()))
    return sorted(found)


def ids_in_test_text(text: str) -> list[str]:
    """Identifiants d'un nom, d'une docstring ou d'un titre de test : ac012, AC-012, AC_012."""
    found: set[str] = set()
    for match in TEST_ID.finditer(text):
        found.update(_expand(match.group(1).upper(), match.group(2), match.group(3)))
    return sorted(found)


def split_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if len(stripped) < 2 or stripped[0] != "|" or stripped[-1] != "|":
        return None
    cells = [cell.strip() for cell in stripped[1:-1].split("|")]
    if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
        return None
    return cells


def table_rows(lines: list[str]) -> list[list[str]]:
    return [cells for cells in map(split_row, lines) if cells]


def split_sections(text: str) -> dict[str, list[str]]:
    """Lignes de chaque section de niveau 2, hors blocs de code."""
    sections: dict[str, list[str]] = {"": []}
    current, fenced = "", False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
            continue
        sections[current].append(line)
    return sections


def section(sections: dict[str, list[str]], title: str) -> list[str]:
    wanted = fold(title)
    return next((lines for name, lines in sections.items() if fold(name).startswith(wanted)), [])


def parse_spec(text: str) -> Spec:
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    spec = Spec()
    front = FRONT_MATTER.match(text)
    if front:
        version = FRONT_VERSION.search(front.group(1))
        target = FRONT_TARGET.search(front.group(1))
        spec.front_version = version.group(1) if version else None
        spec.target = float(target.group(1)) if target else DEFAULT_TARGET
    body = BODY_VERSION.search(text)
    spec.body_version = body.group(1) if body else None
    sections = split_sections(text)
    _parse_goals(section(sections, "Objectifs produit"), spec)
    _parse_decisions(section(sections, "Registre des décisions"), spec)
    _parse_requirements(section(sections, "Exigences fonctionnelles"), spec)
    _parse_fabs(section(sections, "Exigences de la fabrique"), spec)
    _parse_nfrs(section(sections, "Exigences non fonctionnelles"), spec)
    _parse_criteria(section(sections, "Critères d'acceptation"), spec)
    _parse_matrix(section(sections, "Matrice de traçabilité"), spec)
    _parse_slices(section(sections, "Découpage en tranches"), spec)
    spec.others = {cells[0] for cells in table_rows(text.splitlines())
                   if OTHER_ID.fullmatch(cells[0])}
    return spec


def _parse_goals(lines: list[str], spec: Spec) -> None:
    current: Goal | None = None
    for line in lines:
        heading = GOAL_HEADING.match(line.strip())
        if heading:
            current = Goal(heading.group(1), heading.group(2).strip().rstrip("."))
            spec.define(spec.goals, current)
        elif current and current.priority is None and (priority := GOAL_PRIORITY.search(line)):
            current.priority = priority.group(1)


def _parse_decisions(lines: list[str], spec: Spec) -> None:
    for cells in table_rows(lines):
        if re.fullmatch(r"DEC-\d{3}", cells[0]):
            padded = cells + [""] * 4
            title, decider = padded[1], padded[3]
            spec.define(spec.decisions, Decision(
                cells[0], clean(DEFERRED.sub("", title)), decider, bool(DEFERRED.search(title)),
            ))


def _parse_requirements(lines: list[str], spec: Spec) -> None:
    group = ""
    for line in lines:
        if line.startswith("### "):
            group = line[4:].strip()
            continue
        cells = split_row(line)
        if not cells or not re.fullmatch(r"FR-\d{3}", cells[0]):
            continue
        identifier, text, actor, goals, decisions, priority = (cells + [""] * 6)[:6]
        found = PRIORITY.search(priority)
        spec.define(spec.requirements, Requirement(
            id=identifier,
            text=clean(DEFERRED.sub("", text)),
            group=group,
            actor=actor,
            goals=spec_ids(goals, ("GOAL",)),
            decisions=spec_ids(decisions, ("DEC",)),
            all_decisions=bool(re.search(r"\btoutes\b", decisions, re.IGNORECASE)),
            priority=found.group(1) if found else None,
            deferred=bool(DEFERRED.search(text)),
        ))


def _parse_fabs(lines: list[str], spec: Spec) -> None:
    for cells in table_rows(lines):
        if re.fullmatch(r"FAB-\d{3}", cells[0]):
            text, goals = (cells + ["", ""])[1:3]
            spec.define(spec.fabs, Fab(cells[0], clean(text), spec_ids(goals, ("GOAL",))))


def _bullets(lines: list[str]) -> list[tuple[str, str, str]]:
    """(contexte, identifiant, texte) de chaque puce « - **ID** — texte ».

    Le contexte est le dernier titre ### ou la dernière ligne entièrement en gras ; une ligne
    indentée qui suit une puce la prolonge.
    """
    items: list[list[str]] = []
    context, open_item = "", False
    for line in lines:
        stripped = line.strip()
        bullet = BULLET.match(stripped)
        if bullet:
            items.append([context, bullet.group(1), bullet.group(2)])
            open_item = True
        elif open_item and stripped and line[:1].isspace():
            items[-1][2] += " " + stripped
        else:
            open_item = False
            theme = THEME.match(stripped)
            if line.startswith("### "):
                context = line[4:].strip()
            elif theme:
                context = theme.group(1).strip()
    return [(context, identifier, clean(text)) for context, identifier, text in items]


def _parse_nfrs(lines: list[str], spec: Spec) -> None:
    for category, identifier, text in _bullets(lines):
        if identifier.startswith("NFR-"):
            spec.define(spec.nfrs, Nfr(
                identifier, clean(UNDECIDED.sub("", text)), category, bool(UNDECIDED.search(text)),
            ))


def _parse_criteria(lines: list[str], spec: Spec) -> None:
    for theme, identifier, body in _bullets(lines):
        if not identifier.startswith("AC-"):
            continue
        covers = COVERS.search(body)
        text = body[: covers.start()] if covers else body
        spec.define(spec.criteria, Criterion(
            id=identifier,
            theme=theme,
            text=clean(EMPHASIS.sub(r"\1", HYPOTHESIS.sub("", DEFERRED.sub("", text)))),
            covers=spec_ids(covers.group(1)) if covers else [],
            mentions=[mention for mention in spec_ids(text) if mention != identifier],
            hypothesis=bool(HYPOTHESIS.search(text)),
            deferred=bool(DEFERRED.search(text)),
        ))


def _parse_matrix(lines: list[str], spec: Spec) -> None:
    # Chaque ligne aligne plusieurs paires « Exigence | Critères ».
    for cells in table_rows(lines):
        for requirement, criteria in zip(cells[0::2], cells[1::2]):
            if CANONICAL_ID.fullmatch(requirement):
                row = spec.matrix.setdefault(requirement, [])
                row.extend(ac for ac in spec_ids(criteria, ("AC",)) if ac not in row)
    claim = CLAIM.search("\n".join(lines))
    spec.claim = (int(claim.group(1)), int(claim.group(2))) if claim else None


def _parse_slices(lines: list[str], spec: Spec) -> None:
    for cells in table_rows(lines):
        heading = SLICE.match(cells[0])
        if heading:
            content, reason = (cells + ["", ""])[1:3]
            spec.slices.append(Slice(
                heading.group(1), heading.group(2).strip(), clean(content), clean(reason),
                spec_ids(content, ("FR",)), spec_ids(content, ("DEC",)),
            ))


def scan_python_tests(root: Path) -> list[ScannedTest]:
    """Fonctions de test pytest de tests/ ; un test paramétré compte une fois."""
    tests: list[ScannedTest] = []
    for path in sorted((root / "tests").rglob("*.py"), key=lambda item: item.as_posix()):
        if not (path.name.startswith("test_") or path.name.endswith("_test.py")):
            continue
        relative = path.relative_to(root).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
        except (OSError, SyntaxError, UnicodeDecodeError) as error:
            raise InputError(f"test illisible : {relative} ({error})") from error
        tests.extend(_python_tests(tree.body, relative, ()))
    return tests


def _python_tests(body: list[ast.stmt], relative: str, classes: tuple[ast.ClassDef, ...]):
    for node in body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            yield from _python_tests(node.body, relative, (*classes, node))
        elif (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
              and node.name.startswith("test")):
            scope = [cls.name for cls in classes]
            name = "::".join([*scope, node.name])
            docstrings = [ast.get_docstring(item) or "" for item in (*classes, node)]
            yield ScannedTest(
                id=f"{relative}::{name}",
                path=relative,
                name=name,
                kind="python",
                name_ids=ids_in_test_text(" ".join([*scope, node.name])),
                doc_ids=ids_in_test_text("\n".join(docstrings)),
                junit_class=".".join([relative.removesuffix(".py").replace("/", "."), *scope]),
            )


def scan_js_tests(root: Path) -> list[ScannedTest]:
    """Titres des appels test()/it() des fichiers de test JS/TS, hors node_modules."""
    tests: dict[str, ScannedTest] = {}
    for directory, subdirectories, files in os.walk(root):
        subdirectories[:] = sorted(
            name for name in subdirectories if name not in JS_PRUNED and not name.startswith(".")
        )
        for name in sorted(files):
            path = Path(directory, name)
            relative = path.relative_to(root).as_posix()
            if not _is_js_test(relative):
                continue
            try:
                source = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as error:
                raise InputError(f"test illisible : {relative} ({error})") from error
            for title in js_test_titles(source):
                identifier = f"{relative}::{title}"
                tests.setdefault(identifier, ScannedTest(
                    identifier, relative, title, "js", ids_in_test_text(title), [],
                ))
    return sorted(tests.values(), key=lambda test: test.id)


def _is_js_test(relative: str) -> bool:
    if relative.endswith(JS_SUFFIXES):
        return True
    folders = relative.split("/")[:-1]
    return (relative.startswith("src/terrain/") and "e2e" in folders
            and relative.endswith((".ts", ".tsx", ".js", ".mjs")))


def js_test_titles(source: str) -> list[str]:
    """Titres littéraux de test("…"), it('…'), test.skip(`…`) et it.each(…)("…")."""
    code = _mask_js_comments(source)
    titles = []
    for call in JS_CALL.finditer(code):
        modifiers = re.findall(r"[A-Za-z_$][\w$]*", call.group(1))
        if JS_NOT_TESTS.intersection(modifiers):
            continue
        position: int | None = call.end()
        if "each" in modifiers:
            position = _skip_call(code, call.end())
            follow = OPEN_PAREN.match(code, position) if position is not None else None
            position = follow.end() if follow else None
        title = _read_string(code, position) if position is not None else None
        if title:
            titles.append(title)
    return titles


def _mask_js_comments(source: str) -> str:
    """Remplace les commentaires par des espaces sans toucher aux chaînes ni aux positions."""
    masked, quote, index = [], "", 0
    while index < len(source):
        char = source[index]
        if quote:
            step = 2 if char == "\\" else 1
            masked.append(source[index:index + step])
            quote = "" if char == quote else quote
            index += step
        elif char in "'\"`":
            quote = char
            masked.append(char)
            index += 1
        elif source.startswith(("//", "/*"), index):
            closing = "\n" if source[index + 1] == "/" else "*/"
            end = source.find(closing, index + 2)
            end = len(source) if end < 0 else end + (0 if closing == "\n" else 2)
            masked.append(re.sub(r"[^\n]", " ", source[index:end]))
            index = end
        else:
            masked.append(char)
            index += 1
    return "".join(masked)


def _skip_call(code: str, start: int) -> int | None:
    """Position qui suit la parenthèse fermant l'appel ouvert juste avant start."""
    depth, quote, index = 1, "", start
    while index < len(code):
        char = code[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = ""
        elif char in "'\"`":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if not depth:
                return index + 1
        index += 1
    return None


def _read_string(code: str, start: int) -> str | None:
    opening = OPEN_QUOTE.match(code, start)
    if not opening:
        return None
    quote, index, chars = opening.group(1), opening.end(), []
    while index < len(code):
        char = code[index]
        if char == "\\" and index + 1 < len(code):
            chars.append(code[index + 1])
            index += 2
            continue
        if char == quote:
            return clean("".join(chars))
        chars.append(char)
        index += 1
    return None


def load_map(path: Path) -> list[MapEntry]:
    """Cartographie {"chemin::test": {"ids": [...], "why": "..."}} ; clés « _… » ignorées."""
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InputError(f"cartographie illisible : {path.name} ({error})") from error
    if not isinstance(data, dict):
        raise InputError(f"cartographie illisible : {path.name} doit contenir un objet JSON")
    entries = []
    for key, value in data.items():
        if key.startswith("_"):
            continue
        value = {"ids": value} if isinstance(value, list) else value
        ids = value.get("ids") if isinstance(value, dict) else None
        why = value.get("why", "") if isinstance(value, dict) else None
        if (not isinstance(ids, list) or not all(isinstance(item, str) for item in ids)
                or not isinstance(why, str)):
            raise InputError(f"cartographie illisible : entrée {key!r} (attendu ids et why)")
        ids = [item.strip().upper() for item in ids]
        entries.append(MapEntry(_test_key(key), ids, why.strip()))
    return sorted(entries, key=lambda entry: entry.test)


def _test_key(key: str) -> str:
    path, separator, name = key.strip().replace("\\", "/").partition("::")
    if separator and path.endswith(".py"):
        name = name.split("[", 1)[0]
    return f"{path}{separator}{name}"


def read_junit(path: Path) -> dict[tuple[str, str], str]:
    """Statut agrégé par (classname, fonction) ; un cas paramétré en échec fait échouer le test."""
    try:
        document = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise InputError(f"rapport JUnit illisible : {path} ({error})") from error
    collected: dict[tuple[str, str], list[str]] = {}
    for case in document.iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            status = FAILED
        elif case.find("skipped") is not None:
            status = SKIPPED
        else:
            status = PASSED
        key = (case.get("classname", ""), case.get("name", "").split("[", 1)[0])
        collected.setdefault(key, []).append(status)
    return {key: _combine(statuses) for key, statuses in collected.items()}


def _combine(statuses: list[str]) -> str:
    return next((status for status in (FAILED, PASSED, SKIPPED) if status in statuses), NOT_RUN)


def junit_status(test: ScannedTest, results: dict[tuple[str, str], str] | None) -> str:
    if not results or test.kind != "python":
        return NOT_RUN
    function = test.name.rsplit("::", 1)[-1]
    if (test.junit_class, function) in results:
        return results[(test.junit_class, function)]
    # pytest lancé depuis une autre racine : le classname n'est plus qu'un suffixe du module.
    matches = [
        status for (classname, name), status in results.items()
        if name == function and (classname.endswith("." + test.junit_class)
                                 or test.junit_class.endswith("." + classname))
    ]
    return _combine(matches)


def _ordered(sources: set[str]) -> list[str]:
    return [source for source in (BY_NAME, BY_DOCSTRING, BY_MAP) if source in sources]


def _indicator(key: str, label: str, items: list[str], predicate, target: float | None) -> dict:
    covered, total = sum(1 for item in items if predicate(item)), len(items)
    return {
        "key": key,
        "label": label,
        "covered": covered,
        "total": total,
        "pct": round(100 * covered / total, 1) if total else None,
        "target_pct": target,
        "met": None if target is None or not total else 100 * covered / total >= target,
    }


def build_report(
    spec: Spec,
    tests: list[ScannedTest],
    entries: list[MapEntry],
    results: dict[tuple[str, str], str] | None = None,
    junit_label: str | None = None,
) -> dict:
    """Données de la matrice : rendues telles quelles en JSON, mises en forme en Markdown."""
    by_id = {test.id: test for test in tests}
    links: dict[str, dict[str, set[str]]] = {}

    def link(test_id: str, target: str, source: str) -> None:
        links.setdefault(test_id, {}).setdefault(target, set()).add(source)

    for test in tests:
        for target in test.name_ids:
            link(test.id, target, BY_NAME)
        for target in test.doc_ids:
            link(test.id, target, BY_DOCSTRING)
    map_problems = []
    for entry in entries:
        if entry.test not in by_id:
            map_problems.append({"test": entry.test, "problem": "test introuvable"})
        if not entry.why:
            map_problems.append({"test": entry.test, "problem": "justification (why) absente"})
        for target in entry.ids:
            if not CANONICAL_ID.fullmatch(target):
                problem = f"identifiant invalide : {target}"
                map_problems.append({"test": entry.test, "problem": problem})
            elif entry.test in by_id:
                link(entry.test, target, BY_MAP)

    known = spec.known
    statuses = {test_id: junit_status(by_id[test_id], results) for test_id in links}
    tests_for: dict[str, list[dict]] = {}
    orphans = []
    for test_id in sorted(links):
        for target, sources in sorted(links[test_id].items()):
            entry = {"test": test_id, "sources": _ordered(sources)}
            if target in known:
                tests_for.setdefault(target, []).append({**entry, "status": statuses[test_id]})
            else:
                orphans.append({**entry, "id": target})

    criteria_ids = set(spec.criteria)
    covers_of: dict[str, set[str]] = {}
    mentions_of: dict[str, set[str]] = {}
    for criterion in spec.criteria.values():
        for target in criterion.covers:
            covers_of.setdefault(target, set()).add(criterion.id)
        for target in criterion.mentions:
            mentions_of.setdefault(target, set()).add(criterion.id)

    def declared(target: str, with_mentions: bool = False) -> list[str]:
        found = set(spec.matrix.get(target, ())) | covers_of.get(target, set())
        if with_mentions:
            found |= mentions_of.get(target, set())
        return sorted(found & criteria_ids)

    automated = {identifier for identifier in criteria_ids if tests_for.get(identifier)}

    def coverage(related: list[str]) -> dict:
        return {"criteria": related, "automated_criteria": [c for c in related if c in automated]}

    slices_of: dict[str, list[str]] = {}
    for item in spec.slices:
        for target in (*item.requirements, *item.decisions):
            slices_of.setdefault(target, []).append(item.number)
    golden = next((item for item in spec.slices if "fil d'or" in fold(item.title)), None)
    golden = golden or next((item for item in spec.slices if item.number == "1"), None)

    criteria = []
    for criterion in sorted(spec.criteria.values(), key=lambda item: item.id):
        linked = tests_for.get(criterion.id, [])
        criteria.append({
            "id": criterion.id,
            "theme": criterion.theme,
            "text": criterion.text,
            "hypothesis": criterion.hypothesis,
            "deferred": criterion.deferred,
            "covers": criterion.covers,
            "mentions": criterion.mentions,
            "automated": bool(linked),
            "status": _combine([test["status"] for test in linked]) if linked else None,
            "tests": linked,
        })
    verified = {item["id"] for item in criteria if item["status"] == PASSED}

    requirements = [{
        "id": requirement.id,
        "text": requirement.text,
        "group": requirement.group,
        "actor": requirement.actor,
        "priority": requirement.priority,
        "deferred": requirement.deferred,
        "goals": requirement.goals,
        "decisions": requirement.decisions,
        "all_decisions": requirement.all_decisions,
        "slices": slices_of.get(requirement.id, []),
        **coverage(declared(requirement.id)),
        "direct_tests": tests_for.get(requirement.id, []),
    } for requirement in sorted(spec.requirements.values(), key=lambda item: item.id)]

    decisions = []
    for decision in sorted(spec.decisions.values(), key=lambda item: item.id):
        cited_by = sorted(r.id for r in spec.requirements.values() if decision.id in r.decisions)
        related = set(declared(decision.id, with_mentions=True))
        for requirement_id in cited_by:
            related.update(declared(requirement_id))
        decisions.append({
            "id": decision.id,
            "title": decision.title,
            "decider": decision.decider,
            "deferred": decision.deferred,
            "requirements": cited_by,
            "slices": slices_of.get(decision.id, []),
            **coverage(sorted(related)),
            "direct_tests": tests_for.get(decision.id, []),
        })

    nfrs = [{
        "id": nfr.id,
        "category": nfr.category,
        "text": nfr.text,
        "undecided": nfr.undecided,
        **coverage(declared(nfr.id, with_mentions=True)),
        "direct_tests": tests_for.get(nfr.id, []),
    } for nfr in sorted(spec.nfrs.values(), key=lambda item: item.id)]

    goals = [{
        "id": goal.id,
        "title": goal.title,
        "priority": goal.priority,
        "requirements": sorted(r.id for r in spec.requirements.values() if goal.id in r.goals),
        "fabs": sorted(f.id for f in spec.fabs.values() if goal.id in f.goals),
        "direct_tests": tests_for.get(goal.id, []),
    } for goal in sorted(spec.goals.values(), key=lambda item: item.id)]

    fabs = [{
        "id": fab.id, "text": fab.text, "goals": fab.goals,
        "direct_tests": tests_for.get(fab.id, []),
    } for fab in sorted(spec.fabs.values(), key=lambda item: item.id)]

    requirement_by_id = {item["id"]: item for item in requirements}
    slices = [{
        "number": item.number,
        "title": item.title,
        "content": item.content,
        "reason": item.reason,
        "golden_thread": item is golden,
        "requirements": item.requirements,
        "decisions": item.decisions,
        "automated_requirements": [
            r for r in item.requirements
            if r in requirement_by_id and requirement_by_id[r]["automated_criteria"]
        ],
    } for item in spec.slices]

    fr_ids = sorted(requirement_by_id)
    must_ids = [r for r in fr_ids if requirement_by_id[r]["priority"] == "MUST"]
    golden_ids = sorted(set(golden.requirements) & set(fr_ids)) if golden else []
    golden_label = f"Fil d'or (tranche {golden.number})" if golden else "Fil d'or"
    decision_by_id = {item["id"]: item for item in decisions}
    dec_ids = sorted(decision_by_id)

    def has(items_by_id: dict, key: str):
        return lambda identifier: bool(items_by_id[identifier][key])

    def has_verified(identifier: str) -> bool:
        return any(c in verified for c in requirement_by_id[identifier]["criteria"])

    rows = [
        ("fr_declared", "Exigences FR reliées à au moins un critère (spécification)",
         fr_ids, has(requirement_by_id, "criteria"), spec.target),
        ("fr_automated", "Exigences FR reliées à au moins un critère automatisé",
         fr_ids, has(requirement_by_id, "automated_criteria"), spec.target),
        ("fr_must_automated", "dont exigences MUST reliées à un critère automatisé",
         must_ids, has(requirement_by_id, "automated_criteria"), None),
        ("golden_declared", f"{golden_label} : exigences FR reliées à au moins un critère",
         golden_ids, has(requirement_by_id, "criteria"), GOLDEN_TARGET),
        ("golden_automated", f"{golden_label} : exigences FR reliées à un critère automatisé",
         golden_ids, has(requirement_by_id, "automated_criteria"), GOLDEN_TARGET),
        ("dec_declared", "Décisions DEC reliées à au moins un critère",
         dec_ids, has(decision_by_id, "criteria"), spec.target),
        ("dec_automated", "Décisions DEC reliées à au moins un critère automatisé",
         dec_ids, has(decision_by_id, "automated_criteria"), spec.target),
        ("ac_automated", "Critères d'acceptation automatisés (au moins un test relié)",
         sorted(criteria_ids), lambda identifier: identifier in automated, None),
    ]
    if results is not None:
        rows += [
            ("fr_verified", "Exigences FR reliées à un critère vérifié (tests réussis)",
             fr_ids, has_verified, spec.target),
            ("golden_verified", f"{golden_label} : exigences FR reliées à un critère vérifié",
             golden_ids, has_verified, GOLDEN_TARGET),
            ("ac_verified", "Critères d'acceptation vérifiés (tests réussis)",
             sorted(criteria_ids), lambda identifier: identifier in verified, None),
        ]

    return {
        "generator": "tools/traceability.py",
        "specification": {
            "path": SPEC_FILE,
            "version": spec.version,
            "coverage_claim": (
                {"covered": spec.claim[0], "total": spec.claim[1]} if spec.claim else None
            ),
        },
        "targets": {
            "coverage_pct": spec.target,
            "golden_thread_pct": GOLDEN_TARGET,
            "golden_thread_slice": golden.number if golden else None,
        },
        "junit": junit_label,
        "indicators": [_indicator(*row) for row in rows],
        "slices": slices,
        "requirements": requirements,
        "criteria": criteria,
        "decisions": decisions,
        "nfrs": nfrs,
        "goals": goals,
        "fabs": fabs,
        "matrix": {key: sorted(value) for key, value in sorted(spec.matrix.items())},
        "map": [
            {"test": entry.test, "ids": entry.ids, "why": entry.why, "found": entry.test in by_id}
            for entry in entries
        ],
        "tests": [{
            "id": test_id,
            "path": by_id[test_id].path,
            "name": by_id[test_id].name,
            "kind": by_id[test_id].kind,
            "status": statuses[test_id],
            "links": [
                {"id": target, "sources": _ordered(sources), "known": target in known}
                for target, sources in sorted(links[test_id].items())
            ],
        } for test_id in sorted(links)],
        "findings": consistency_findings(spec, declared, decisions, slices_of),
        "orphans": {"links": orphans, "map": map_problems},
    }


def consistency_findings(
    spec: Spec, declared, decisions: list[dict], slices_of: dict[str, list[str]],
) -> list[dict]:
    """Écarts internes à la spécification, signalés et jamais corrigés."""
    known = spec.known
    criteria = sorted(spec.criteria.values(), key=lambda item: item.id)
    requirements = sorted(spec.requirements.values(), key=lambda item: item.id)
    citations: list[tuple[str, str]] = []
    for requirement in requirements:
        citations += [(requirement.id, i) for i in (*requirement.goals, *requirement.decisions)]
    for criterion in criteria:
        citations += [(criterion.id, i) for i in (*criterion.covers, *criterion.mentions)]
    for fab in spec.fabs.values():
        citations += [(fab.id, goal) for goal in fab.goals]
    for target, row in spec.matrix.items():
        citations += [("matrice", target), *((f"matrice ({target})", ac) for ac in row)]
    for item in spec.slices:
        citations += [(f"tranche {item.number}", i) for i in (*item.requirements, *item.decisions)]

    in_matrix = sum(1 for r in requirements if set(spec.matrix.get(r.id, ())) & set(spec.criteria))
    claim = []
    if spec.claim and spec.claim != (in_matrix, len(requirements)):
        claim = [f"annoncé {spec.claim[0]} / {spec.claim[1]}, "
                 f"calculé {in_matrix} / {len(requirements)}"]
    claim_label = "Couverture annoncée sous la matrice" + (
        f" ({spec.claim[0]} exigences sur {spec.claim[1]})" if spec.claim else " (aucune annonce)")
    version = []
    if spec.front_version and spec.body_version and spec.front_version != spec.body_version:
        version = [f"front matter {spec.front_version}, texte {spec.body_version}"]
    version_label = f"Version du front matter et du texte ({spec.version or 'inconnue'})"

    checks = [
        ("couvre_hors_matrice", "« Couvre » d'un critère absent de la matrice", [
            f"{c.id} → {t}" for c in criteria for t in c.covers
            if t in known and (t.startswith("FR-") or t in spec.matrix)
            and c.id not in spec.matrix.get(t, ())
        ]),
        ("matrice_hors_couvre", "Lien de la matrice absent du « Couvre » du critère", [
            f"{t} → {ac}" for t, row in sorted(spec.matrix.items()) for ac in sorted(row)
            if ac in spec.criteria and t not in spec.criteria[ac].covers
        ]),
        ("fr_sans_critere", "Exigences FR sans critère d'acceptation",
         [r.id for r in requirements if not declared(r.id)]),
        ("dec_sans_critere", "Décisions DEC sans critère d'acceptation (FAB-002)",
         [d["id"] for d in decisions if not d["criteria"]]),
        ("critere_sans_couvre", "Critères sans liste « Couvre »",
         [c.id for c in criteria if not c.covers]),
        ("identifiant_inconnu", "Identifiants cités mais non définis",
         sorted({f"{where} cite {i}" for where, i in citations if i not in known})),
        ("fr_sans_tranche", "Exigences FR absentes du découpage en tranches",
         [f"{r.id} ({r.priority or 'sans priorité'})" for r in requirements
          if r.id not in slices_of]),
        ("dec_sans_tranche", "Décisions DEC absentes du découpage en tranches",
         sorted(d for d in spec.decisions if d not in slices_of)),
        ("fr_sans_objectif", "Exigences FR sans objectif",
         [r.id for r in requirements if not r.goals]),
        ("second_temps", "Critère non différé couvrant une exigence « [Second temps] »", [
            f"{c.id} → {t}" for c in criteria if not c.deferred for t in c.covers
            if t in spec.requirements and spec.requirements[t].deferred
        ]),
        ("couverture_annoncee", claim_label, claim),
        ("version", version_label, version),
        ("doublons", "Identifiants définis plusieurs fois", sorted(set(spec.duplicates))),
    ]
    return [{"check": key, "label": label, "items": items} for key, label, items in checks]


def percent(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1f}".replace(".", ",").removesuffix(",0") + " %"


def shorten(text: str, limit: int = 90) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def md_cell(text: str) -> str:
    return text.replace("|", "\\|")


def md_code(text: str) -> str:
    fence = "``" if "`" in text else "`"
    padding = " " if fence == "``" else ""
    return f"{fence}{padding}{md_cell(text)}{padding}{fence}"


def _test_link(entry: dict, with_status: bool) -> str:
    path, _, name = entry["test"].partition("::")
    link = f"[{md_code(name or path)}](../{path})"
    if not with_status:
        return link
    icon = ICONS.get(entry["status"])
    return f"{icon} {link}" if icon else f"{link} ({entry['status']})"


def _tests_cell(entries: list[dict], with_status: bool, separator: str = ", ",
                sources: bool = False) -> str:
    return separator.join(
        _test_link(entry, with_status) + (f" ({', '.join(entry['sources'])})" if sources else "")
        for entry in entries
    )


def _evidence(item: dict, criteria_by_id: dict | None, with_status: bool) -> str:
    """Critères automatisés (et leurs tests si criteria_by_id est fourni), puis liens directs."""
    parts = []
    if criteria_by_id is None:
        parts += [", ".join(item["automated_criteria"])] if item["automated_criteria"] else []
    else:
        parts += [f"{c} : {_tests_cell(criteria_by_id[c]['tests'], with_status)}"
                  for c in item["automated_criteria"]]
    if item["direct_tests"]:
        parts.append("direct : " + _tests_cell(item["direct_tests"], with_status))
    return "<br>".join(parts) or "—"


def _indicator_table(report: dict) -> list[str]:
    rows = ["| Indicateur | Valeur | Cible (GOAL-007) | Atteinte |", "|---|---|---|---|"]
    for item in report["indicators"]:
        target = item["target_pct"]
        goal = "—" if target is None else f"≥ {percent(target)}" if target < 100 else "100 %"
        met = {True: "✅", False: "❌", None: "—"}[item["met"]]
        value = f"{item['covered']} / {item['total']} ({percent(item['pct'])})"
        rows.append(f"| {item['label']} | {value} | {goal} | {met} |")
    return rows


def _requirement_table(requirements: list[dict], criteria_by_id: dict, with_status: bool):
    rows = ["| Exigence | Priorité | Critères | Tests automatisés |", "|---|---|---|---|"]
    for item in requirements:
        flag = " [Second temps]" if item["deferred"] else ""
        label = f"{item['id']}{flag} — {md_cell(shorten(item['text']))}"
        criteria = ", ".join(item["criteria"]) or "—"
        evidence = _evidence(item, criteria_by_id, with_status)
        rows.append(f"| {label} | {item['priority'] or '—'} | {criteria} | {evidence} |")
    return rows


def render_markdown(report: dict) -> str:
    with_status = bool(report["junit"])
    criteria_by_id = {item["id"]: item for item in report["criteria"]}
    requirement_by_id = {item["id"]: item for item in report["requirements"]}
    version = report["specification"]["version"] or "inconnue"
    lines = [
        "# Traçabilité des exigences",
        "",
        "> Généré par `tools/traceability.py` — ne pas éditer à la main.",
        "> Régénérer après toute modification de la spécification, des tests ou de la "
        "cartographie : `python tools/traceability.py --write` ; vérifier que ce fichier est à "
        "jour : `python tools/traceability.py --check`.",
        "",
        f"Sources : [`{SPEC_FILE}`](specification.md) (version {version}), tests Python de "
        f"`tests/`, tests JS/TS du dépôt et [`{MAP_FILE}`](../{MAP_FILE}).",
        "",
        "Un test est relié à un identifiant par son nom (`test_ac012_…`, classe `TestAC012`), sa "
        "docstring (« AC-012 ») ou une entrée justifiée de la cartographie. Un critère "
        "d'acceptation est **automatisé** dès qu'au moins un test lui est relié ; une exigence "
        "l'est dès qu'un de ses critères l'est. Un test relié directement à une exigence "
        "(« direct ») est affiché, mais n'entre pas dans les indicateurs.",
        "",
        f"Résultats des tests : `{report['junit']}` (✅ réussi, ❌ échoué, ⚠️ ignoré)."
        if with_status else
        "Résultats des tests : non fournis, chaque test relié est « non exécuté » "
        "(`--junit test-results.xml` ajoute les statuts ; les fichiers versionnés sont générés "
        "sans).",
        "",
        "## 1. Indicateurs",
        "",
        *_indicator_table(report),
        "",
        "## 2. Couverture par tranche",
        "",
    ]
    for item in report["slices"]:
        lines += [f"### Tranche {item['number']} — {md_cell(item['title'])}", ""]
        if item["golden_thread"]:
            lines += ["Fil d'or : GOAL-007 y vise 100 % des exigences reliées à un critère "
                      "exécutable.", ""]
        members = [requirement_by_id[r] for r in item["requirements"] if r in requirement_by_id]
        if not members and not item["decisions"]:
            content = item["content"].rstrip(".")
            content = md_cell(content[:1].lower() + content[1:])
            lines += [f"Aucune exigence ni décision : {content}.", ""]
            continue
        if members:
            lines += [f"Exigences reliées à un critère automatisé : "
                      f"{len(item['automated_requirements'])} / {len(members)}.", ""]
        if item["decisions"]:
            lines += [f"Décisions : {', '.join(item['decisions'])} (détail en section 4).", ""]
        if members:
            lines += [*_requirement_table(members, criteria_by_id, with_status), ""]
    outside = [item for item in report["requirements"] if not item["slices"]]
    if outside:
        lines += ["### Hors tranche", "", "Exigences absentes du découpage en tranches.", "",
                  *_requirement_table(outside, criteria_by_id, with_status), ""]

    automated = sum(1 for item in report["criteria"] if item["automated"])
    lines += [
        "## 3. Critères d'acceptation",
        "",
        f"{automated} critère(s) automatisé(s) sur {len(report['criteria'])}.",
        "",
        "| Critère | Thème | Marqueurs | Couvre | Tests reliés (source du lien) |",
        "|---|---|---|---|---|",
    ]
    for item in report["criteria"]:
        flags = [label for label, on in (("hypothèse", item["hypothesis"]),
                                         ("second temps", item["deferred"])) if on]
        tests = _tests_cell(item["tests"], with_status, "<br>", sources=True) or "—"
        lines.append(f"| {item['id']} | {md_cell(item['theme']) or '—'} | "
                     f"{', '.join(flags) or '—'} | {', '.join(item['covers']) or '—'} | {tests} |")
    if report["map"]:
        lines += ["", "### Liens déclarés dans la cartographie", "",
                  f"Entrées de [`{MAP_FILE}`](../{MAP_FILE}) et leur justification.", "",
                  "| Test | Identifiants | Justification |", "|---|---|---|"]
        lines += [f"| {_test_link(entry, False)} | {', '.join(entry['ids'])} | "
                  f"{md_cell(entry['why']) or '—'} |" for entry in report["map"]]

    lines += [
        "",
        "## 4. Décisions métier et exigences non fonctionnelles",
        "",
        "### Décisions : DEC → FR → AC",
        "",
        "Une décision est reliée aux critères des exigences qui la citent (colonne « Décisions » "
        "des exigences) et aux critères qui la mentionnent.",
        "",
        "| Décision | Exigences | Critères | Critères automatisés |",
        "|---|---|---|---|",
    ]
    for item in report["decisions"]:
        flag = " [Second temps]" if item["deferred"] else ""
        lines.append(f"| {item['id']}{flag} — {md_cell(item['title'])} | "
                     f"{', '.join(item['requirements']) or '—'} | "
                     f"{', '.join(item['criteria']) or '—'} | "
                     f"{_evidence(item, None, with_status)} |")
    generic = [item["id"] for item in report["requirements"] if item["all_decisions"]]
    if generic:
        lines += ["", f"{', '.join(generic)} : « Toutes » les décisions ; ce lien générique "
                      "n'est pas compté."]
    lines += ["", "### Exigences non fonctionnelles", "",
              "| Exigence | Catégorie | Critères | Critères automatisés |", "|---|---|---|---|"]
    for item in report["nfrs"]:
        flag = " [à décider]" if item["undecided"] else ""
        lines.append(f"| {item['id']}{flag} — {md_cell(shorten(item['text']))} | "
                     f"{md_cell(item['category']) or '—'} | {', '.join(item['criteria']) or '—'} | "
                     f"{_evidence(item, None, with_status)} |")
    others = [item for item in (*report["goals"], *report["fabs"]) if item["direct_tests"]]
    if others:
        lines += ["", "Autres liens directs :", ""]
        lines += [f"- {item['id']} : {_tests_cell(item['direct_tests'], with_status)}"
                  for item in others]

    lines += [
        "",
        "## 5. Cohérence de la spécification",
        "",
        "Contrôles automatiques : les écarts sont à corriger dans la spécification, que l'outil "
        "ne modifie jamais.",
        "",
        "| Contrôle | Résultat |",
        "|---|---|",
    ]
    for item in report["findings"]:
        result = f"⚠️ {md_cell(', '.join(item['items']))}" if item["items"] else "aucun écart"
        lines.append(f"| {item['label']} | {result} |")

    lines += ["", "## 6. Tests orphelins", ""]
    orphans = report["orphans"]
    if not orphans["links"] and not orphans["map"]:
        lines.append("Aucun test ne cite d'identifiant inconnu, et chaque entrée de la "
                     "cartographie désigne un test existant.")
    if orphans["links"]:
        lines += ["Tests citant un identifiant absent de la spécification :", "",
                  "| Test | Identifiant inconnu | Source du lien |", "|---|---|---|"]
        lines += [f"| {_test_link(item, False)} | {item['id']} | {', '.join(item['sources'])} |"
                  for item in orphans["links"]]
        lines.append("")
    if orphans["map"]:
        lines += ["Entrées de la cartographie à corriger :", "",
                  "| Entrée | Problème |", "|---|---|"]
        lines += [f"| {_test_link(item, False)} | {item['problem']} |" for item in orphans["map"]]
    return "\n".join(lines).rstrip() + "\n"


def render_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2) + "\n"


def render_summary(report: dict, scanned: int) -> str:
    """Résumé compact, par exemple pour $GITHUB_STEP_SUMMARY."""
    version = report["specification"]["version"] or "inconnue"
    lines = [f"### Traçabilité des exigences — spécification {version}", "",
             *_indicator_table(report), ""]
    issues = [item for item in report["findings"] if item["items"]]
    if issues:
        details = " ; ".join(f"{item['label']} : {_first(item['items'])}" for item in issues)
        lines.append(f"- Cohérence de la spécification : {len(issues)} contrôle(s) en écart "
                     f"sur {len(report['findings'])} — {details}.")
    else:
        lines.append("- Cohérence de la spécification : aucun écart.")
    anomalies = len(report["orphans"]["links"]) + len(report["orphans"]["map"])
    lines.append(f"- Tests analysés : {scanned}, dont {len(report['tests'])} reliés à un "
                 f"identifiant ; liens orphelins ou à corriger : {anomalies}.")
    if report["junit"]:
        counts = Counter(test["status"] for test in report["tests"])
        lines.append(f"- Tests reliés ({report['junit']}) : {counts[PASSED]} réussi(s), "
                     f"{counts[FAILED]} échoué(s), {counts[SKIPPED]} ignoré(s), "
                     f"{counts[NOT_RUN]} non exécuté(s).")
    lines += ["", f"Détail : `{MD_FILE}` (régénérer : `python tools/traceability.py --write`)."]
    return "\n".join(lines) + "\n"


def _first(items: list[str], limit: int = 5) -> str:
    shown = ", ".join(items[:limit])
    return f"{shown}, … (+{len(items) - limit})" if len(items) > limit else shown


def analyse(root: Path, junit: Path | None = None) -> tuple[dict, int]:
    """Rapport et nombre de tests analysés (ce nombre n'entre pas dans les fichiers générés)."""
    try:
        text = (root / SPEC_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"spécification illisible : {SPEC_FILE} ({error})") from error
    tests = scan_python_tests(root) + scan_js_tests(root)
    results = read_junit(junit) if junit else None
    report = build_report(parse_spec(text), tests, load_map(root / MAP_FILE), results,
                          junit.name if junit else None)
    return report, len(tests)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def _current(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Matrice de traçabilité : spécification → critères d'acceptation → tests.",
        epilog="Codes de sortie : 0 succès, 1 fichiers obsolètes (--check), 2 couverture "
               "inférieure à --min-coverage, 3 entrée illisible.",
    )
    parser.add_argument("--write", action="store_true",
                        help=f"régénère {MD_FILE} et {JSON_FILE}")
    parser.add_argument("--check", action="store_true",
                        help="code 1 si les fichiers versionnés ne sont pas à jour")
    parser.add_argument("--summary", action="store_true",
                        help="résumé Markdown sur la sortie standard (action par défaut)")
    parser.add_argument("--junit", type=Path, metavar="PATH",
                        help="rapport JUnit de pytest : statut des tests reliés")
    parser.add_argument("--min-coverage", type=float, metavar="PCT",
                        help="code 2 si la part des exigences FR reliées à un critère "
                             "automatisé est inférieure à PCT")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    args.root = args.root.resolve()
    try:
        report, scanned = analyse(args.root, args.junit)
    except InputError as error:
        print(f"traceability : {error}", file=sys.stderr)
        return EXIT_INPUT

    code = 0
    outputs = {MD_FILE: render_markdown(report), JSON_FILE: render_json(report)}
    if args.check:
        stale = [name for name, content in outputs.items()
                 if _current(args.root / name) != content]
        if stale:
            print(f"Obsolète : {', '.join(stale)}. Lancer `python tools/traceability.py "
                  "--write` puis committer.", file=sys.stderr)
            code = EXIT_STALE
        else:
            print("Matrice de traçabilité à jour.", file=sys.stderr)
    if args.write:
        for name, content in outputs.items():
            write_text(args.root / name, content)
        print(f"Écrits : {MD_FILE}, {JSON_FILE}.", file=sys.stderr)
    if args.summary or not (args.write or args.check):
        sys.stdout.write(render_summary(report, scanned))
    if args.min_coverage is not None:
        automated = next(item for item in report["indicators"] if item["key"] == "fr_automated")
        share = 100 * automated["covered"] / automated["total"] if automated["total"] else 0.0
        if share < args.min_coverage:
            print(f"Couverture automatisée des exigences FR : {percent(round(share, 1))}, "
                  f"inférieure au minimum de {percent(args.min_coverage)}.", file=sys.stderr)
            code = code or EXIT_COVERAGE
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
