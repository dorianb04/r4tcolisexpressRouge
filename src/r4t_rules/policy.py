"""Versioned contract-rules policy (NFR-009): parameters are data, never code."""

import functools
import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import codes
from .calendar import WorkingCalendar

DEFAULT_POLICY_PATH = Path(__file__).with_name("policy-v1.json")
REGISTRY_COMPONENTS = ("tariff_grid", "calendar")
_TOP_KEYS = ("policy_version", "source", "sla", "indemnity", "alerts", "tariff_grid", "calendar")
_SOURCE_NAMES = {"SLA": "SLA", "BAREME": "barème"}
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TIME = re.compile(r"[0-9]{2}:[0-9]{2}:[0-9]{2}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_CLIENT_COPY = re.compile(r"docs/client/[A-Za-z0-9][A-Za-z0-9._-]*\.md")
_PROVENANCE_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")


class PolicyError(ValueError):
    """Invalid or unusable contract-rules policy; the message is user-facing (French)."""


class RegistryUnconfigured(PolicyError):
    """A registry component is 'unconfigured': it is refused, never replaced by other values."""


class _Invalid(Exception):
    pass


def _fail(where: str, message: str):
    raise _Invalid(f"{where} : {message}")


def _object(value, keys: Iterable[str], where: str) -> Mapping:
    keys = tuple(keys)
    if not isinstance(value, Mapping):
        _fail(where, "objet JSON attendu")
    missing = [key for key in keys if key not in value]
    unknown = sorted(str(key) for key in value if key not in keys)
    if missing or unknown:
        _fail(where, f"propriétés manquantes {missing} ou inconnues {unknown}")
    return value


def _text(value, where: str, maximum: int) -> str:
    if (
        not isinstance(value, str) or not value or value != value.strip()
        or len(value) > maximum or any(ord(character) < 32 for character in value)
    ):
        _fail(where, f"texte non vide d'au plus {maximum} caractères attendu")
    return value


def _integer(value, where: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        _fail(where, f"entier attendu entre {minimum} et {maximum}")
    return value


def _iso_date(value, where: str) -> date:
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        _fail(where, "date AAAA-MM-JJ attendue")
    try:
        return date.fromisoformat(value)
    except ValueError:
        _fail(where, f"date civile invalide : {value}")


def _price_cents(value, where: str) -> int:
    if (
        isinstance(value, bool) or not isinstance(value, int | float)
        or not math.isfinite(value) or not 0 <= value <= 1_000_000
    ):
        _fail(where, "montant en euros fini, entre 0 et 1 000 000, attendu")
    try:
        cents = Decimal(str(value)) * 100
    except InvalidOperation:
        _fail(where, "montant invalide")
    if cents != cents.to_integral_value():
        _fail(where, "montant au centime près attendu")
    return int(cents)


def _tariff_grid(value, where: str = "tariff_grid") -> tuple[str, dict[str, int]]:
    """Exactly the registry schema: {status, currency: EUR, entries: [{code, price_eur}]}."""
    grid = _object(value, ("status", "currency", "entries"), where)
    status = grid["status"]
    if status not in ("configured", "unconfigured"):
        _fail(f"{where}.status", "« configured » ou « unconfigured » attendu")
    if grid["currency"] != "EUR":
        _fail(f"{where}.currency", "devise EUR attendue")
    entries = grid["entries"]
    if not isinstance(entries, list) or len(entries) > 40:
        _fail(f"{where}.entries", "liste d'au plus 40 tarifs attendue")
    prices: dict[str, int] = {}
    for index, item in enumerate(entries):
        entry = _object(item, ("code", "price_eur"), f"{where}.entries[{index}]")
        code = _text(entry["code"], f"{where}.entries[{index}].code", 64)
        if code in prices:
            _fail(f"{where}.entries[{index}].code", f"tarif {code} dupliqué")
        prices[code] = _price_cents(entry["price_eur"], f"{where}.entries[{index}].price_eur")
    if (status == "configured") != bool(prices):
        _fail(where, "état de la grille incohérent avec son contenu")
    return status, prices


def _calendar(value, where: str = "calendar") -> WorkingCalendar:
    """Exactly the registry schema: {status, timezone, working_weekdays, holidays}."""
    block = _object(value, ("status", "timezone", "working_weekdays", "holidays"), where)
    status = block["status"]
    if status not in ("configured", "unconfigured"):
        _fail(f"{where}.status", "« configured » ou « unconfigured » attendu")
    name = _text(block["timezone"], f"{where}.timezone", 100)
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        _fail(f"{where}.timezone", f"fuseau horaire IANA inconnu : {name}")
    weekdays = block["working_weekdays"]
    if (
        not isinstance(weekdays, list) or len(weekdays) > 7
        or any(type(day) is not int or not 1 <= day <= 7 for day in weekdays)
        or len(set(weekdays)) != len(weekdays)
    ):
        _fail(f"{where}.working_weekdays", "jours ISO uniques, de 1 (lundi) à 7 (dimanche)")
    holidays = block["holidays"]
    if not isinstance(holidays, list) or len(holidays) > 80:
        _fail(f"{where}.holidays", "liste d'au plus 80 dates attendue")
    days = [_iso_date(item, f"{where}.holidays[{index}]") for index, item in enumerate(holidays)]
    if len(set(days)) != len(days):
        _fail(f"{where}.holidays", "dates dupliquées")
    if (status == "configured") != bool(weekdays) or (status == "unconfigured" and days):
        _fail(where, "état du calendrier incohérent avec son contenu")
    return WorkingCalendar(
        configured=status == "configured", timezone_name=name,
        working_weekdays=frozenset(weekdays), holidays=frozenset(days),
    )


@dataclass(frozen=True)
class SourceDocument:
    """A dated client document copy and its SHA-256 (FAB-005)."""

    id: str
    title: str
    version: str
    dated: date
    path: str
    sha256: str


@dataclass(frozen=True)
class SourceCheck:
    id: str
    path: str
    expected_sha256: str
    actual_sha256: str | None

    @property
    def ok(self) -> bool:
        return self.actual_sha256 == self.expected_sha256


def _sources(value) -> tuple[str, str, tuple[SourceDocument, ...]]:
    source = _object(value, ("specification", "parameters", "documents"), "source")
    specification = _text(source["specification"], "source.specification", 300)
    parameters = _text(source["parameters"], "source.parameters", 300)
    documents = source["documents"]
    if not isinstance(documents, list) or not 1 <= len(documents) <= 10:
        _fail("source.documents", "liste de 1 à 10 documents attendue")
    result = []
    for index, item in enumerate(documents):
        where = f"source.documents[{index}]"
        entry = _object(item, ("id", "title", "version", "dated", "path", "sha256"), where)
        if not isinstance(entry["sha256"], str) or not _SHA256.fullmatch(entry["sha256"]):
            _fail(f"{where}.sha256", "empreinte SHA-256 hexadécimale en minuscules attendue")
        if not isinstance(entry["path"], str) or not _CLIENT_COPY.fullmatch(entry["path"]):
            _fail(f"{where}.path", "copie datée attendue sous docs/client/")
        result.append(SourceDocument(
            id=_text(entry["id"], f"{where}.id", 20),
            title=_text(entry["title"], f"{where}.title", 200),
            version=_text(entry["version"], f"{where}.version", 20),
            dated=_iso_date(entry["dated"], f"{where}.dated"),
            path=entry["path"],
            sha256=entry["sha256"],
        ))
    identifiers = [document.id for document in result]
    if len(set(identifiers)) != len(identifiers) or not set(_SOURCE_NAMES) <= set(identifiers):
        _fail("source.documents", "identifiants uniques attendus, dont SLA et BAREME")
    return specification, parameters, tuple(result)


def _sla(value) -> dict:
    block = _object(value, (
        "small_parcel_max_cumulative_cm", "long_distance_min_km", "pickup_cutoff_local_time",
        "deadline_working_days", "compliance_target_percent",
    ), "sla")
    cutoff = block["pickup_cutoff_local_time"]
    if not isinstance(cutoff, str) or not _TIME.fullmatch(cutoff):
        _fail("sla.pickup_cutoff_local_time", "heure HH:MM:SS attendue")
    try:
        cutoff_time = time.fromisoformat(cutoff)
    except ValueError:
        _fail("sla.pickup_cutoff_local_time", f"heure invalide : {cutoff}")
    days = _object(block["deadline_working_days"], codes.SERVICE_CODES, "sla.deadline_working_days")
    return {
        "small_parcel_max_cm": _integer(
            block["small_parcel_max_cumulative_cm"], "sla.small_parcel_max_cumulative_cm", 1, 1000,
        ),
        "long_distance_min_km": _integer(
            block["long_distance_min_km"], "sla.long_distance_min_km", 1, 20_000,
        ),
        "pickup_cutoff": cutoff_time,
        "deadline_working_days": {
            code: _integer(days[code], f"sla.deadline_working_days.{code}", 1, 365)
            for code in codes.SERVICE_CODES
        },
        "compliance_target_percent": _integer(
            block["compliance_target_percent"], "sla.compliance_target_percent", 1, 100,
        ),
    }


def _indemnity(value) -> dict:
    block = _object(value, (
        "flow_profiles", "rates_percent", "high_volume_more_than_parcels",
        "high_volume_lookback_months", "cap_percent_of_price", "claim_window_days",
        "payment_delay_days", "human_validation_above_cents",
    ), "indemnity")
    flows = block["flow_profiles"]
    if not isinstance(flows, Mapping) or not flows or set(flows) - set(codes.FLOWS):
        _fail("indemnity.flow_profiles", f"flux parmi {list(codes.FLOWS)} attendus")
    for flow, profile in flows.items():
        if profile not in codes.BASE_PROFILES:
            _fail(f"indemnity.flow_profiles.{flow}", f"profil parmi {list(codes.BASE_PROFILES)}")
    rates = _object(block["rates_percent"], codes.PROFILES, "indemnity.rates_percent")
    return {
        "flow_profiles": dict(flows),
        "rates_percent": {
            profile: _integer(rates[profile], f"indemnity.rates_percent.{profile}", 0, 100)
            for profile in codes.PROFILES
        },
        "high_volume_more_than": _integer(
            block["high_volume_more_than_parcels"], "indemnity.high_volume_more_than_parcels",
            0, 10_000_000,
        ),
        "high_volume_lookback_months": _integer(
            block["high_volume_lookback_months"], "indemnity.high_volume_lookback_months", 1, 120,
        ),
        "cap_percent": _integer(
            block["cap_percent_of_price"], "indemnity.cap_percent_of_price", 0, 100,
        ),
        "claim_window_days": _integer(
            block["claim_window_days"], "indemnity.claim_window_days", 1, 3650,
        ),
        "payment_delay_days": _integer(
            block["payment_delay_days"], "indemnity.payment_delay_days", 1, 3650,
        ),
        "human_validation_above_cents": _integer(
            block["human_validation_above_cents"], "indemnity.human_validation_above_cents",
            0, 100_000_000,
        ),
    }


def _custody(value) -> dict:
    """Custody-gap thresholds (FR-004 extension), added to v1 on 16/12/2026."""
    block = _object(value, (
        "handover_ack_hours", "left_on_truck_grace_minutes", "silent_transit_hours",
    ), "alerts.custody")
    return {
        "handover_ack_hours": _integer(
            block["handover_ack_hours"], "alerts.custody.handover_ack_hours", 1, 240,
        ),
        "left_on_truck_grace_minutes": _integer(
            block["left_on_truck_grace_minutes"], "alerts.custody.left_on_truck_grace_minutes",
            0, 1440,
        ),
        "silent_transit_hours": _integer(
            block["silent_transit_hours"], "alerts.custody.silent_transit_hours", 1, 240,
        ),
    }


@dataclass(frozen=True)
class ContractPolicy:
    """Validated, immutable contract parameters; build it with load_policy or parse_policy."""

    policy_version: str
    specification: str
    parameters: str
    sources: tuple[SourceDocument, ...]
    small_parcel_max_cm: int
    long_distance_min_km: int
    pickup_cutoff: time
    deadline_working_days: Mapping[str, int]
    compliance_target_percent: int
    flow_profiles: Mapping[str, str]
    rates_percent: Mapping[str, int]
    high_volume_more_than: int
    high_volume_lookback_months: int
    cap_percent: int
    claim_window_days: int
    payment_delay_days: int
    human_validation_above_cents: int
    unpicked_after_hours: int
    handover_ack_hours: int
    left_on_truck_grace_minutes: int
    silent_transit_hours: int
    tariff_status: str
    tariff_cents: Mapping[str, int]
    calendar: WorkingCalendar
    registry_json: str | None
    document_json: str

    def document(self) -> dict:
        """A fresh copy of the effective policy document, registry overlays included."""
        return json.loads(self.document_json)

    @property
    def registry(self) -> dict | None:
        """Provenance of the registry overlay (version, components, revision...), if any."""
        return None if self.registry_json is None else json.loads(self.registry_json)

    def source(self, identifier: str) -> SourceDocument:
        for document in self.sources:
            if document.id == identifier:
                return document
        raise KeyError(identifier)

    def label(self, identifier: str) -> str:
        """Short French citation, e.g. 'SLA v1.0' or 'barème v1.1'."""
        document = self.source(identifier)
        return f"{_SOURCE_NAMES.get(identifier, document.id)} v{document.version}"

    def price_cents(self, service_code: str) -> int | None:
        """Tariff price excl. VAT in cents; refuses an unconfigured grid (never substitutes)."""
        if self.tariff_status != "configured":
            raise PolicyError("Grille tarifaire non configurée : aucun prix n'est substitué.")
        return self.tariff_cents.get(service_code)


def _build(document: Mapping, registry: dict | None) -> ContractPolicy:
    try:
        top = _object(_plain(document), _TOP_KEYS, "politique")
        version = _text(top["policy_version"], "policy_version", 100)
        specification, parameters, sources = _sources(top["source"])
        sla = _sla(top["sla"])
        indemnity = _indemnity(top["indemnity"])
        alerts = _object(top["alerts"], ("unpicked_after_hours", "custody"), "alerts")
        unpicked = _integer(
            alerts["unpicked_after_hours"], "alerts.unpicked_after_hours", 1, 10_000,
        )
        custody = _custody(alerts["custody"])
        tariff_status, prices = _tariff_grid(top["tariff_grid"])
        calendar = _calendar(top["calendar"])
        document_json = json.dumps(top, ensure_ascii=False, sort_keys=True, allow_nan=False)
    except _Invalid as error:
        raise PolicyError(f"INVALID_POLICY: {error}.") from None
    except (TypeError, ValueError) as error:
        raise PolicyError(f"INVALID_POLICY: document non sérialisable en JSON ({error}).") from None
    return ContractPolicy(
        policy_version=version,
        specification=specification,
        parameters=parameters,
        sources=sources,
        small_parcel_max_cm=sla["small_parcel_max_cm"],
        long_distance_min_km=sla["long_distance_min_km"],
        pickup_cutoff=sla["pickup_cutoff"],
        deadline_working_days=MappingProxyType(sla["deadline_working_days"]),
        compliance_target_percent=sla["compliance_target_percent"],
        flow_profiles=MappingProxyType(indemnity["flow_profiles"]),
        rates_percent=MappingProxyType(indemnity["rates_percent"]),
        high_volume_more_than=indemnity["high_volume_more_than"],
        high_volume_lookback_months=indemnity["high_volume_lookback_months"],
        cap_percent=indemnity["cap_percent"],
        claim_window_days=indemnity["claim_window_days"],
        payment_delay_days=indemnity["payment_delay_days"],
        human_validation_above_cents=indemnity["human_validation_above_cents"],
        unpicked_after_hours=unpicked,
        handover_ack_hours=custody["handover_ack_hours"],
        left_on_truck_grace_minutes=custody["left_on_truck_grace_minutes"],
        silent_transit_hours=custody["silent_transit_hours"],
        tariff_status=tariff_status,
        tariff_cents=MappingProxyType(prices),
        calendar=calendar,
        registry_json=None if registry is None else json.dumps(registry, ensure_ascii=False),
        document_json=document_json,
    )


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"clé JSON dupliquée : {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"nombre JSON non fini : {value}")


def parse_policy(document: Mapping) -> ContractPolicy:
    """Validate an in-memory policy document strictly (unknown or missing keys are refused)."""
    return _build(document, None)


def load_policy(path: str | Path | None = None) -> ContractPolicy:
    """Load a versioned JSON policy; any invalid or ambiguous content raises PolicyError."""
    location = Path(path) if path is not None else DEFAULT_POLICY_PATH
    try:
        document = json.loads(
            location.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_pairs, parse_constant=_reject_constant,
        )
    except OSError as error:
        raise PolicyError(
            f"INVALID_POLICY: lecture impossible de {location.name} ({type(error).__name__})."
        ) from None
    except ValueError as error:
        raise PolicyError(f"INVALID_POLICY: JSON invalide ({error}).") from None
    return parse_policy(document)


@functools.cache
def default_policy() -> ContractPolicy:
    """The bundled policy (contract-rules v1), loaded once; policies are immutable."""
    return load_policy()


def _plain(value):
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value


def apply_registry(
    policy: ContractPolicy, document: Mapping, *, provenance: Mapping | None = None,
    components: Iterable[str] = REGISTRY_COMPONENTS,
) -> ContractPolicy:
    """Overlay the parameter registry's tariff grid and/or calendar (docs/registre-parametres.md).

    The registry is authoritative for these components. A component whose status is
    ``unconfigured`` raises RegistryUnconfigured: the bundled values are never substituted.
    ``provenance`` (e.g. ActiveFabricPolicy.provenance: revision, policy_id, sha256) is kept
    with the policy and copied into every decision record.
    """
    selected = tuple(components)
    if (
        not selected or len(set(selected)) != len(selected)
        or set(selected) - set(REGISTRY_COMPONENTS)
    ):
        raise PolicyError("INVALID_REGISTRY: composants attendus parmi tariff_grid et calendar.")
    if not isinstance(document, Mapping):
        raise PolicyError("INVALID_REGISTRY: objet JSON attendu.")
    try:
        version = _text(document.get("policy_version"), "registre.policy_version", 100)
    except _Invalid as error:
        raise PolicyError(f"INVALID_REGISTRY: {error}.") from None
    merged = policy.document()
    for name in selected:
        block = document.get(name)
        if isinstance(block, Mapping) and block.get("status") == "unconfigured":
            raise RegistryUnconfigured(
                f"REGISTRY_UNCONFIGURED: le composant {name} du registre ({version}) est "
                "« unconfigured » : aucune valeur n'est substituée."
            )
        try:
            (_tariff_grid if name == "tariff_grid" else _calendar)(block, f"registre.{name}")
        except _Invalid as error:
            raise PolicyError(f"INVALID_REGISTRY: {error}.") from None
        merged[name] = _plain(block)
    record: dict = {"policy_version": version, "components": list(selected)}
    for key, value in dict(provenance or {}).items():
        if not isinstance(key, str) or not _PROVENANCE_KEY.fullmatch(key) or key in record:
            raise PolicyError("INVALID_REGISTRY: clé de provenance invalide.")
        if not (
            value is None or type(value) is int or isinstance(value, str) and len(value) <= 200
        ):
            raise PolicyError(f"INVALID_REGISTRY: valeur de provenance invalide pour {key}.")
        record[key] = value
    return _build(merged, record)


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_sources(policy: ContractPolicy, root: str | Path) -> tuple[SourceCheck, ...]:
    """Compare each dated client copy under ``root`` with the SHA-256 of the policy (FAB-005)."""
    checks = []
    for document in policy.sources:
        location = Path(root).joinpath(*document.path.split("/"))
        actual = file_sha256(location) if location.is_file() else None
        checks.append(SourceCheck(document.id, document.path, document.sha256, actual))
    return tuple(checks)
