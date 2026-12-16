"""Offline composition tests using the existing business seed and incident ingestion."""

from dataclasses import replace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from api import main
from parcel_core.database import Constraint, engine_for, sessions_for
from parcel_core.manage import migrate, seed
from parcel_core.settings import Settings
from parcel_core.worker import ingest_incidents
from r4t_ai.business import BusinessData
from r4t_ai.http import (
    SUPPORT_ROLE,
    TOUR_ROLE,
    Principal,
    ProviderUnavailable,
    ResourceNotVisible,
    ServiceBindings,
)

TENANT = "11111111-1111-4111-8111-111111111111"
OBJECT = "33333333-3333-4333-8333-333333333333"
ACTOR = Principal(
    TENANT, OBJECT, frozenset({SUPPORT_ROLE, TOUR_ROLE}),
    frozenset({"access_as_user"}), "verified-user-assertion",
)


@pytest.fixture
def business():
    settings = Settings(database_url="sqlite:///:memory:", maps_mode="fixture")
    engine = engine_for(settings)
    migrate(engine)
    seed(engine, settings)
    sessions = sessions_for(engine)
    with sessions() as session:
        session.add_all([
            Constraint(
                id="RECALL-01", parcel_id="DEMO-001", reason="Rappel fictif",
                source="Exercice", active=True,
            ),
            Constraint(
                id="resolved", parcel_id="DEMO-001", reason="Clos",
                source="Exercice", active=False,
            ),
        ])
        ingest_incidents(session, [
            {"id": "external-1", "description": "Texte libre à qualifier"},
        ])
    yield BusinessData(sessions, TENANT), engine
    engine.dispose()


@pytest.mark.parametrize("role", [SUPPORT_ROLE, TOUR_ROLE])
def test_real_business_global_visibility_and_authorization_before_facts(business, role):
    adapter, engine = business
    statements = []
    event.listen(
        engine, "before_cursor_execute",
        lambda conn, cursor, statement, params, context, many: statements.append(statement),
    )
    actor = replace(ACTOR, roles=frozenset({role}))
    evidence = adapter.read(actor, "parcel", "DEMO-001")
    assert evidence.resource_id == "DEMO-001"
    assert evidence.data["warehouse"] == "DEMO-TOURS"
    assert evidence.data["constraints"] == [
        {"id": "RECALL-01", "reason": "Rappel fictif", "source": "Exercice"},
    ]
    assert statements[0].split("FROM")[0].strip() == "SELECT r4t_parcel.id"
    assert "r4t_parcel.warehouse" in statements[1]
    assert not any("r4t_access" in statement for statement in statements)
    incident = adapter.read(actor, "incident", "external-1")
    assert incident.data["payload"] == {
        "id": "external-1", "description": "Texte libre à qualifier",
    }


@pytest.mark.parametrize("overrides", [
    {"tenant_id": "44444444-4444-4444-8444-444444444444"},
    {"object_id": "demo-support"},
    {"roles": frozenset({"Support", "R4T.Worker", "R4T.Client"})},
    {"scopes": frozenset()},
    {"scopes": frozenset({"unrelated"})},
    {"user_assertion": None},
])
def test_rejected_identity_never_opens_database(overrides):
    sessions = Mock()
    adapter = BusinessData(sessions, TENANT)
    for kind in ("parcel", "incident"):
        for key in ("DEMO-001", "absent"):
            with pytest.raises(ResourceNotVisible):
                adapter.read(replace(ACTOR, **overrides), kind, key)
    sessions.assert_not_called()


def test_business_authorizer_receives_user_oid_and_controls_all_dossier_reads(
    business, monkeypatch,
):
    from r4t_ai import business as module

    adapter, _ = business
    authorizer = module.visible_parcels
    actors = []

    def deny(session, actor):
        actors.append(actor)
        return authorizer(session, actor).where(False)

    monkeypatch.setattr(module, "visible_parcels", deny)
    facts = Mock()
    monkeypatch.setattr(module, "get_parcel", facts)
    for key in ("DEMO-001", "absent"):
        with pytest.raises(ResourceNotVisible):
            adapter.read(ACTOR, "parcel", key)
    assert all(actor.subject == OBJECT for actor in actors)
    assert all(actor.roles == frozenset({"Support", "Tour"}) for actor in actors)
    facts.assert_not_called()


