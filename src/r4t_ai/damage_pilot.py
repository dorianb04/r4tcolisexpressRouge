"""Image-grounded Decision-1.1 observations; dev-only pilot with human review."""

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlparse

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings

from .damage_claims import escalate_damage
from .damage_fixtures import fixture_image
from .decisions import DecisionService
from .settings import Settings
from .transport import AzureTransport, default_credential

LOGGER = logging.getLogger(__name__)
PROMPT_VERSION = "parcel-packaging-decision-v1"


class Observation(StrEnum):
    NONE_VISIBLE = "none_visible"
    CRUSHED = "crushed"
    TORN = "torn"
    UNUSABLE = "unusable"
    UNCERTAIN = "uncertain"


class VisionUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class VisionAssessment:
    observation: Observation
    confidence: float
    probabilities: dict[str, float]
    can_confirm: bool


def account_url(value: str, suffix: str) -> str:
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]*" + re.escape(suffix), parsed.netloc)
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"Expected an Azure HTTPS account endpoint ending in {suffix}.")
    return value.rstrip("/")


class DamageVision:
    def __init__(self, client, endpoint, deployment):
        self.client = client
        self.endpoint = account_url(endpoint, ".services.ai.azure.com")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", deployment):
            raise ValueError("Invalid Foundry deployment name.")
        self.deployment = deployment
        self.service = DecisionService(client, Settings(
            foundry_endpoint=self.endpoint, project_endpoint="", search_endpoint="",
            decision_deployment=deployment,
        ))

    def assess(self, image: bytes) -> VisionAssessment:
        result = self.service.inspect_packaging(image)
        if "answers" not in result:
            raise VisionUnavailable("Decision-1.1 did not return a usable observation.")
        answer = result["answers"]["packaging"]
        return VisionAssessment(
            Observation(answer["choice"]), answer["confidence"],
            answer["probabilities"], result["route"] != "human_decides"
            and answer["choice"] not in (Observation.UNUSABLE, Observation.UNCERTAIN),
        )


class PilotSql:
    def __init__(self, server, database):
        if not re.fullmatch(
            r"[a-z0-9.-]+\.database\.fabric\.microsoft\.com", server.removesuffix(",1433"),
            re.IGNORECASE,
        ):
            raise ValueError("Expected the dev Fabric SQL transaction server.")
        if not re.fullmatch(r"R4TColisExpress-[a-zA-Z0-9-]+", database, re.IGNORECASE):
            raise ValueError("Expected the physical R4TColisExpress dev database name.")
        self.connection_string = (
            f"Server={server.removesuffix(',1433')},1433;Database={database};"
            "Authentication=ActiveDirectoryDefault;"
            "Encrypt=yes;TrustServerCertificate=no;"
        )

    def _query(self, command, params, *, many=False):
        from mssql_python import connect

        with connect(self.connection_string, timeout=10) as conn:
            with conn.cursor() as cursor:
                cursor.execute(command, params)
                result = cursor.fetchall() if many else cursor.fetchone()
            conn.commit()
        return result

    def _execute(self, command, *params):
        result = self._query(command, params)
        if result is None:
            raise RuntimeError("The SQL pilot did not return a case.")
        return result

    def begin(self, case_id, parcel_id, digest):
        return self._execute("EXEC avarie_pilote.Ouvrir ?, ?, ?", str(case_id), parcel_id, digest)[0]

    def finish(self, case_id, result, deployment):
        return self._execute(
            "EXEC avarie_pilote.EnregistrerSuggestion ?, ?, ?, ?",
            str(case_id), result, deployment, PROMPT_VERSION,
        )[0]

    def review(self, case_id, result):
        return self._execute("EXEC avarie_pilote.Valider ?, ?", str(case_id), result)[0]

    def show(self, case_id):
        row = self._execute("EXEC avarie_pilote.Lire ?", str(case_id))
        return dict(zip((
            "parcel_id", "photo_sha256", "suggestion", "model", "prompt_version",
            "human_observation", "opened_utc", "validated_utc",
        ), row, strict=True))

    def claim_exists(self, *key):
        return bool(self._execute(
            "DECLARE @Exists bit; EXEC avarie_pilote.PreparerReclamation ?, ?, ?, ?, "
            "@Exists OUTPUT; SELECT @Exists;", *key,
        )[0])

    def enqueue_claim(self, *params):
        row = self._execute("EXEC avarie_pilote.EscaladerReclamation ?, ?, ?, ?, ?, ?, ?, ?", *params)
        return dict(zip(("claim_id", "motif", "reason"), row, strict=True))

    def support_queue(self):
        return [
            dict(zip((
                "claim_id", "parcel_id", "scenario", "motif", "reason", "evidence_case",
                "opened_utc",
            ), row, strict=True))
            for row in self._query("EXEC avarie_pilote.FileSupport", (), many=True)
        ]


