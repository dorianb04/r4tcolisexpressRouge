"""Replay-safe background integration; failures fail the job visibly."""

import json
import os
import time
from datetime import timedelta

import httpx
from sqlalchemy import delete, func, select

from parcel_core.database import Outbox, Position, engine_for, now, sessions_for
from parcel_core.settings import Settings


def headers(settings):
    if settings.auth_mode == "password":
        gateway = os.environ["R4T_BUSINESS_GATEWAY_URL"].rstrip("/")
        with httpx.Client(timeout=30) as client:
            response = client.post(
                gateway + "/identity/login",
                json={"username": "worker", "password": os.environ["R4T_WORKER_PASSWORD"]},
            )
            response.raise_for_status()
            return {"Authorization": f"Bearer {response.json()['access_token']}"}
    from azure.identity import DefaultAzureCredential

    token = DefaultAzureCredential().get_token(f"api://{settings.audience}/.default")
    return {"Authorization": f"Bearer {token.token}"}


def publish_positions(session, namespace, hub, producer_factory=None):
    pending = session.scalars(
        select(Outbox)
        .where(Outbox.kind == "position.simulated", Outbox.published_at.is_(None))
        .order_by(Outbox.created_at)
        .limit(100)
    ).all()
    if not pending:
        return 0
    if not namespace or not hub:
        raise RuntimeError("Eventstream Entra namespace and hub are required; outbox retained")
    if producer_factory is None:
        from azure.eventhub import EventData, EventHubProducerClient
        from azure.identity import DefaultAzureCredential

        producer = EventHubProducerClient(
            fully_qualified_namespace=namespace,
            eventhub_name=hub,
            credential=DefaultAzureCredential(),
        )
    else:
        from azure.eventhub import EventData

        producer = producer_factory()
    with producer:
        for item in pending:
            batch = producer.create_batch()
            batch.add(EventData(json.dumps(item.payload)))
            producer.send_batch(batch)
            item.published_at = now()
        session.commit()
    return len(pending)


def ingest_incidents(session, body):
    from parcel_core.database import Incident

    events = (
        body
        if isinstance(body, list)
        else body.get("events", body.get("value"))
        if isinstance(body, dict)
        else None
    )
    if not isinstance(events, list):
        raise TypeError("Unsupported incidents payload; inspect the coaches' schema")
    for item in events:
        identifier = item.get("id") if isinstance(item, dict) else None
        if not isinstance(identifier, str) or not identifier or len(identifier) > 160:
            raise ValueError("Incident id missing or unsupported")
        prior = session.get(Incident, identifier)
        if prior and prior.payload != item:
            raise ValueError("Incident id reused with changed payload; reconciliation required")
        if not prior:
            session.add(Incident(id=identifier, payload=item))
            session.flush()
    session.commit()


def purge_positions(session):
    import logging
    import uuid

    cutoff = now() - timedelta(days=1)
    expired = (Outbox.kind == "position.simulated", Outbox.created_at < cutoff)
    unsent = session.scalar(
        select(func.count()).select_from(Outbox).where(*expired, Outbox.published_at.is_(None))
    )
    if unsent:
        logging.getLogger("r4t.parcels").warning(
            "Retention expires %s unpublished GPS events; no coordinates retained", unsent
        )
        session.add(
            Outbox(
                id=str(uuid.uuid4()),
                kind="telemetry.expired",
                payload={"unpublished_count": unsent, "cutoff": cutoff.isoformat() + "Z"},
            )
        )
    removed = session.execute(delete(Position).where(Position.occurred_at < cutoff)).rowcount
    session.execute(delete(Outbox).where(*expired))
    session.commit()
    return removed


def main():
    settings = Settings.from_env()
    settings.validate(require_gateway=False)
    engine = engine_for(settings)
    kind = os.environ["R4T_JOB"]
    if kind == "retention":
        with sessions_for(engine)() as session:
            purge_positions(session)
        return
    gateway = os.environ["R4T_BUSINESS_GATEWAY_URL"].rstrip("/")
    if kind == "simulator":
        for _ in range(110):
            with httpx.Client(timeout=30, headers=headers(settings)) as client:
                fleet = client.get(gateway + "/mobility/fleet")
                fleet.raise_for_status()
                for route in fleet.json():
                    if route["started"]:
                        response = client.post(gateway + f"/mobility/routes/{route['tour']}/tick")
                        response.raise_for_status()
                response = client.post(gateway + "/operations/reconcile")
                response.raise_for_status()
            with sessions_for(engine)() as session:
                publish_positions(
                    session,
                    os.getenv("R4T_EVENTHUB_NAMESPACE", ""),
                    os.getenv("R4T_EVENTHUB_NAME", ""),
                )
                purge_positions(session)
            time.sleep(30)
    elif kind == "collector":
        from azure.identity import DefaultAzureCredential
        from azure.keyvault.secrets import SecretClient

        key = (
            SecretClient(os.environ["KEY_VAULT_URI"], DefaultAzureCredential())
            .get_secret(os.environ["EVENTS_API_KEY_SECRET_NAME"])
            .value
        )
        with httpx.Client(timeout=30) as client:
            response = client.get(
                os.environ["EVENTS_API_URL"].rstrip("/") + "/events",
                headers={"x-functions-key": key},
            )
            response.raise_for_status()
            body = response.json()
        with sessions_for(engine)() as session:
            ingest_incidents(session, body)
    else:
        raise ValueError(f"Unknown job {kind}")


if __name__ == "__main__":
    main()
