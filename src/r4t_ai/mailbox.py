"""Read-only import of an explicitly authorized fictitious mailbox corpus."""

import json
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests
from azure.identity import AzureCliCredential

from .audit import fingerprint


class GraphMailbox:
    def __init__(
        self, *, tenant_id: str, mailbox: str, operator_upn: str | None = None,
        credential=None, session=None,
    ):
        operator_upn = mailbox if operator_upn is None else operator_upn
        if (
            not tenant_id.strip()
            or any(not value.strip() or "@" not in value for value in (mailbox, operator_upn))
        ):
            raise ValueError("An explicit hackathon tenant, mailbox and operator are required.")
        self.tenant_id = tenant_id.strip()
        self.mailbox = mailbox.strip()
        self.operator_upn = operator_upn.strip()
        self.credential = credential or AzureCliCredential(tenant_id=tenant_id)
        self.session = session or requests.Session()

    def _get(self, url: str, *, params=None) -> dict:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https" or parsed.hostname != "graph.microsoft.com"
            or parsed.username or parsed.password or parsed.port not in (None, 443)
        ):
            raise ValueError("Graph pagination attempted an untrusted destination.")
        token = self.credential.get_token("https://graph.microsoft.com/.default").token
        response = self.session.get(
            url, params=params,
            headers={
                "Authorization": f"Bearer {token}",
                "Prefer": 'outlook.body-content-type="text"',
            },
            timeout=(10, 60), allow_redirects=False,
        )
        if response.is_redirect:
            raise RuntimeError("Graph redirect refused.")
        if response.status_code in (401, 403):
            permission = (
                "Mail.Read" if self.operator_upn.casefold() == self.mailbox.casefold()
                else "Mail.Read.Shared"
            )
            raise PermissionError(
                f"Graph read refused ({response.status_code}). The hackathon account needs "
                f"authorized {permission} access and mailbox rights; "
                "no consent or privilege grant was attempted."
            )
        response.raise_for_status()
        return response.json()

    def import_folder(self, folder_id: str, *, fictitious: bool, max_cases: int = 46) -> dict:
        if fictitious is not True:
            raise ValueError("Only an explicitly fictitious hackathon corpus may be imported.")
        if not folder_id.strip() or not 1 <= max_cases <= 1000:
            raise ValueError("An explicit folder and a maximum between 1 and 1000 are required.")
        profile = self._get(
            "https://graph.microsoft.com/v1.0/me",
            params={"$select": "userPrincipalName"},
        )
        connected_upn = profile.get("userPrincipalName")
        if (
            not isinstance(connected_upn, str)
            or connected_upn.casefold() != self.operator_upn.casefold()
        ):
            raise PermissionError("The connected account is not the selected hackathon operator.")
        collection = (
            f"https://graph.microsoft.com/v1.0/users/{quote(self.mailbox, safe='')}"
            f"/mailFolders/{quote(folder_id, safe='')}/messages"
        )
        url, seen_urls, cases = collection, set(), {}
        while url:
            if url in seen_urls or len(seen_urls) >= 100:
                raise RuntimeError("Invalid or excessive Graph pagination.")
            if unquote(urlparse(url).path) != unquote(urlparse(collection).path):
                raise ValueError("Graph pagination left the authorized mailbox folder.")
            seen_urls.add(url)
            page = self._get(url, params={
                "$select": "id,internetMessageId,subject,body",
                "$top": min(max_cases + 1, 100),
                "$orderby": "receivedDateTime asc",
            } if url == collection else None)
            for message in page["value"]:
                body = message.get("body", {})
                if body.get("contentType", "").casefold() != "text":
                    raise ValueError("Graph did not return plain text; no HTML/attachments imported.")
                content = body.get("content")
                subject = message.get("subject", "")
                identifier = message.get("internetMessageId") or message.get("id")
                if (
                    not isinstance(content, str) or not content.strip()
                    or not isinstance(subject, str) or not isinstance(identifier, str)
                    or not identifier
                ):
                    raise ValueError("A mailbox message has missing ID, subject or text.")
                case_id = fingerprint(identifier)
                case = {
                    "case_id": case_id,
                    "text": f"{subject}\n\n{content}".strip(),
                    "expected_reason": None,
                }
                if case_id in cases and cases[case_id] != case:
                    raise ValueError("A message ID has conflicting contents.")
                cases[case_id] = case
                if len(cases) > max_cases:
                    raise ValueError("The folder exceeds the limit; choose a dedicated corpus folder.")
            url = page.get("@odata.nextLink")
        if not cases:
            raise ValueError("The selected corpus folder is empty.")
        return {
            "fictitious": True,
            "labels_reviewed_by_human": False,
            "source": {
                "provider": "microsoft-graph-read-only",
                "tenant_id": self.tenant_id,
                "operator_sha256": fingerprint(self.operator_upn.casefold()),
                "mailbox_sha256": fingerprint(self.mailbox.casefold()),
                "folder_sha256": fingerprint(folder_id),
            },
            "cases": list(cases.values()),
        }


def save_mail_corpus(corpus: dict, output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(corpus, stream, ensure_ascii=False, indent=2)
