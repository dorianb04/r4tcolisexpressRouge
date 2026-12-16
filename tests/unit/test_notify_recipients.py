import pytest

from r4t_notify import default_policy
from r4t_notify.recipients import (
    EMAIL_CHANNEL,
    SMS_CHANNEL,
    Party,
    PhoneRules,
    check_email,
    check_phone,
    choose_channel,
    mask_email,
    mask_identifier,
    mask_phone,
)

POLICY = default_policy()
DOMAINS = POLICY.email_domains


def test_allowlist_is_deny_by_default_and_contains_only_the_fictitious_domain():
    assert DOMAINS == ("example.invalid",)


@pytest.mark.parametrize("address", [
    "jeanne@example.invalid",
    "Jeanne.Martin+colis@EXAMPLE.INVALID",
    "l@Example.Invalid",
])
def test_fictitious_domain_is_usable_whatever_the_case(address):
    check = check_email(address, DOMAINS)
    assert check.allowed and check.reason == "allowlisted"
    assert check.value == address


@pytest.mark.parametrize("address", [
    "jeanne@sub.example.invalid",
    "jeanne@example.invalid.example.com",
    "jeanne@example.com",
    "jeanne@example.invalid.test",
    "jeanne@invalid",
    "jeanne@xn--exmple-cua.invalid",
])
def test_other_domains_and_subdomains_are_blocked(address):
    check = check_email(address, DOMAINS)
    assert not check.allowed
    assert check.reason in {"domain_not_allowlisted", "malformed"}
    assert check.value is None


@pytest.mark.parametrize("address", [
    "jeanne@example.invalid.",
    "jeanne.example.invalid",
    "jeanne@@example.invalid",
    "jeanne@example.invalid@example.com",
    " jeanne@example.invalid",
    "jeanne@example.invalid ",
    "jeanne@example.invalid\n",
    "jeanne@ex\u0430mple.invalid",
    "jeanne@example.invalid\u200b",
    "jeanne\uff20example.invalid",
    "\uff4aeanne@example.invalid",
    '"jeanne"@example.invalid',
    "@example.invalid",
    "jeanne@",
    "jeanne@.example.invalid",
    "jeanne@-example.invalid",
    "jeanne@[127.0.0.1]",
    "j..eanne@example.invalid",
    ".jeanne@example.invalid",
    "a" * 65 + "@example.invalid",
])
def test_malformed_or_disguised_addresses_are_blocked_without_normalisation(address):
    check = check_email(address, DOMAINS)
    assert (check.allowed, check.reason, check.masked) == (False, "malformed", "***")


@pytest.mark.parametrize("value", [None, ""])
def test_missing_address_is_not_a_block(value):
    check = check_email(value, DOMAINS)
    assert (check.allowed, check.reason) == (False, "missing")


@pytest.mark.parametrize("address, masked", [
    ("jeanne@example.invalid", "j***@example.invalid"),
    ("Jeanne@EXAMPLE.INVALID", "J***@example.invalid"),
    ("+lea@example.invalid", "****@example.invalid"),
    ("someone.real@example.com", "s***@example.com"),
    ("not an address", "***"),
    (" jeanne@example.invalid", "***"),
])
def test_masking_keeps_only_the_first_character_and_the_domain(address, masked):
    assert mask_email(address) == masked
    assert check_email(address, DOMAINS).masked in {masked, ""}


def test_masked_value_never_contains_the_local_part():
    assert "eanne" not in mask_email("jeanne.martin@example.invalid")
    assert mask_identifier("demo-tour") == "demo-tour"
    assert mask_identifier("chef.depot@example.invalid") == "c***@example.invalid"


@pytest.mark.parametrize("phone, normalised", [
    ("+33000000001", "+33000000001"),
    ("+33 0 00 00 00 01", "+33000000001"),
    ("0000000001", "+33000000001"),
    ("01 99 00 12 34", "+33199001234"),
    ("0033 1 99 00 12 34", "+33199001234"),
    ("05.36.49.00.00", "+33536490000"),
])
def test_fictitious_phone_ranges_are_usable(phone, normalised):
    check = check_phone(phone, POLICY.phone)
    assert check.allowed and check.value == normalised


@pytest.mark.parametrize("phone, reason", [
    ("06 12 34 56 78", "number_not_fictitious"),
    ("+33612345678", "number_not_fictitious"),
    ("+33199011234", "number_not_fictitious"),
    ("+3361234567", "malformed"),
    ("+44 20 7946 0000", "malformed"),
    ("06-12-34-56-7X", "malformed"),
    ("\uff10\uff16\uff11\uff12\uff13\uff14\uff15\uff16\uff17\uff18", "malformed"),
    (None, "missing"),
])
def test_real_looking_or_malformed_phones_are_blocked(phone, reason):
    check = check_phone(phone, POLICY.phone)
    assert not check.allowed and check.reason == reason


def test_phone_masking_and_disabled_sms():
    assert mask_phone("06 12 34 56 78", POLICY.phone) == "+33*******78"
    assert mask_phone("abc", POLICY.phone) == "***"
    disabled = PhoneRules(False, "+33", 9, ("0",))
    assert check_phone("+33000000001", disabled).reason == "sms_disabled"


def test_channel_is_simulated_email_first_then_simulated_sms_only_for_fictitious_numbers():
    both = Party("recipient", email="lea@example.invalid", phone="+33000000001")
    choice = choose_channel(both, POLICY)
    assert (choice.channel, choice.masked, choice.blocked) == (
        EMAIL_CHANNEL, "l***@example.invalid", ()
    )
    fallback = choose_channel(
        Party("recipient", email="lea@example.com", phone="+33000000001"), POLICY
    )
    assert fallback.channel == SMS_CHANNEL and fallback.masked == "+33*******01"
    assert [c.reason for c in fallback.blocked] == ["domain_not_allowlisted"]
    nothing = choose_channel(
        Party("recipient", email="lea@example.com", phone="06 12 34 56 78"), POLICY
    )
    assert nothing.channel is None and nothing.address is None
    assert [c.reason for c in nothing.blocked] == [
        "domain_not_allowlisted", "number_not_fictitious",
    ]
    absent = choose_channel(Party("recipient"), POLICY)
    assert absent.channel is None and absent.blocked == ()


def test_contact_points_never_appear_in_repr():
    party = Party("sender", email="jeanne@example.invalid", phone="+33000000001")
    choice = choose_channel(party, POLICY)
    text = repr(party) + repr(choice) + repr(choice.checks)
    assert "jeanne" not in text and "000000001" not in text
    with pytest.raises(ValueError):
        Party("driver", email="x@example.invalid")
    with pytest.raises(TypeError):
        Party("recipient", email=42)
