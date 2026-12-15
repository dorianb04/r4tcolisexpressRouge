from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from r4t_ai.mailbox import GraphMailbox, save_mail_corpus
from r4t_ai.replay import replay_claims


def reader(*responses, operator_upn=None):
    session = Mock()
    session.get.side_effect = [
        Mock(status_code=200, is_redirect=False, json=Mock(return_value=response))
        for response in responses
    ]
    credential = Mock()
    credential.get_token.return_value = SimpleNamespace(token="not-a-real-token")
    return GraphMailbox(
        tenant_id="test-tenant", mailbox="hackathon@example.test",
        operator_upn=operator_upn,
        session=session, credential=credential,
    )


def message(identifier="one"):
    return {
        "id": identifier, "subject": "Reclamation fictive",
        "body": {"contentType": "text", "content": "Mon colis de test est endommage."},
    }


def test_wrong_workiq_or_graph_account_stops_before_reading_any_mail():
    mailbox = reader({"userPrincipalName": "other@example.test"})
    with pytest.raises(PermissionError, match="connected account"):
        mailbox.import_folder("corpus", fictitious=True)
    assert mailbox.session.get.call_count == 1


def test_no_fictitious_attestation_means_no_network():
    mailbox = reader()
    with pytest.raises(ValueError, match="fictitious"):
        mailbox.import_folder("corpus", fictitious=False)
    mailbox.session.get.assert_not_called()


def test_shared_mailbox_requires_the_explicit_operator_before_target_folder_read():
    mailbox = reader(
        {"userPrincipalName": "Operator@example.test"},
        {"value": [message()]},
        operator_upn="operator@example.test",
    )
    corpus = mailbox.import_folder("inbox", fictitious=True)
    assert mailbox.session.get.call_args_list[1].args[0] == (
        "https://graph.microsoft.com/v1.0/users/hackathon%40example.test"
        "/mailFolders/inbox/messages"
    )
    assert corpus["source"]["operator_sha256"] != corpus["source"]["mailbox_sha256"]
    assert corpus["labels_reviewed_by_human"] is False
    mailbox.session.post.assert_not_called()
    mailbox.session.patch.assert_not_called()


def test_shared_target_is_not_accepted_as_the_selected_operator():
    mailbox = reader(
        {"userPrincipalName": "hackathon@example.test"},
        operator_upn="operator@example.test",
    )
    with pytest.raises(PermissionError, match="connected account"):
        mailbox.import_folder("inbox", fictitious=True)
    assert mailbox.session.get.call_count == 1


def test_shared_pagination_cannot_switch_to_the_operators_own_mailbox():
    mailbox = reader(
        {"userPrincipalName": "operator@example.test"},
        {
            "value": [message()],
            "@odata.nextLink": (
                "https://graph.microsoft.com/v1.0/users/operator%40example.test"
                "/mailFolders/inbox/messages?$skiptoken=next"
            ),
        },
        operator_upn="operator@example.test",
    )
    with pytest.raises(ValueError, match="authorized mailbox"):
        mailbox.import_folder("inbox", fictitious=True)
    assert mailbox.session.get.call_count == 2


def test_import_is_read_only_deduplicated_and_never_invents_labels():
    mailbox = reader(
        {"userPrincipalName": "hackathon@example.test"},
        {"value": [message(), message()]},
    )
    corpus = mailbox.import_folder("corpus", fictitious=True)
    assert len(corpus["cases"]) == 1
    assert corpus["cases"][0]["expected_reason"] is None
    assert corpus["labels_reviewed_by_human"] is False
    with pytest.raises(ValueError, match="Human-reviewed"):
        replay_claims(corpus, Mock())
    mailbox.session.post.assert_not_called()
    mailbox.session.patch.assert_not_called()


def test_pagination_cannot_change_host_or_mailbox():
    mailbox = reader(
        {"userPrincipalName": "hackathon@example.test"},
        {"value": [message()], "@odata.nextLink": "https://example.test/steal"},
    )
    with pytest.raises(ValueError, match="authorized mailbox"):
        mailbox.import_folder("corpus", fictitious=True)
    assert mailbox.session.get.call_count == 2


def test_import_does_not_silently_truncate_a_larger_folder():
    mailbox = reader(
        {"userPrincipalName": "hackathon@example.test"},
        {"value": [message("one"), message("two")]},
    )
    with pytest.raises(ValueError, match="exceeds the limit"):
        mailbox.import_folder("corpus", fictitious=True, max_cases=1)


def test_export_never_overwrites_human_labels(tmp_path):
    path = tmp_path / "corpus.json"
    save_mail_corpus({"labels_reviewed_by_human": True}, path)
    with pytest.raises(FileExistsError):
        save_mail_corpus({"labels_reviewed_by_human": False}, path)
    assert "true" in path.read_text(encoding="utf-8")
