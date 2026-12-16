import copy
import hashlib
import json
import runpy
from pathlib import Path

import pytest

from r4t_ai.decisions import DecisionService
from r4t_ai.impact import (
    QUESTION_VERSION,
    SCHEMA,
    TOKEN_BUDGET,
    assess_incident_impact,
    build_impact_questions,
)
from r4t_ai.settings import FOUNDRY_SCOPE, Settings

ROOT = Path(__file__).resolve().parents[2]
TEXT = "Neige : PL interdits sur l'A7 entre Montélimar et Valence dès 14h, levée possible ce soir."
CORRIDORS = [
    {"corridor": "Lyon>Marseille", "description": "A7 par Vienne, Valence et Montélimar"},
    {"corridor": "Paris>Tours", "description": "A10 par Orléans et Blois"},
]
VEHICLES = [
    {"vehicle_id": "GA-007-AA", "corridor": "Lyon>Marseille", "description": "porteur à hayon"},
    {"vehicle_id": "GA-099-ZZ", "description": "fourgon de réserve"},
    {"vehicle_id": "GA-021-AC", "corridor": "Paris>Tours", "description": "porteur 12 t"},
]
QUIET = [0.97, 0.02, 0.008, 0.002]


def choice(probabilities):
    return {"type": "choice", "choice": max(probabilities, key=probabilities.get),
            "probabilities": probabilities}


def score(levels):
    return {"type": "score", "score": sum(i * p for i, p in enumerate(levels)),
            "probabilities": levels}


class FakeImpactClient:
    """Confident defaults; ``overrides`` replaces any answer by question key."""

    def __init__(self, overrides=None, error=None, mutate=None):
        self.overrides, self.error, self.mutate, self.calls = overrides or {}, error, mutate, []

    def request(self, method, url, *, scope, json=None, params=None):
        self.calls.append((method, url, scope, copy.deepcopy(json)))
        if self.error:
            raise self.error
        answers = {}
        for name, question in json["questions"].items():
            if question["type"] == "noul":
                answers[name] = {"type": "noul", "noul": 0.02}
            elif question["type"] == "score":
                answers[name] = score(QUIET)
            else:
                labels = list(question["criteria"])
                answers[name] = choice({label: 0.9 if index == 0 else 0.1 / (len(labels) - 1)
                                        for index, label in enumerate(labels)})
        answers.update(copy.deepcopy(self.overrides))
        response = {"model": "microsoft-decision-1.1", "answers": answers}
        if self.mutate:
            self.mutate(response)
        return response


def assess(client, text=TEXT, corridors=CORRIDORS, vehicles=VEHICLES, **kwargs):
    service = DecisionService(client, Settings("https://example.services.ai.azure.com/", "", ""))
    return assess_incident_impact(
        text, corridors, vehicles, received_at="2026-12-16T11:35:00+01:00",
        incident_id="INC-TEST-1", service=service, **kwargs,
    )


def test_one_request_asks_every_corridor_and_only_concerned_vehicles():
    client = FakeImpactClient()
    assess(client)
    assert len(client.calls) == 1
    method, url, scope, body = client.calls[0]
    assert (method, scope, body["model"]) == ("POST", FOUNDRY_SCOPE, "decision")
    assert url.endswith("/providers/microsoft/v1/systemone")
    questions = body["questions"]
    assert set(questions) == {
        "type", "severity", "duration", "lyo_mrs_affected", "lyo_mrs_delay",
        "par_trs_affected", "par_trs_delay", "v_ga007aa_unavailable", "v_ga021ac_unavailable",
    }
    assert questions["lyo_mrs_affected"]["type"] == "noul"
    assert "Montélimar" in questions["lyo_mrs_affected"]["instructions"]
    assert questions["lyo_mrs_delay"]["type"] == questions["severity"]["type"] == "score"
    assert len(questions["severity"]["criteria"]) == len(questions["lyo_mrs_delay"]["criteria"]) == 4
    assert "inconnue" in questions["duration"]["criteria"]
    assert "never the driver" in questions["v_ga007aa_unavailable"]["instructions"]
    assert body["state"]["incident"] == TEXT


