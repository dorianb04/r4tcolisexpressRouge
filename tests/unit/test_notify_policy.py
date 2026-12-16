import copy
import json
from datetime import UTC, datetime

import pytest

from r4t_notify import EtaChange, Party, PolicyError, load_policy, plan_eta_change
from r4t_notify.policy import POLICY_FILE, TEMPLATES_FILE, default_policy, parse_policy
from r4t_notify.templates import fold

RAW_POLICY = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
RAW_TEMPLATES = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))


def variant(policy_change=None, templates_change=None):
    policy, templates = copy.deepcopy(RAW_POLICY), copy.deepcopy(RAW_TEMPLATES)
    if policy_change:
        policy_change(policy)
    if templates_change:
        templates_change(templates)
    return parse_policy(policy, templates)


def test_default_policy_is_versioned_sourced_and_decided_by_a_rule():
    policy = default_policy()
    assert policy.policy_version == "notifications-2026-12-16.v1"
    assert policy.templates_version == policy.templates.version
    assert policy.decider == "rule" and policy.actor.startswith("service:")
    assert {"FR-009", "FR-016", "FR-027"} <= set(policy.source["requirements"])
    assert {"DEC-010", "DEC-011"} <= set(policy.source["decisions"])
    assert policy.eta_threshold_minutes == 15
    assert set(policy.relay_points) == {
        "Paris", "Lyon", "Marseille", "Tours", "Bourges", "Issy-les-Moulineaux",
    }


def test_relay_points_are_fictitious_with_fictitious_contacts_only():
    policy = default_policy()
    for points in policy.relay_points.values():
        assert len(points) >= policy.relay_points_per_offer
        for point in points:
            assert "fictif" in point.name and "fictif" in point.address
            assert point.contact_email.endswith("@example.invalid")
            assert "contact_email" not in point.public()


@pytest.mark.parametrize("warehouse, city", [
    ("Lyon", "Lyon"), ("Entrepot Lyon", "Lyon"), ("Entrepot test Marseille", "Marseille"),
    ("issy les moulineaux", "Issy-les-Moulineaux"), ("DEMO-TOURS", "Tours"),
    ("Nantes", None), (None, None), ("", None),
])
def test_warehouse_names_resolve_to_relay_point_cities(warehouse, city):
    assert default_policy().resolve_city(warehouse) == city


@pytest.mark.parametrize("domain", ["gmail.com", "example.com", "r4t.fr", "Example.Invalid"])
def test_allowlist_refuses_any_domain_that_could_reach_a_real_mailbox(domain):
    def change(policy):
        policy["allowlist"]["email_domains"].append(domain)

    with pytest.raises(PolicyError, match="allowlist"):
        variant(change)


def test_reserved_test_domain_can_be_added_as_versioned_data():
    def change(policy):
        policy["allowlist"]["email_domains"].append("demo.test")

    assert variant(change).email_domains == ("example.invalid", "demo.test")


@pytest.mark.parametrize("change, message", [
    (lambda p: p.update(extra=True), "unexpected"),
    (lambda p: p.update(policy_version="v1"), "policy_version"),
    (lambda p: p.update(decider="llm"), "decider"),
    (lambda p: p["eta_change"].update(threshold_minutes="15"), "threshold"),
    (lambda p: p["eta_change"].update(threshold_minutes=True), "threshold"),
    (lambda p: p["eta_change"].update(notify=["recipient", "sender"]), "eta_change.notify"),
    (lambda p: p["outcomes"]["absent"].update(notify=[]), "recipient, who chooses"),
    (lambda p: p["outcomes"]["refus"].update(handoff=None), "human handoff"),
    (lambda p: p["outcomes"]["livre"].update(offer=["new_date"]), "successful delivery"),
    (lambda p: p["outcomes"]["absent"].update(offer=["voucher"]), "unsupported"),
    (lambda p: p["outcomes"].pop("autre"), "outcomes"),
    (lambda p: p["outcomes"]["autre"]["structured_labels"].append("Absent"), "two outcomes"),
    (lambda p: p["relay_points"]["Lyon"][0].update(fictitious=False), "fictitious"),
    (lambda p: p["relay_points"]["Lyon"][0].update(contact_email="relais@example.com"),
     "allowlist"),
    (lambda p: p["relay_points"]["Lyon"][0].update(name="Relais Lyon"), "fictif"),
    (lambda p: p["relay_points"]["Lyon"][1].update(id="RP-LYO-01"), "duplicate"),
    (lambda p: p.update(templates_version="other"), "templates_version"),
    (lambda p: p["warehouse_aliases"].update({"DEMO-NANTES": "Nantes"}), "alias"),
    (lambda p: p["options"].update(minimum_options=9), "unreachable"),
])
def test_invalid_policy_data_fails_closed(change, message):
    with pytest.raises(PolicyError, match=message):
        variant(change)


