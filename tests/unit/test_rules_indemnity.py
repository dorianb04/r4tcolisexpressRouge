import json
from datetime import date

import pytest

from r4t_rules import (
    IndemnityRequest,
    default_policy,
    evaluate_indemnity,
    high_volume_window,
    parse_policy,
    resolve_profile,
)

LATE = dict(
    parcel_id="COLIS-1", deadline=date(2026, 12, 16), service_code="small_national_ge_200km",
    first_presented_at=date(2026, 12, 17), first_attempt_result="delivered",
    claim_received_at=date(2026, 12, 20), sender_kind="individual", recipient_kind="individual",
    client_parcels_last_12_months=3, payer="sender",
)


def evaluate(policy=None, **facts):
    return evaluate_indemnity(IndemnityRequest(**{**LATE, **facts}), policy)


def policy_with(**indemnity):
    document = default_policy().document()
    document["indemnity"].update(indemnity)
    return parse_policy(document)


@pytest.mark.parametrize("sender, recipient, flow, profile, rate, amount", [
    ("individual", "individual", "C2C", "individual", 25, 300),
    ("business", "business", "B2B", "business", 50, 600),
    ("business", "individual", "B2C", "business", 50, 600),
])
def test_flows_map_to_the_bareme_rates(sender, recipient, flow, profile, rate, amount):
    result = evaluate(sender_kind=sender, recipient_kind=recipient)
    assert (result.flow, result.profile, result.rate_percent) == (flow, profile, rate)
    assert (result.status, result.amount_cents) == ("due", amount)
    assert ("HYP-003" in result.hypotheses) is (flow == "B2C")


def test_individual_to_business_and_missing_profile_facts_go_to_a_human():
    c2b = evaluate(sender_kind="individual", recipient_kind="business")
    assert (c2b.status, c2b.rate_percent, c2b.amount_cents) == ("to_review", None, None)
    assert "flow_not_covered" in c2b.reasons and "HYP-R05" in c2b.hypotheses
    unknown = evaluate(client_parcels_last_12_months=None, sender_kind=None)
    assert unknown.status == "to_review"
    assert set(unknown.missing) >= {"sender_kind", "client_parcels_last_12_months"}


@pytest.mark.parametrize("key_account, parcels, profile, rate", [
    (False, 1000, "business", 50),
    (True, 1000, "key_account", 75),
    (False, 1001, "high_volume", 100),
    (True, 10_001, "high_volume", 100),
])
def test_highest_applicable_rate_wins_without_cumulation(key_account, parcels, profile, rate):
    resolution = resolve_profile(
        "business", "business", key_account=key_account, client_parcels_last_12_months=parcels,
    )
    assert (resolution.profile, resolution.rate_percent) == (profile, rate)


@pytest.mark.parametrize("pickup, start", [
    (date(2026, 12, 14), date(2025, 12, 14)),
    (date(2028, 2, 29), date(2027, 2, 28)),
])
def test_high_volume_is_counted_over_the_12_months_before_pickup(pickup, start):
    assert high_volume_window(pickup) == (start, pickup)


@pytest.mark.parametrize("facts, amount, status", [
    (dict(transport_price_cents=4000, sender_kind="business", recipient_kind="business"),
     2000, "due"),
    (dict(transport_price_cents=4002, sender_kind="business", recipient_kind="business"),
     2001, "to_validate"),
    (dict(service_code="big_international"), 1000, "due"),
    (dict(service_code="big_international", client_parcels_last_12_months=1200),
     4000, "to_validate"),
])
def test_human_validation_strictly_above_20_euros(facts, amount, status):
    result = evaluate(**facts)
    assert (result.amount_cents, result.status) == (amount, status)
    assert result.requires_human is (status == "to_validate")


@pytest.mark.parametrize("price, amount, rounded", [
    (2, 1, True), (333, 83, True), (400, 100, False),
])
def test_amounts_are_integer_cents_rounded_half_up(price, amount, rounded):
    result = evaluate(transport_price_cents=price)
    assert result.amount_cents == amount
    assert ("HYP-R07" in result.hypotheses) is rounded


def test_indemnity_never_exceeds_the_cap():
    result = evaluate(
        policy_with(cap_percent_of_price=60), transport_price_cents=1001,
        sender_kind="business", recipient_kind="business", client_parcels_last_12_months=2000,
    )
    assert (result.rate_percent, result.cap_cents, result.amount_cents) == (100, 600, 600)
    assert result.capped and "plafond" in result.explanation


@pytest.mark.parametrize("claim, days, status", [
    (date(2027, 1, 16), 30, "due"),
    (date(2027, 1, 17), 31, "out_of_window"),
])
def test_claim_window_includes_day_30_and_excludes_day_31(claim, days, status):
    result = evaluate(claim_received_at=claim)
    assert (result.claim_days_after_delivery, result.status) == (days, status)


