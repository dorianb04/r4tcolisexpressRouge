"""Stable rule codes (English identifiers) and their French user-facing labels."""

SMALL = "small"
BIG = "big"
CATEGORIES = (SMALL, BIG)
CATEGORY_LABELS = {SMALL: "petit colis", BIG: "gros colis"}

NATIONAL = "national"
INTERNATIONAL = "international"
ROUTE_LABELS = {NATIONAL: "envoi national", INTERNATIONAL: "envoi international"}

# One code per row of SLA v1.0 article 3; the same codes key the tariff grid.
SERVICE_FACTS = {
    "small_national_lt_200km": (SMALL, NATIONAL, "lt"),
    "small_national_ge_200km": (SMALL, NATIONAL, "ge"),
    "small_international": (SMALL, INTERNATIONAL, None),
    "big_national": (BIG, NATIONAL, None),
    "big_international": (BIG, INTERNATIONAL, None),
}
SERVICE_CODES = tuple(SERVICE_FACTS)
SERVICE_LABELS = {
    "small_national_lt_200km": "petit colis, national, moins de 200 km",
    "small_national_ge_200km": "petit colis, national, 200 km ou plus",
    "small_international": "petit colis, international",
    "big_national": "gros colis, national",
    "big_international": "gros colis, international",
}

INDIVIDUAL = "individual"
BUSINESS = "business"
PARTY_KINDS = (INDIVIDUAL, BUSINESS)
PARTY_KIND_LABELS = {INDIVIDUAL: "particulier", BUSINESS: "entreprise"}

KEY_ACCOUNT = "key_account"
HIGH_VOLUME = "high_volume"
PROFILES = (INDIVIDUAL, BUSINESS, KEY_ACCOUNT, HIGH_VOLUME)
BASE_PROFILES = (INDIVIDUAL, BUSINESS)
PROFILE_LABELS = {
    INDIVIDUAL: "particulier",
    BUSINESS: "entreprise",
    KEY_ACCOUNT: "client grand compte",
    HIGH_VOLUME: "client à fort volume",
}

FLOWS = ("C2C", "B2B", "B2C", "C2B")
FLOW_LABELS = {
    "C2C": "envoi entre deux particuliers",
    "B2B": "envoi entre deux entreprises",
    "B2C": "envoi d'une entreprise vers un particulier",
    "C2B": "envoi d'un particulier vers une entreprise",
}

PAYERS = ("sender", "recipient")
BENEFICIARY_LABELS = {
    "sender": "l'expéditeur, qui a payé le transport",
    "recipient": "le destinataire, qui a payé le transport",
    "client": "le Client titulaire du contrat de transport",
}

# Structured attempt results required by FR-007, with the labels used by the operations service.
ATTEMPT_RESULT_LABELS = {
    "delivered": "Livré",
    "absent": "Absent",
    "refused": "Refus",
    "access_impossible": "Accès impossible",
    "wrong_address": "Adresse incorrecte",
    "damaged": "Colis endommagé",
    "other": "Autre",
}
ATTEMPT_RESULTS = tuple(ATTEMPT_RESULT_LABELS)
# Attempt results that match a case of SLA v1.0 article 6.
EXCLUSION_RESULTS = frozenset({"absent", "refused", "access_impossible", "wrong_address"})
# Attempt results that do not prove a presentation at the delivery address (SLA art. 5).
UNPROVEN_PRESENTATION_RESULTS = frozenset({"access_impossible", "wrong_address", "other"})

# The six cases of SLA v1.0 article 6 (exclusions and suspensions).
EXCLUSION_LABELS = {
    "force_majeure": "force majeure au sens de l'article 1218 du Code civil",
    "address_issue": (
        "adresse de livraison erronée, incomplète ou inaccessible du fait du Client "
        "ou du destinataire"
    ),
    "recipient_absent_or_refused": (
        "absence ou refus du destinataire lors de la première présentation"
    ),
    "customs_hold": "retenue douanière ou administrative, ou documents douaniers incomplets",
    "non_compliant_packaging": "emballage non conforme ou marchandises interdites au transport",
    "delivery_change_requested": "modification de livraison demandée après la prise en charge",
}
EXCLUSION_REASONS = tuple(EXCLUSION_LABELS)

