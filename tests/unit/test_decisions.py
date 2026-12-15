import copy
import io
import json
from pathlib import Path

import pytest
from requests import Response
from requests.exceptions import ConnectionError as RequestConnectionError
from requests.exceptions import HTTPError, Timeout

from r4t_ai.decisions import DecisionService, load_policy, route_confidence
from r4t_ai.settings import FOUNDRY_SCOPE, Settings


class FakeClient:
    def __init__(self, confidence=0.95, risks=None, mutate=None, error=None):
        self.confidence = confidence
        self.risks = risks or {}
        self.mutate = mutate
        self.error = error
        self.calls = []

    def request(self, method, url, *, scope, json=None, params=None):
        self.calls.append((method, url, scope, json))
        if self.error:
            raise self.error
        answers = {}
        for name, question in json["questions"].items():
            labels = list(question["criteria"])
            if labels == ["detected", "not_detected"]:
                probability = self.risks.get(name, 0.01)
                probabilities = {"detected": probability, "not_detected": 1 - probability}
                selected = max(probabilities, key=probabilities.get)
            else:
                selected = labels[0]
                probabilities = dict.fromkeys(labels, (1 - self.confidence) / (len(labels) - 1))
                probabilities[selected] = self.confidence
            answers[name] = {
                "type": "choice", "choice": selected, "confidence": 0.99999,
                "probabilities": probabilities,
            }
        response = {"model": "microsoft-decision-1.1", "answers": answers}
        if self.mutate:
            self.mutate(response)
        return response


@pytest.fixture
def settings():
    return Settings("https://example.services.ai.azure.com/", "", "")


@pytest.mark.parametrize(("confidence", "route"), [
    (0.599999, "human_decides"), (0.60, "human_validates"),
    (0.849999, "human_validates"), (0.85, "automatic"), (1.0, "automatic"),
])
def test_inclusive_routing_boundaries(confidence, route):
    assert route_confidence(confidence) == route


