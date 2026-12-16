"""Input validation shared by the rules; messages are user-facing (French)."""

from . import codes


def check_identifier(value, name: str, *, required: bool = False) -> None:
    if value is None:
        if required:
            raise ValueError(f"{name} : identifiant requis.")
        return
    if (
        not isinstance(value, str) or not value.strip() or len(value) > 120
        or any(ord(character) < 32 for character in value)
    ):
        raise ValueError(f"{name} : identifiant non vide d'au plus 120 caractères attendu.")


def check_kind(value, name: str) -> None:
    if value is not None and value not in codes.PARTY_KINDS:
        raise ValueError(f"{name} : « individual » (particulier) ou « business » (entreprise).")


def check_count(value) -> None:
    if value is not None and (type(value) is not int or not 0 <= value <= 10_000_000):
        raise ValueError("client_parcels_last_12_months : entier positif ou nul attendu.")


def check_price(value, name: str) -> None:
    if value is not None and (type(value) is not int or not 0 <= value <= 100_000_000):
        raise ValueError(f"{name} : montant entier en centimes, positif ou nul, attendu.")


def check_service_code(value) -> None:
    if value is not None and value not in codes.SERVICE_CODES:
        raise ValueError(f"service_code : catégorie tarifaire inconnue : {value!r}.")


def check_key_account(value) -> None:
    if not isinstance(value, bool):
        raise TypeError("key_account : booléen attendu (liste explicite des grands comptes).")