STATUS_LABELS = {
    "computed": "date limite calculée",
    "not_computable": "date limite non calculable",
    "met": "délai respecté",
    "breached": "délai dépassé",
    "pending": "en attente de première présentation",
    "unknown": "non évaluable",
    "due": "indemnité due",
    "not_due": "aucune indemnité due",
    "to_validate": "indemnité à valider par un humain",
    "out_of_window": "réclamation hors délai, transmise à un humain",
    "to_review": "à examiner par un humain",
    "on_time": "dans les temps",
    "at_limit": "à la limite",
    "at_risk": "à risque de dépassement",
}
DEADLINE_STATUSES = ("computed", "not_computable")
SLA_STATUSES = ("met", "breached", "pending", "unknown")
INDEMNITY_STATUSES = ("due", "not_due", "to_validate", "out_of_window", "to_review")
HUMAN_INDEMNITY_STATUSES = frozenset({"to_validate", "out_of_window", "to_review"})
RISK_STATUSES = ("on_time", "at_limit", "at_risk", "unknown")

# Custody-gap patterns (FR-004 extension), from the most specific to the least specific.
CUSTODY_PATTERN_LABELS = {
    "handover_unconfirmed": "remise non confirmée",
    "left_on_truck": "colis resté dans le camion",
    "silent_transit": "transit muet",
}
CUSTODY_PATTERNS = tuple(CUSTODY_PATTERN_LABELS)
CUSTODY_SEVERITY_LABELS = {"high": "élevée", "medium": "moyenne"}

FIELD_LABELS = {
    "pickup_at": "heure de prise en charge effective",
    "dimensions": "dimensions du colis",
    "distance_km": "distance routière",
    "pickup_country": "pays d'enlèvement",
    "delivery_country": "pays de livraison",
    "deadline": "date limite contractuelle",
    "first_presented_at": "date de première présentation",
    "first_attempt_result": "résultat structuré de la première présentation",
    "delivered_at": "date de livraison effective",
    "claim_received_at": "date de réception de la réclamation",
    "sender_kind": "nature de l'expéditeur (particulier ou entreprise)",
    "recipient_kind": "nature du destinataire (particulier ou entreprise)",
    "client_parcels_last_12_months": "nombre de colis confiés au cours des 12 mois précédents",
    "payer": "personne qui a payé le transport",
    "transport_price": "prix du transport HT ou catégorie tarifaire",
    "forecast": "date prévisionnelle de présentation",
}

# HYP-0xx come from docs/specification.md; HYP-Rxx are engine-level interpretations documented
# in docs/moteur-regles.md, still to be confirmed by the coaches.
HYPOTHESES = {
    "HYP-002": "Prix du transport issu de la grille tarifaire fictive des paramètres versionnés.",
    "HYP-003": "Envoi d'une entreprise vers un particulier : taux « entreprise » de 50 %.",
    "HYP-004": "Les grands comptes forment une liste explicite, fournie par l'appelant.",
    "HYP-006": "Heure sans fuseau interprétée comme heure de Paris ; calculs en heure de Paris.",
    "HYP-007": "« Après 17 h 00 » signifie strictement après 17:00:00.",
    "HYP-008": "Dimensions exprimées en centimètres.",
    "HYP-R01": (
        "Prise en charge un jour non ouvré, à 17 h 00 au plus tard : datée de ce jour ; seule une "
        "remise après 17 h 00 la reporte au jour ouvré suivant."
    ),
    "HYP-R02": (
        "Suspension de l'article 6 : tout jour ouvré touché, même en partie, est neutralisé."
    ),
    "HYP-R03": (
        "Exclusion enregistrée alors que le délai est dépassé : le lien de causalité est apprécié "
        "par un humain."
    ),
    "HYP-R04": (
        "Délais de réclamation (30 jours) et de versement (60 jours) en jours calendaires, dates "
        "en heure de Paris ; le 30e jour est encore dans le délai."
    ),
    "HYP-R05": "Envoi d'un particulier vers une entreprise : non couvert par le barème, humain.",
    "HYP-R06": (
        "Taux de respect : colis rattachés au mois de leur prise en charge réputée ; colis exclus "
        "neutralisés ; colis en attente encadrés par deux bornes."
    ),
    "HYP-R07": "Arrondi au centime le plus proche (demi-centime vers le haut), plafond tronqué.",
    "HYP-R08": (
        "Une tentative « Accès impossible », « Adresse incorrecte » ou « Autre » ne prouve pas la "
        "présentation à l'adresse de livraison : décision humaine."
    ),
    "HYP-R09": (
        "Seuils de rupture de garde proposés par l'équipe et calibrés sur l'historique, à "
        "confirmer avec l'exploitation ; âge compté depuis l'heure métier du dernier événement."
    ),
}


def normalize_attempt_result(value: str | None) -> str | None:
    """Accept a structured result code or its French label; anything else is refused."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError("Résultat de tentative : texte attendu.")
    if value in ATTEMPT_RESULT_LABELS:
        return value
    for code, label in ATTEMPT_RESULT_LABELS.items():
        if value == label:
            return code
    raise ValueError(f"Résultat de tentative inconnu : {value!r} (FR-007).")
