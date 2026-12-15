from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from r4t_ai.transport import AzureTransport


def client(session):
    credential = Mock()
    credential.get_token.return_value = SimpleNamespace(token="not-a-real-token")
    return AzureTransport(credential, session)


def test_transport_rejects_external_hosts_before_requesting_a_token():
    session = Mock()
    transport = client(session)
    with pytest.raises(ValueError, match="untrusted"):
        transport.request("GET", "https://example.test/steal", scope="test")
    transport.credential.get_token.assert_not_called()
    session.request.assert_not_called()


def test_transport_does_not_retry_uncertain_agent_creation():
    response = Mock(status_code=503, is_redirect=False)
    response.raise_for_status.side_effect = RuntimeError("Unavailable")
    session = Mock()
    session.request.return_value = response
    with pytest.raises(RuntimeError, match="Unavailable"):
        client(session).request(
            "POST", "https://test.services.ai.azure.com/api/projects/test/assistants",
            scope="test", json={"name": "agent"},
        )
    assert session.request.call_count == 1


def test_replay_safe_indexing_retries_and_still_checks_response():
    retry = Mock(status_code=429, is_redirect=False, headers={"Retry-After": "1"})
    success = Mock(status_code=200, is_redirect=False, content=b"{}")
    success.json.return_value = {"value": []}
    session = Mock()
    session.request.side_effect = [retry, success]
    with patch("r4t_ai.transport.time.sleep") as sleep:
        result = client(session).request(
            "POST", "https://test.search.windows.net/indexes/test/docs/index",
            scope="test",
        )
    sleep.assert_called_once_with(1)
    assert result == {"value": []}