class PilotProofs:
    def __init__(self, endpoint, credential):
        self.container = BlobServiceClient(
            account_url(endpoint, ".blob.core.windows.net"), credential=credential, retry_total=1,
        ).get_container_client("preuves")

    def put(self, case_id, image):
        blob = self.container.get_blob_client(f"pilote-avarie/{case_id}.jpg")
        try:
            blob.upload_blob(
                image, overwrite=False, content_settings=ContentSettings(content_type="image/jpeg"),
            )
        except ResourceExistsError:
            if blob.download_blob(offset=0, length=len(image) + 1).readall() != image:
                raise ValueError("The case already has different evidence.") from None


def assess_parcel(sql, proofs, vision, *, case_id, parcel_id, fixture):
    image = fixture_image(fixture)
    result = sql.begin(case_id, parcel_id, hashlib.sha256(image).hexdigest())
    if result is None:
        proofs.put(case_id, image)
        try:
            result = vision.assess(image).observation.value
        except VisionUnavailable as exc:
            LOGGER.warning("Avarie Foundry indisponible : %s", type(exc.__cause__).__name__)
            result = "unavailable"
        result = sql.finish(case_id, result, vision.deployment)
    return {
        "case_id": str(case_id), "suggestion": result, "advisory_only": True, "synthetic": True,
    }


def execute_damage(args):
    if args.command == "damage-fixtures":
        from .damage_fixtures import write_fixtures

        return write_fixtures(args.output)
    if os.environ.get("R4T_DAMAGE_PILOT") != "dev":
        raise ValueError("Enable this operator tool explicitly for the dev pilot.")
    if args.command in ("damage-claim", "damage-support-queue"):
        sql = PilotSql(os.environ["R4T_DAMAGE_SQL_SERVER"], os.environ["R4T_DAMAGE_SQL_DATABASE"])
        if args.command == "damage-support-queue":
            return {"status": "human_review", "items": sql.support_queue(), "synthetic": True}
        return escalate_damage(
            sql, DecisionService(AzureTransport(), Settings.from_env()),
            claim_id=args.claim_id, parcel_id=args.parcel_id, scenario=args.scenario,
            evidence_case=args.evidence_case,
        )
    if args.command in ("damage-review", "damage-show"):
        sql = PilotSql(os.environ["R4T_DAMAGE_SQL_SERVER"], os.environ["R4T_DAMAGE_SQL_DATABASE"])
        if args.command == "damage-show":
            result = sql.show(args.case_id)
            return {
                **result, "case_id": str(args.case_id), "synthetic": True,
                "proof_blob": f"pilote-avarie/{args.case_id}.jpg" if result["suggestion"] else None,
            }
        result = sql.review(args.case_id, args.observation)
        return {"case_id": str(args.case_id), "human_observation": result, "synthetic": True}
    credential = default_credential()
    vision = DamageVision(
        AzureTransport(credential=credential),
        os.environ["R4T_DAMAGE_FOUNDRY_ENDPOINT"],
        os.environ["R4T_DAMAGE_FOUNDRY_DEPLOYMENT"],
    )
    if args.command == "damage-preview":
        result = vision.assess(fixture_image(args.fixture))
        return {
            "suggestion": result.observation.value, "confidence": result.confidence,
            "probabilities": result.probabilities,
            "advisory_only": True, "synthetic": True,
        }
    sql = PilotSql(os.environ["R4T_DAMAGE_SQL_SERVER"], os.environ["R4T_DAMAGE_SQL_DATABASE"])
    proofs = PilotProofs(os.environ["R4T_DAMAGE_BLOB_ENDPOINT"], credential)
    return assess_parcel(
        sql, proofs, vision, case_id=args.case_id, parcel_id=args.parcel_id, fixture=args.fixture,
    )
