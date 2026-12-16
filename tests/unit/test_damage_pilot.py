import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, call
from uuid import uuid4

import pytest
from azure.core.exceptions import ResourceExistsError
from PIL import Image
from requests import Timeout

from r4t_ai.damage_fixtures import EXPECTED, fixture_image
from r4t_ai.damage_pilot import (
    DamageVision,
    Observation,
    PilotProofs,
    PilotSql,
    VisionAssessment,
    VisionUnavailable,
    assess_parcel,
)


def test_synthetic_fixture_images_are_reproducible_distinct_and_have_no_exif():
    images = [fixture_image(name) for name in EXPECTED]
    assert len(set(images)) == len(EXPECTED)
    assert images[0] == fixture_image(next(iter(EXPECTED)))
    for data in images:
        with Image.open(BytesIO(data)) as photo:
            assert photo.format == "JPEG"
            assert not photo.getexif()


@pytest.mark.parametrize("observed", ["crushed", "unusable"])
def test_advisory_vision_sends_private_bytes_and_returns_model_observation_and_comment(observed):
    client = Mock()
    comment = "Le coin supérieur droit présente un pli marqué sur la photo."
    client.request.return_value = {"status": "completed", "output": [{
        "type": "message", "content": [{
            "type": "output_text", "text": json.dumps({"observation": observed, "comment": comment}),
        }],
    }]}
    vision = DamageVision(client, "https://sandbox.openai.azure.com", "llm")
    assert vision.assess(b"synthetic-image") == VisionAssessment(Observation(observed), comment)
    payload = client.request.call_args.kwargs["json"]
    assert payload["store"] is False
    assert payload["input"][0]["content"][0]["image_url"] == (
        "data:image/jpeg;base64,c3ludGhldGljLWltYWdl"
    )
    assert "tools" not in payload


@pytest.mark.parametrize("comment", ["", "  ", None, 42, "a" * 501])
def test_vision_rejects_missing_or_invalid_comment_instead_of_using_a_template(comment):
    client = Mock()
    client.request.return_value = {"status": "completed", "output": [{
        "type": "message", "content": [{
            "type": "output_text",
            "text": json.dumps({"observation": "none_visible", "comment": comment}),
        }],
    }]}
    with pytest.raises(VisionUnavailable):
        DamageVision(client, "https://sandbox.openai.azure.com", "llm").assess(b"synthetic")


@pytest.mark.parametrize("response", [
    {"status": "incomplete", "output": []},
    {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "refusal", "refusal": "Cannot inspect."},
    ]}]},
    {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": '{"observation":"release_parcel"}'},
    ]}]},
    {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": '{"observation":"none_visible"}'},
    ]}]},
    {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": '{"observation":"release_parcel","comment":"Sortir."}'},
    ]}]},
])
def test_vision_abstains_on_unusable_or_out_of_contract_response(response):
    vision = DamageVision(
        SimpleNamespace(request=lambda *args, **kwargs: response),
        "https://sandbox.openai.azure.com", "llm",
    )
    with pytest.raises(VisionUnavailable):
        vision.assess(b"synthetic-image")


def test_scope_is_checked_before_blob_or_model_access():
    sql, proofs, vision = Mock(), Mock(), Mock()
    sql.begin.side_effect = PermissionError("Pilot parcel unavailable")
    with pytest.raises(PermissionError):
        assess_parcel(sql, proofs, vision, case_id=uuid4(), parcel_id=8, fixture="intact")
    proofs.put.assert_not_called()
    vision.assess.assert_not_called()


def test_outage_still_records_reviewable_case_after_photo_and_retry_skips_model():
    dependencies = Mock()
    case = uuid4()
    dependencies.sql.begin.side_effect = [None, "unavailable"]
    dependencies.vision.assess.side_effect = VisionUnavailable()  # No inference decision.
    dependencies.vision.deployment = "llm"
    dependencies.sql.finish.return_value = "unavailable"
    for _ in range(2):
        output = assess_parcel(
            dependencies.sql, dependencies.proofs, dependencies.vision,
            case_id=case, parcel_id=8, fixture="torn",
        )
        assert output["suggestion"] == "unavailable" and output["advisory_only"]
    dependencies.proofs.put.assert_called_once()
    dependencies.vision.assess.assert_called_once()
    dependencies.sql.finish.assert_called_once_with(case, "unavailable", "llm")
    assert [entry[0] for entry in dependencies.mock_calls] == [
        call.sql.begin()[0], call.proofs.put()[0], call.vision.assess()[0],
        call.sql.finish()[0], call.sql.begin()[0],
    ]


def test_transport_timeout_is_converted_to_vision_unavailable():
    client = Mock()
    client.request.side_effect = Timeout()
    with pytest.raises(VisionUnavailable):
        DamageVision(client, "https://sandbox.openai.azure.com", "llm").assess(b"synthetic")


def test_fabric_metadata_endpoint_retains_exactly_one_trusted_port():
    sql = PilotSql("workspace.database.fabric.microsoft.com,1433", "R4TColisExpress-dev")
    assert "Server=workspace.database.fabric.microsoft.com,1433;Database=" in sql.connection_string
    with pytest.raises(ValueError):
        PilotSql("workspace.database.fabric.microsoft.com,1444", "R4TColisExpress-dev")


@pytest.mark.parametrize("existing", [b"same proof", b"wrong proof"])
def test_blob_replay_cannot_replace_the_evidence(existing, monkeypatch):
    container, blob = Mock(), Mock()
    container.get_blob_client.return_value = blob
    blob.upload_blob.side_effect = ResourceExistsError("Already uploaded")
    blob.download_blob.return_value.readall.return_value = existing
    factory = Mock()
    factory.return_value.get_container_client.return_value = container
    monkeypatch.setattr("r4t_ai.damage_pilot.BlobServiceClient", factory)
    proofs = PilotProofs("https://sandbox.blob.core.windows.net", credential=Mock())
    case = uuid4()
    if existing == b"same proof":
        proofs.put(case, b"same proof")
    else:
        with pytest.raises(ValueError, match="different evidence"):
            proofs.put(case, b"same proof")
    container.get_blob_client.assert_called_once_with(f"pilote-avarie/{case}.jpg")
    assert blob.upload_blob.call_args.kwargs["overwrite"] is False
