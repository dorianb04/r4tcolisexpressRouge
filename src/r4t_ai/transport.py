"""Entra-only REST transport with bounded retries for replay-safe operations."""

import logging
import os
import time
from urllib.parse import urlparse

import requests
from azure.identity import AzureCliCredential, ManagedIdentityCredential

LOGGER = logging.getLogger(__name__)


def default_credential():
    if os.environ.get("IDENTITY_ENDPOINT"):
        return ManagedIdentityCredential(client_id=os.environ.get("AZURE_CLIENT_ID"))
    return AzureCliCredential(
        tenant_id=os.environ.get("AZURE_TENANT_ID", "c85c5d86-e320-4e18-ac8a-a18da3f2b54d")
    )


class AzureTransport:
    def __init__(self, credential=None, session=None, *, timeout=(10, 90)):
        if credential is None:
            credential = default_credential()
        self.credential = credential
        self.session = session or requests.Session()
        self.timeout = timeout

    def request(
        self, method: str, url: str, *, scope: str, json=None, params=None, if_match=None,
    ) -> dict:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.endswith(
                (".services.ai.azure.com", ".openai.azure.com", ".search.windows.net")
            )
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
        ):
            raise ValueError("Refusing to send Azure credentials to an untrusted endpoint.")
        replay_safe = method.upper() in ("GET", "PUT") or parsed.path.endswith(
            ("/docs/index", "/docs/search", "/embeddings", "/systemone")
        )
        for attempt in range(4):
            token = self.credential.get_token(scope).token
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            if if_match is not None:
                headers["If-Match"] = if_match
            response = self.session.request(
                method,
                url,
                headers=headers,
                json=json,
                params=params,
                timeout=self.timeout,
                allow_redirects=False,
            )
            if response.is_redirect:
                raise RuntimeError("Azure redirect refused to protect the bearer token.")
            if (
                replay_safe
                and response.status_code in (429, 502, 503, 504)
                and attempt < 3
            ):
                retry_after = response.headers.get("Retry-After", "")
                wait = min(float(retry_after), 120) if retry_after.isdigit() else 2 ** attempt
                LOGGER.warning(
                    "Azure retry: status=%s attempt=%s path=%s",
                    response.status_code, attempt + 1, parsed.path,
                )
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response.json() if response.content else {}
        raise RuntimeError("Azure request retry budget exhausted.")