def test_matrix_follows_impact_matrix_v1_contract():
    client = FakeImpactClient({
        "type": choice({"road": 0.8, "weather": 0.1, "vehicle": 0.0, "warehouse": 0.0,
                        "other": 0.1}),
        "severity": score([0.0, 0.2, 0.5, 0.3]),
        "lyo_mrs_affected": {"type": "noul", "noul": 0.9},
        "lyo_mrs_delay": score([0.1, 0.2, 0.4, 0.3]),
        "v_ga007aa_unavailable": {"type": "noul", "noul": 0.1},
    })
    matrix = assess(client)
    assert set(matrix) == {
        "schema", "incident_id", "received_at", "source_sha256", "question_version",
        "model_version", "policy_version", "simulated", "incident", "corridors", "vehicles",
        "route", "questions_for_humans",
    }
    assert matrix["schema"] == SCHEMA and matrix["question_version"] == QUESTION_VERSION
    assert matrix["received_at"] == "2026-12-16T10:35:00Z"
    assert matrix["source_sha256"] == hashlib.sha256(TEXT.encode()).hexdigest()
    assert matrix["model_version"] == "microsoft-decision-1.1"
    assert matrix["simulated"] is False
    assert matrix["incident"]["type"]["choice"] == "road"
    assert matrix["incident"]["severity_score"] == pytest.approx(2.1)
    assert matrix["incident"]["severity_levels"] == {
        "faible": 0.0, "moyenne": 0.2, "forte": 0.5, "bloquante": 0.3,
    }
    lyon = matrix["corridors"][0]
    assert set(lyon) == {"corridor", "p_affected", "delay_levels", "expected_delay_min", "route"}
    assert lyon["corridor"] == "Lyon>Marseille" and lyon["p_affected"] == 0.9
    assert list(lyon["delay_levels"]) == ["aucun", "moins_30", "30_120", "plus_120"]
    assert lyon["expected_delay_min"] == 87.0  # 0.2*15 + 0.4*75 + 0.3*180 (HYP-I01)
    van = matrix["vehicles"][0]
    assert set(van) == {"vehicle_id", "p_affected", "p_unavailable", "delay_levels",
                        "expected_delay_min", "route"}
    assert (van["vehicle_id"], van["p_affected"], van["p_unavailable"]) == ("GA-007-AA", 0.9, 0.1)
    assert van["expected_delay_min"] == 87.0
    json.dumps(matrix, allow_nan=False)


@pytest.mark.parametrize(("p_affected", "route"), [
    (0.85, "automatic"), (0.15, "automatic"), (0.849, "human_validates"),
    (0.40, "human_validates"), (0.59, "human_decides"), (0.5, "human_decides"),
])
def test_noul_confidence_is_max_p_with_inclusive_policy_thresholds(p_affected, route):
    matrix = assess(FakeImpactClient({
        "lyo_mrs_affected": {"type": "noul", "noul": p_affected},
        "lyo_mrs_delay": score([0.0, 0.0, 0.9, 0.1]),
    }))
    assert matrix["corridors"][0]["route"] == route


def test_delay_uncertainty_only_matters_when_the_corridor_is_affected():
    vague = score([0.4, 0.3, 0.2, 0.1])
    quiet = assess(FakeImpactClient({"lyo_mrs_delay": vague}))
    assert quiet["corridors"][0]["route"] == "automatic"
    assert not [q for q in quiet["questions_for_humans"] if "Lyon>Marseille" in q["variable"]]
    hit = assess(FakeImpactClient({
        "lyo_mrs_affected": {"type": "noul", "noul": 0.95}, "lyo_mrs_delay": vague,
    }))
    assert hit["corridors"][0]["route"] == "human_decides" == hit["route"]
    assert any(q["variable"] == "corridors[Lyon>Marseille].delay_levels"
               for q in hit["questions_for_humans"])