def test_missing_records_and_missing_warehouse_contract_fail_closed(business):
    adapter, _ = business
    for kind in ("parcel", "incident"):
        with pytest.raises(ResourceNotVisible):
            adapter.read(ACTOR, kind, "absent")
    # Existing seed reception grants/parcel warehouse strings are not a directory.
    with pytest.raises(ProviderUnavailable, match="directory"):
        adapter.permitted_warehouses(ACTOR)
    with pytest.raises(ProviderUnavailable, match="directory"):
        adapter.ready()


def test_unmigrated_database_is_an_error_not_an_empty_success():
    engine = engine_for(Settings(database_url="sqlite:///:memory:"))
    adapter = BusinessData(sessions_for(engine), TENANT)
    try:
        with pytest.raises(OperationalError):
            adapter.read(ACTOR, "parcel", "DEMO-001")
        with pytest.raises(OperationalError):
            adapter.ready()
    finally:
        engine.dispose()


def test_host_factory_wires_sql_delegated_policy_audit_and_disposes(business, monkeypatch):
    adapter, engine = business
    monkeypatch.setenv("R4T_API_TENANT_ID", TENANT)
    monkeypatch.setenv("R4T_API_AUDIENCE", main.AI_AUDIENCE)
    monkeypatch.setenv("R4T_PARCEL_AUTH_MODE", "entra")
    monkeypatch.setenv("R4T_REQUIRE_APIM", "false")
    monkeypatch.setattr(main, "engine_for", lambda settings: engine)
    policy = Mock()
    policy_from_env = Mock(return_value=policy)
    monkeypatch.setattr(main.FabricPolicyProvider, "from_env", policy_from_env)
    captured = {}

    def bindings(**kwargs):
        captured.update(kwargs)
        return ServiceBindings(
            Mock(), kwargs["evidence"], kwargs["warehouses"], Mock(), kwargs["ready"],
        )

    monkeypatch.setattr(main, "build_azure_services", bindings)
    dispose = Mock(wraps=engine.dispose)
    monkeypatch.setattr(engine, "dispose", dispose)
    with TestClient(main.app) as client:
        policy_from_env.assert_called_once_with()
        assert captured["policy_provider"] is policy
        assert captured["evidence"] is captured["warehouses"]
        assert captured["ready"].__self__ is captured["evidence"]
        assert captured["evidence"].read(ACTOR, "parcel", "DEMO-001") == adapter.read(
            ACTOR, "parcel", "DEMO-001",
        )
        assert main.app.state.authenticate.settings.audience == main.AI_AUDIENCE
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503
    dispose.assert_called_once()


@pytest.mark.parametrize("audience", ["", "22222222-2222-4222-8222-222222222222"])
def test_host_rejects_missing_or_business_audience_before_sql(monkeypatch, audience):
    monkeypatch.setenv("R4T_API_TENANT_ID", TENANT)
    monkeypatch.setenv("R4T_API_AUDIENCE", audience)
    engine = Mock()
    monkeypatch.setattr(main, "engine_for", engine)
    with pytest.raises(ValueError):
        main.factory()
    engine.assert_not_called()


def test_host_rejects_non_entra_business_identity_mode(monkeypatch):
    monkeypatch.setenv("R4T_API_TENANT_ID", TENANT)
    monkeypatch.setenv("R4T_API_AUDIENCE", main.AI_AUDIENCE)
    monkeypatch.setenv("R4T_PARCEL_AUTH_MODE", "demo")
    engine = Mock()
    monkeypatch.setattr(main, "engine_for", engine)
    with pytest.raises(ValueError, match="verified Entra"):
        main.factory()
    engine.assert_not_called()
