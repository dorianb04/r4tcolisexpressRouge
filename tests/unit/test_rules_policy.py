import copy
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from r4t_rules import (
    DeadlineRequest,
    Dimensions,
    PolicyError,
    RegistryUnconfigured,
    apply_registry,
    compute_deadline,
    default_policy,
    load_policy,
    parse_policy,
    verify_sources,
)
from r4t_rules.calendar import french_public_holidays
from r4t_rules.policy import DEFAULT_POLICY_PATH

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PROPOSAL = ROOT / "apps" / "parameter-registry" / "src" / "initial-policy.json"


def document():
    return json.loads(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))


def registry_document(**blocks):
    payload = json.loads(REGISTRY_PROPOSAL.read_text(encoding="utf-8"))
    payload.update(blocks)
    return payload


def test_bundled_policy_carries_the_versioned_parameters_of_15_december():
    policy = default_policy()
    assert policy.policy_version == "contract-rules-2026-12-15.v1"
    assert (policy.small_parcel_max_cm, policy.long_distance_min_km) == (100, 200)
    assert policy.pickup_cutoff.isoformat() == "17:00:00"
    assert dict(policy.deadline_working_days) == {
        "small_national_lt_200km": 2, "small_national_ge_200km": 3,
        "small_international": 12, "big_national": 15, "big_international": 15,
    }
    assert dict(policy.tariff_cents) == {
        "small_national_lt_200km": 800, "small_national_ge_200km": 1200,
        "small_international": 2400, "big_national": 2000, "big_international": 4000,
    }
    assert dict(policy.rates_percent) == {
        "individual": 25, "business": 50, "key_account": 75, "high_volume": 100,
    }
    assert (policy.claim_window_days, policy.payment_delay_days) == (30, 60)
    assert (policy.human_validation_above_cents, policy.unpicked_after_hours) == (2000, 24)
    assert policy.compliance_target_percent == 95
    assert policy.calendar.timezone_name == "Europe/Paris"
    assert policy.calendar.working_weekdays == frozenset({1, 2, 3, 4, 5})


def test_explicit_holidays_equal_the_easter_based_french_calendar():
    calendar = default_policy().calendar
    assert calendar.covered_years == {2026, 2027, 2028}
    expected = {day for year in (2026, 2027, 2028) for day in french_public_holidays(year)}
    assert calendar.holidays == expected


def test_dated_client_copies_match_the_policy_hashes(tmp_path):
    policy = default_policy()
    assert [check.id for check in verify_sources(policy, ROOT)] == ["SLA", "BAREME"]
    assert all(check.ok for check in verify_sources(policy, ROOT))
    for source in policy.sources:
        copy_path = tmp_path.joinpath(*source.path.split("/"))
        copy_path.parent.mkdir(parents=True, exist_ok=True)
        copy_path.write_bytes(ROOT.joinpath(*source.path.split("/")).read_bytes() + b"\n")
    assert not any(check.ok for check in verify_sources(policy, tmp_path))


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.update(extra=1), "inconnues"),
    (lambda d: d["sla"].pop("compliance_target_percent"), "manquantes"),
    (lambda d: d["tariff_grid"]["entries"][0].update(price_eur=8.001), "au centime"),
    (lambda d: d["tariff_grid"]["entries"].append(d["tariff_grid"]["entries"][0]), "dupliqué"),
    (lambda d: d["tariff_grid"].update(entries=[]), "incohérent"),
    (lambda d: d["tariff_grid"].update(currency="USD"), "EUR"),
    (lambda d: d["calendar"].update(status="unconfigured"), "incohérent"),
    (lambda d: d["calendar"].update(timezone="Europe/Atlantis"), "fuseau"),
    (lambda d: d["calendar"]["holidays"].append("2026-02-30"), "date civile invalide"),
    (lambda d: d["calendar"].update(working_weekdays=[1, 1]), "jours ISO"),
    (lambda d: d["indemnity"].update(claim_window_days=True), "entier"),
    (lambda d: d["indemnity"]["rates_percent"].update(business=120), "entier"),
    (lambda d: d["indemnity"]["flow_profiles"].update(C2B="key_account"), "profil"),
    (lambda d: d["sla"].update(pickup_cutoff_local_time="17h00"), "HH:MM:SS"),
    (lambda d: d["source"]["documents"][0].update(path="../secret.md"), "docs/client"),
])
def test_invalid_policy_is_refused(mutate, message):
    candidate = document()
    mutate(candidate)
    with pytest.raises(PolicyError, match=message):
        parse_policy(candidate)


@pytest.mark.parametrize("text, message", [
    ('{"policy_version": "a", "policy_version": "b"}', "dupliquée"),
    ('{"price": NaN}', "non fini"),
])
def test_ambiguous_json_is_refused_on_load(tmp_path, text, message):
    path = tmp_path / "policy.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PolicyError, match=message):
        load_policy(path)


@pytest.mark.parametrize("components", [
    ("tariff_grid", "calendar"), ("tariff_grid",), ("calendar",),
])
def test_registry_overlay_refuses_unconfigured_components(components):
    with pytest.raises(RegistryUnconfigured, match="aucune valeur n'est substituée"):
        apply_registry(default_policy(), registry_document(), components=components)


def test_registry_overlay_replaces_tariff_and_calendar_and_keeps_provenance():
    base = default_policy()
    tariff = copy.deepcopy(base.document()["tariff_grid"])
    tariff["entries"][1]["price_eur"] = 13.5
    calendar = copy.deepcopy(base.document()["calendar"])
    calendar["holidays"] = [day for day in calendar["holidays"] if day.startswith("2026")]
    overlaid = apply_registry(
        base, registry_document(tariff_grid=tariff, calendar=calendar),
        provenance={"provider": "fabric-apps-rayfin", "revision": 3, "sha256": "ab" * 32},
    )
    assert overlaid.price_cents("small_national_ge_200km") == 1350
    assert base.price_cents("small_national_ge_200km") == 1200
    assert overlaid.calendar.covered_years == {2026}
    assert overlaid.registry == {
        "policy_version": "2026-12-15.v1", "components": ["tariff_grid", "calendar"],
        "provider": "fabric-apps-rayfin", "revision": 3, "sha256": "ab" * 32,
    }
    result = compute_deadline(DeadlineRequest(
        pickup_at=datetime(2026, 12, 14, 10, tzinfo=ZoneInfo("Europe/Paris")),
        measured=Dimensions(50, 40, 30), pickup_country="FR", delivery_country="FR",
    ), overlaid)
    assert result.status == "not_computable" and "calendar_not_covered" in result.reasons
    assert result.to_record()["registry"]["revision"] == 3


def test_registry_overlay_validates_the_registry_schema():
    tariff = {"status": "configured", "currency": "EUR", "entries": [{"code": "x", "price": 1}]}
    with pytest.raises(PolicyError, match="INVALID_REGISTRY"):
        apply_registry(default_policy(), registry_document(tariff_grid=tariff), components=(
            "tariff_grid",
        ))
    with pytest.raises(PolicyError, match="provenance"):
        apply_registry(
            default_policy(), registry_document(calendar=default_policy().document()["calendar"]),
            components=("calendar",), provenance={"Bad Key": 1},
        )


def test_unconfigured_bundled_grid_is_never_substituted():
    candidate = document()
    candidate["tariff_grid"] = {"status": "unconfigured", "currency": "EUR", "entries": []}
    policy = parse_policy(candidate)
    with pytest.raises(PolicyError, match="non configurée"):
        policy.price_cents("big_national")
    assert policy.calendar.is_working_day(date(2026, 12, 14))