@pytest.mark.parametrize("variant", [
    [0.1, 0.2, 0.4, 0.3],
    {"0": 0.1, "1": 0.2, "2": 0.4, "3": 0.3},
    [{"value": i, "label": "x", "probability": p} for i, p in enumerate([0.1, 0.2, 0.4, 0.3])],
])
def test_score_parser_tolerates_documented_distribution_shapes(variant):
    matrix = assess(FakeImpactClient({
        "lyo_mrs_affected": {"type": "noul", "noul": 0.9},
        "lyo_mrs_delay": {"type": "score", "score": 1.9, "probabilities": variant},
    }))
    assert matrix["corridors"][0]["delay_levels"]["30_120"] == 0.4
    assert matrix["corridors"][0]["expected_delay_min"] == 87.0


def test_bare_score_without_distribution_goes_to_a_human():
    matrix = assess(FakeImpactClient({
        "lyo_mrs_affected": {"type": "noul", "probability": 0.9},
        "lyo_mrs_delay": {"type": "score", "score": 1.5},
    }))
    corridor = matrix["corridors"][0]
    assert corridor["p_affected"] == 0.9 and corridor["delay_levels"] == {}
    assert corridor["expected_delay_min"] == 45.0 and corridor["route"] == "human_decides"


@pytest.mark.parametrize("bad", [
    {"type": "noul", "noul": 1.2},
    {"type": "noul", "noul": True},
    {"type": "choice", "choice": "true", "probabilities": {"true": 1.0}},
    {"type": "score", "score": 0.0, "probabilities": [1.0]},
])
def test_malformed_noul_or_score_fails_closed_without_inventing_values(bad):
    matrix = assess(FakeImpactClient({"lyo_mrs_affected": bad}))
    assert matrix["route"] == "human_decides"
    assert matrix["incident"] is None and matrix["corridors"] == matrix["vehicles"] == []
    assert matrix["error"]["code"] == "decision_response_invalid"
    assert matrix["questions_for_humans"][0]["to_role"] == "Tour de contrôle"


@pytest.mark.parametrize("mutate", [
    lambda r: r["answers"]["severity"].update(score=0.5),
    lambda r: r["answers"]["severity"].update(probabilities=[0.5, 0.5, 0.5, 0.5]),
    lambda r: r["answers"]["severity"].update(probabilities={"9": 1.0}),
])
def test_inconsistent_score_is_rejected(mutate):
    matrix = assess(FakeImpactClient(mutate=mutate))
    assert matrix["error"]["code"] == "decision_response_invalid"


def test_transport_failure_returns_an_explicit_human_matrix():
    matrix = assess(FakeImpactClient(error=TimeoutError("secret text")))
    assert matrix["route"] == "human_decides" and matrix["error"]["code"] == "decision_timeout"
    assert "secret" not in json.dumps(matrix)


def test_borderline_variables_become_closed_french_questions_for_the_right_role():
    matrix = assess(FakeImpactClient({
        "lyo_mrs_affected": {"type": "noul", "noul": 0.72},
        "lyo_mrs_delay": score([0.02, 0.03, 0.9, 0.05]),
        "par_trs_affected": {"type": "noul", "noul": 0.03},
        "v_ga007aa_unavailable": {"type": "noul", "noul": 0.5},
    }), text=TEXT + " Ici GA-007-AA, le hayon ne remonte plus.")
    by_variable = {q["variable"]: q for q in matrix["questions_for_humans"]}
    corridor = by_variable["corridors[Lyon>Marseille].p_affected"]
    assert corridor["to_role"] == "Tour de contrôle"
    assert corridor["reason"] == "confiance 0,72 entre 0,60 et 0,85"
    assert corridor["question"].endswith("?") and "Lyon>Marseille" in corridor["question"]
    van = by_variable["vehicles[GA-007-AA].p_unavailable"]
    assert van["to_role"] == "Chauffeur" and van["reason"] == "confiance 0,50 sous 0,60"
    assert "chauffeur" not in van["question"].lower()
    assert not any("Paris>Tours" in variable for variable in by_variable)
    assert matrix["route"] == "human_decides"