@pytest.mark.parametrize("change", [
    lambda t: t.update(footer="Nous vous rembourserons les frais."),
    lambda t: t["next_steps"]["autre"].update(recipient="Vous serez indemnisé sous 8 jours."),
    lambda t: t["fragments"].update(no_answer_attempt="Un dédommagement vous sera proposé."),
    lambda t: t["fragments"].update(how_to_choose="Choisissez \U0001F4E6 votre option."),
    lambda t: t["messages"]["eta_change.recipient"].update(body="Bonjour \u2192 $parcel"),
    lambda t: t["messages"]["forecast_change.recipient"].update(
        body="Votre colis $parcel change. $choices"),
    lambda t: t["messages"]["eta_change.recipient"].update(body="$parcel $new_time $driver"),
    lambda t: t["messages"]["attempt_options.recipient"].update(body="Colis $parcel."),
    lambda t: t["fragments"].update(option_relay_point="Option $number : $name."),
    lambda t: t.update(language="en-US"),
    lambda t: t["outcomes"].pop("refus"),
    lambda t: t["next_steps"]["refus"].pop("sender"),
])
def test_invalid_templates_fail_closed(change):
    with pytest.raises(PolicyError, match="templates|next-step"):
        variant(templates_change=change)


def test_no_template_text_promises_a_refund_or_an_indemnity():
    templates = default_policy().templates
    texts = [templates.footer, *templates.fragments.values(), *templates.reasons.values(),
             *templates.outcomes.values()]
    texts += [t.subject + t.body for t in templates.messages.values()]
    texts += [step for steps in templates.next_steps.values() for step in steps.values()]
    for text in texts:
        folded = fold(text)
        assert not any(term in folded for term in ("rembours", "indemn", "dedommag"))


def test_thresholds_are_data_changed_without_code(tmp_path):
    raw = copy.deepcopy(RAW_POLICY)
    raw["policy_version"] = "notifications-2026-12-17.v2"
    raw["eta_change"]["threshold_minutes"] = 20
    policy_file = tmp_path / "policy-v2.json"
    policy_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    policy = load_policy(policy_file)
    assert policy.policy_version == "notifications-2026-12-17.v2"
    reference = datetime(2026, 12, 23, 13, 0, tzinfo=UTC)
    change = EtaChange("DEMO-001", "eta-1", reference.replace(minute=18), reference,
                       reference)
    recipient = Party("recipient", email="lea@example.invalid")
    assert plan_eta_change(change, recipient=recipient, now=reference).messages
    plan = plan_eta_change(change, recipient=recipient, now=reference, policy=policy)
    assert plan.messages == ()
    assert plan.records[0].threshold["eta_minutes"] == 20
    assert plan.records[0].policy_version == "notifications-2026-12-17.v2"


def test_missing_policy_file_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_policy(tmp_path / "absent.json")


def test_public_summary_has_no_contact_address():
    summary = json.dumps(default_policy().summary(), ensure_ascii=False)
    assert "@" not in summary.replace("example.invalid", "")
    assert "relais-" not in summary