@pytest.mark.parametrize(("confidence", "route"), [
    (0.599999, "human_decides"), (0.60, "human_validates"), (0.85, "automatic"),
])
def test_incident_uses_distribution_not_uncalibrated_confidence(settings, confidence, route):
    client = FakeClient(confidence)
    result = DecisionService(client, settings).qualify_incident(
        "Route fermée à Lyon", {"LYO": "Lyon", "PAR": "Paris"}
    )
    assert result["route"] == route
    assert result["confidence"] == confidence
    assert result["requires_human"] is (route != "automatic")
    assert result["zone"] == "LYO"
    method, url, scope, request = client.calls[0]
    assert (method, scope) == ("POST", FOUNDRY_SCOPE)
    assert url.endswith("/providers/microsoft/v1/systemone")
    assert request["model"] == "decision"
    assert set(request["questions"]["zone"]["criteria"]) == {"LYO", "PAR", "unknown"}
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("probability", [float("nan"), float("inf"), -0.01, 1.01, True, "0.9"])
def test_invalid_probability_fails_closed(settings, probability):
    def mutate(response):
        response["answers"]["type"]["probabilities"]["road"] = probability

    result = DecisionService(FakeClient(mutate=mutate), settings).qualify_incident(
        "Road closed", {"LYO": "Lyon"}
    )
    assert result["route"] == "human_decides"
    assert result["confidence"] is None
    assert result["reasons"] == ["decision_response_invalid"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("case", [
    "sum", "missing_label", "extra_label", "unknown_choice", "inconsistent_choice",
    "missing_answer", "extra_answer", "missing_model", "wrong_type", "not_mapping",
])
def test_malformed_choice_distribution_has_no_silent_fallback(settings, case):
    def mutate(response):
        answer = response["answers"]["type"]
        if case == "sum":
            answer["probabilities"]["road"] = 0.5
        elif case == "missing_label":
            del answer["probabilities"]["other"]
        elif case == "extra_label":
            answer["probabilities"]["invented"] = 0
        elif case == "unknown_choice":
            answer["choice"] = "invented"
        elif case == "inconsistent_choice":
            answer["choice"] = "other"
        elif case == "missing_answer":
            del response["answers"]["zone"]
        elif case == "extra_answer":
            response["answers"]["invented"] = {}
        elif case == "missing_model":
            del response["model"]
        elif case == "wrong_type":
            answer["type"] = "score"
        else:
            response["answers"]["type"] = None

    result = DecisionService(FakeClient(mutate=mutate), settings).qualify_incident(
        "Road closed", {"LYO": "Lyon"}
    )
    assert result["reasons"] == ["decision_response_invalid"]
    assert result["requires_human"]
    assert "type" not in result


@pytest.mark.parametrize("risk", [
    "refund_promise", "unsupported_claim", "contradiction", "fraud_accusation",
])
@pytest.mark.parametrize(("probability", "blocked"), [
    (0.299999, False), (0.30, True), (0.300001, True),
])
def test_guard_blocks_any_risk_at_inclusive_boundary(settings, risk, probability, blocked):
    result = DecisionService(FakeClient(risks={risk: probability}), settings).guard_reply(
        "Votre dossier est en cours de revue.", {"status": "in_review"}
    )
    assert result["blocked"] is blocked
    assert result["allowed"] is not blocked
    assert result["requires_human"] is blocked
    assert (risk in result["reasons"]) is blocked


def test_model_errors_are_explicit_and_never_leak_email_or_enable_send(settings, caplog):
    service = DecisionService(
        FakeClient(error=RuntimeError("private.person@real.example in transport")), settings
    )
    result = service.guard_reply("Contact private.person@real.example", {"status": "pending"})
    assert result["reasons"] == ["decision_service_error"]
    assert result["blocked"] and result["requires_human"] and not result["allowed"]
    assert result["error"]["code"] == "decision_service_error"
    assert result["decision_id"] in caplog.text
    assert "private.person" not in json.dumps(result) + caplog.text
    assert not hasattr(service, "send")
    assert not hasattr(service, "send_notification")


def http_error(status, provider_code, headers=None):
    response = Response()
    response.status_code = status
    response._content = json.dumps({
        "error": {"code": provider_code, "message": "private.person@real.example Bearer secret"}
    }).encode()
    response.headers.update(headers or {})
    return HTTPError("private.person@real.example Bearer secret", response=response)


@pytest.mark.parametrize(("status", "provider", "code", "retryable"), [
    (400, "BadRequest", "decision_request_rejected", False),
    (401, "PermissionDenied", "decision_access_denied", False),
    (403, "PermissionDenied", "decision_access_denied", False),
    (404, "DeploymentNotFound", "decision_deployment_not_found", False),
    (429, "RateLimitReached", "decision_rate_limited", True),
    (503, "ServiceUnavailable", "decision_service_unavailable", True),
    (504, "ServiceUnavailable", "decision_timeout", True),
])
def test_http_failures_keep_safe_diagnostics_for_replay(
    settings, caplog, status, provider, code, retryable
):
    request_id = "00000000-0000-4000-8000-000000000001"
    result = DecisionService(
        FakeClient(error=http_error(status, provider, {
            "Retry-After": "30", "apim-request-id": request_id,
        })),
        settings,
    ).classify_claim(
        "Scenario fictif : le colis de demonstration est arrive casse, son contenu est endommage."
    )
    assert result["reasons"] == ["decision_service_error", code]
    assert result["route"] == "human_decides" and result["confidence"] is None
    assert result["package_reference"] is None
    assert result["error"] == {
        "code": code,
        "message": result["error"]["message"],
        "http_status": status,
        "provider_code": provider,
        "retryable": retryable,
        "retry_after_seconds": 30,
        "request_id": request_id,
    }
    assert result["error"]["message"]
    serialized = json.dumps(result, allow_nan=False)
    assert "private.person" not in serialized + caplog.text
    assert "Bearer" not in serialized + caplog.text
    assert code in caplog.text and request_id in caplog.text


@pytest.mark.parametrize(("error", "code"), [
    (Timeout("private.person@real.example"), "decision_timeout"),
    (RequestConnectionError("private.person@real.example"), "decision_connection_error"),
])
def test_network_errors_are_actionable_and_fail_closed(settings, error, code):
    result = DecisionService(FakeClient(error=error), settings).guard_reply(
        "Dossier reçu", {"status": "received"}
    )
    assert result["blocked"] and result["requires_human"]
    assert result["error"]["code"] == code and result["error"]["retryable"]
    assert result["error"]["http_status"] is None


def test_untrusted_http_diagnostics_are_not_echoed(settings, caplog):
    result = DecisionService(FakeClient(error=http_error(
        401, "private.person@real.example", {
            "apim-request-id": "Bearer secret", "Retry-After": "private.person@real.example"
        }
    )), settings).classify_claim("Colis N° 123 endommagé")
    assert result["error"]["provider_code"] is None
    assert result["error"]["request_id"] is None
    assert result["error"]["retry_after_seconds"] is None
    assert "private.person" not in json.dumps(result) + caplog.text
    assert "Bearer" not in json.dumps(result) + caplog.text


def test_exact_live_synthetic_claim_supports_six_motifs_and_missing_reference(settings):
    class ClaimClient(FakeClient):
        def request(self, *args, **kwargs):
            response = super().request(*args, **kwargs)
            answer = response["answers"]["motif"]
            answer["probabilities"]["delay"], answer["probabilities"]["damage"] = (
                answer["probabilities"]["damage"], answer["probabilities"]["delay"]
            )
            answer["choice"] = "damage"
            return response

    client = ClaimClient()
    service = DecisionService(client, settings)
    result = service.classify_claim(
        "Scenario fictif : le colis de demonstration est arrive casse, son contenu est endommage."
    )
    assert result["motif"] == "damage"
    assert result["confidence"] == 0.95
    assert result["route"] == "human_review"
    assert result["reasons"] == ["package_reference_missing"]
    assert result["package_reference"] is None and "error" not in result
    assert service.policy["model_version"] == result["model"]
    assert len(client.calls[0][3]["questions"]["motif"]["criteria"]) == 6


def test_guard_malformed_response_is_blocked(settings):
    result = DecisionService(
        FakeClient(mutate=lambda response: response.update(answers={})), settings
    ).guard_reply("Dossier reçu", {"status": "received"})
    assert not result["allowed"]
    assert result["reasons"] == ["decision_response_invalid"]


@pytest.mark.parametrize(("text", "reference", "reason"), [
    ("Colis N° 12345 en retard", "12345", None),
    ("Parcel ID CX-12345 is delayed", "CX-12345", None),
    ("Livraison attendue demain 16/12/2026, facture 1234", None, "package_reference_missing"),
    ("Colis numéro endommagé", None, "package_reference_missing"),
    ("Colis N° 123 et colis N° 456", None, "package_reference_ambiguous"),
])
def test_only_explicit_package_references_are_used(settings, text, reference, reason):
    result = DecisionService(FakeClient(), settings).classify_claim(text)
    assert result["package_reference"] == reference
    if reason:
        assert reason in result["reasons"]
        assert result["requires_human"]
    else:
        assert result["route"] == "automatic"
    request = result["answers"]
    assert "package_reference" not in request


def test_explicit_escalation_is_always_human(settings):
    result = DecisionService(
        FakeClient(risks={"escalation": 0.99}), settings
    ).classify_claim("Colis N° 12345 : je contacte mon avocat.")
    assert result["route"] == "human_decides"


@pytest.mark.parametrize("evidence", ["", "  ", {}, {"dossier": {}}, {"dossier": "  "}])
def test_empty_dossier_is_not_safe(settings, evidence):
    result = DecisionService(FakeClient(), settings).guard_reply("Dossier reçu", evidence)
    assert result["blocked"] and "evidence_missing" in result["reasons"]


def test_configured_thresholds_apply_without_changing_code(settings, monkeypatch):
    policy = load_policy()
    policy["policy_version"] = "test.v2"
    policy["thresholds"] = {"automatic": 0.95, "human_validates": 0.7, "guard_block": 0.2}
    monkeypatch.setattr(Path, "open", lambda *args, **kwargs: io.StringIO(json.dumps(policy)))
    loaded = load_policy("external-policy.json")
    assert route_confidence(0.85, loaded) == "human_validates"
    result = DecisionService(FakeClient(risks={"refund_promise": 0.2}), settings, loaded).guard_reply(
        "Dossier reçu", {"status": "received"}
    )
    assert result["blocked"] and result["policy_version"] == "test.v2"


@pytest.mark.parametrize("change", [
    {"policy_version": ""}, {"question_version": None}, {"thresholds": {}},
    {"thresholds": {"automatic": 0.5, "human_validates": 0.6, "guard_block": 0.3}},
    {"thresholds": {"automatic": 0.85, "human_validates": 0.6, "guard_block": float("nan")}},
])
def test_invalid_policy_is_rejected(settings, change):
    policy = copy.deepcopy(load_policy())
    policy.update(change)
    with pytest.raises((TypeError, ValueError)):
        DecisionService(FakeClient(), settings, policy)