def test_payment_is_due_60_days_after_the_claim():
    assert evaluate().payment_due_by == date(2027, 2, 18)


@pytest.mark.parametrize("facts, reason", [
    (dict(first_attempt_result="absent"), "exclusion_at_first_presentation"),
    (dict(first_attempt_result="Refus"), "exclusion_at_first_presentation"),
    (dict(first_attempt_result="access_impossible"), "exclusion_at_first_presentation"),
    (dict(first_attempt_result="Adresse incorrecte"), "exclusion_at_first_presentation"),
    (dict(first_attempt_result="other"), "unstructured_attempt_result"),
    (dict(exclusions=("customs_hold",)), "exclusion_recorded"),
    (dict(free_text_comment="Voisin absent, portail fermé"), "free_text_comment"),
])
def test_exclusions_with_a_late_presentation_never_refuse_alone(facts, reason):
    result = evaluate(delivered_at=date(2026, 12, 18), **facts)
    assert result.status == "to_review" and result.requires_human
    assert reason in result.reasons and "HYP-R03" in result.hypotheses
    assert result.amount_cents == 300
    assert result.to_record()["related_decisions"] == ["DEC-008"]


def test_damage_is_not_an_exclusion():
    result = evaluate(first_attempt_result="damaged", delivered_at=date(2026, 12, 18))
    assert result.status == "due" and "FR-021" in result.explanation


@pytest.mark.parametrize("attempt, status", [
    ("absent", "not_due"), ("refused", "not_due"), ("damaged", "not_due"),
    ("access_impossible", "to_review"), ("wrong_address", "to_review"), ("other", "to_review"),
])
def test_on_time_attempt_counts_only_if_it_proves_a_presentation(attempt, status):
    result = evaluate(first_presented_at=date(2026, 12, 16), first_attempt_result=attempt)
    assert result.status == status
    assert ("presentation_not_proven" in result.reasons) is (status == "to_review")


def test_free_text_is_fingerprinted_not_copied_into_the_record():
    record = evaluate(free_text_comment="Mme Martin absente").to_record()
    assert "Martin" not in json.dumps(record, ensure_ascii=False)
    assert record["inputs"]["free_text_comment"]["characters"] == 18


def test_presentation_inside_a_suspension_extension_needs_a_human():
    extended = dict(deadline=date(2026, 12, 18), base_deadline=date(2026, 12, 16))
    within = evaluate(**extended)
    assert within.status == "to_review" and "met_only_through_suspension" in within.reasons
    on_time = evaluate(**extended, first_presented_at=date(2026, 12, 16))
    assert (on_time.status, on_time.amount_cents) == ("not_due", 0)


def test_c2c_indemnity_goes_to_whoever_paid_the_transport():
    assert evaluate(payer="recipient").beneficiary == "recipient"
    unknown = evaluate(payer=None)
    assert unknown.status == "to_review" and "payer" in unknown.missing
    b2b = evaluate(sender_kind="business", recipient_kind="business", payer=None)
    assert (b2b.status, b2b.beneficiary) == ("due", "client")


def test_price_is_explicit_or_from_the_grid_never_substituted():
    assert evaluate(transport_price_cents=1000).amount_cents == 250
    assert "transport_price" in evaluate(service_code=None).missing
    document = default_policy().document()
    document["tariff_grid"] = {"status": "unconfigured", "currency": "EUR", "entries": []}
    unconfigured = parse_policy(document)
    refused = evaluate(unconfigured)
    assert refused.status == "to_review" and "tariff_grid_unconfigured" in refused.reasons
    assert evaluate(unconfigured, transport_price_cents=1200).status == "due"


@pytest.mark.parametrize("facts, reason_or_missing", [
    (dict(deadline=None), "deadline"),
    (dict(first_presented_at=None, first_attempt_result=None), "no_presentation_recorded"),
    (dict(claim_received_at=None), "claim_received_at"),
    (dict(first_attempt_result=None), "first_attempt_result"),
    (dict(first_attempt_result="damaged"), "not_delivered_yet"),
])
def test_undetermined_facts_go_to_a_human(facts, reason_or_missing):
    result = evaluate(**facts)
    assert result.status == "to_review"
    assert reason_or_missing in result.reasons + result.missing


@pytest.mark.parametrize("facts", [
    dict(base_deadline=date(2026, 12, 17)),
    dict(deadline=None, base_deadline=date(2026, 12, 16)),
    dict(service_code="express"),
    dict(transport_price_cents=12.5),
    dict(first_attempt_result="Perdu"),
    dict(exclusions=("strike",)),
    dict(exclusions=("customs_hold", "customs_hold")),
    dict(payer="client"),
    dict(key_account="yes"),
    dict(deadline="2026-12-16"),
])
def test_malformed_requests_are_rejected(facts):
    with pytest.raises((TypeError, ValueError)):
        IndemnityRequest(**{**LATE, **facts})