def test_unknown_duration_abstention_and_refusal_go_to_humans():
    matrix = assess(FakeImpactClient({
        "duration": choice({"moins_2h": 0.05, "2h_6h": 0.05, "plus_6h": 0.05, "inconnue": 0.85}),
        "par_trs_affected": {"type": "refusal", "name": "par_trs_affected"},
    }))
    paris = matrix["corridors"][1]
    assert paris["p_affected"] == 0.5 and paris["route"] == "human_decides"
    reasons = {q["variable"]: q["reason"] for q in matrix["questions_for_humans"]}
    assert reasons["incident.duration"] == "durée inconnue (abstention du modèle)"
    assert reasons["corridors[Paris>Tours].p_affected"] == "réponse refusée par le modèle"
    assert matrix["incident"]["duration"]["choice"] == "inconnue"


def test_whole_network_fits_one_request_and_inputs_are_validated():
    cities = ["Paris", "Issy-les-Moulineaux", "Lyon", "Marseille", "Tours", "Bourges"]
    corridors = [{"corridor": f"{a}>{b}", "description": f"liaison {a} vers {b}"}
                 for a in cities for b in cities if a != b]
    vehicles = [{"vehicle_id": f"GA-{i:03d}-AA", "corridor": corridors[i]["corridor"]}
                for i in range(30)]
    questions, *_ = build_impact_questions(TEXT, corridors, vehicles)
    assert len(questions) == 3 + 2 * 30 + 30
    assert len(json.dumps(questions, ensure_ascii=False)) / 3 < TOKEN_BUDGET
    assert all(len(key) <= 24 for key in questions)
    with pytest.raises(ValueError):
        build_impact_questions(TEXT, corridors + [{"corridor": "Tours>Tours"}], [])
    with pytest.raises(ValueError):
        build_impact_questions(TEXT, [{"corridor": "Lyon"}], [])
    with pytest.raises(ValueError):
        assess_incident_impact(TEXT, CORRIDORS, [], received_at="2026-12-16T11:35:00",
                               incident_id="X", service=DecisionService(FakeImpactClient(),
                                                                         Settings("", "", "")))


def test_demo_replays_hand_made_answers_as_simulated_and_beats_keywords():
    demo = runpy.run_path(str(ROOT / "tools" / "impact_demo.py"), run_name="impact_demo")
    matrices = {m["incident_id"]: m for m in demo["run"](out=lambda _: None)}
    assert len(matrices) == len(demo["CASES"]) == 4
    assert all(m["simulated"] is True and m["schema"] == SCHEMA for m in matrices.values())
    snow, driver, negated = (matrices[f"INC-DEMO-010{i}"] for i in (1, 2, 3))
    cases = {case["id"]: case for case in demo["CASES"]}
    assert demo["naive_baseline"](cases["neige-a7"]["text"])["corridors"] == []
    assert next(c for c in snow["corridors"] if c["corridor"] == "Lyon>Marseille")[
        "p_affected"] > 0.85
    van = next(v for v in driver["vehicles"] if v["vehicle_id"] == "GA-007-AA")
    assert 0.15 < van["p_unavailable"] and driver["incident"]["type"]["p"]["vehicle"] > 0.3
    assert "Paris>Lyon" in demo["naive_baseline"](cases["a10-negation"]["text"])["corridors"]
    assert next(c for c in negated["corridors"] if c["corridor"] == "Paris>Lyon")[
        "p_affected"] < 0.15


def test_palantir_demo_file_matches_the_engine_and_has_a_what_if_question():
    demo = runpy.run_path(str(ROOT / "tools" / "impact_demo.py"), run_name="impact_demo")
    [matrix] = demo["run"](case_ids=["neige-lyon"], out=lambda _: None)
    recorded = json.loads((ROOT / "docs/demo/palantir/impact-neige-lyon.json").read_text("utf-8"))
    assert recorded.pop("text") == demo["CASES"][3]["text"]
    assert recorded == json.loads(json.dumps(matrix))
    tours = next(c for c in recorded["corridors"] if c["corridor"] == "Tours>Lyon")
    assert 0.60 <= tours["p_affected"] < 0.85
    assert any(q["variable"] == "corridors[Tours>Lyon].p_affected"
               for q in recorded["questions_for_humans"])
    assert min(c["p_affected"] for c in recorded["corridors"]) < 0.05
