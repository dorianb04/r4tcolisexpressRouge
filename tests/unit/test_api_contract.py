import json
import sys

import pytest

from tools import export_ai_openapi


def test_export_is_repeatable_without_mutating_the_live_routing_contract():
    original = export_ai_openapi.app.openapi()
    exported = export_ai_openapi.build_contract()
    assert exported == export_ai_openapi.build_contract()
    assert exported["components"] == original["components"]
    assert {"/ai" + path for path in exported["paths"]} == set(original["paths"])


def test_non_ai_routes_are_not_silently_exposed(monkeypatch):
    monkeypatch.setattr(
        export_ai_openapi.app, "openapi",
        lambda: {"paths": {"/ai/incidents/qualify": {}, "/healthz": {}}},
    )
    with pytest.raises(ValueError, match="Only the governed"):
        export_ai_openapi.build_contract()


def test_contract_check_fails_without_overwriting_a_stale_export(tmp_path, monkeypatch):
    destination = tmp_path / "ai.openapi.json"
    destination.write_text("stale\n", encoding="utf-8")
    monkeypatch.setattr(export_ai_openapi, "DESTINATION", destination)
    monkeypatch.setattr(sys, "argv", ["export_ai_openapi.py", "--check"])
    with pytest.raises(SystemExit) as failure:
        export_ai_openapi.main()
    assert failure.value.code == 1
    assert destination.read_text(encoding="utf-8") == "stale\n"

    monkeypatch.setattr(sys, "argv", ["export_ai_openapi.py"])
    export_ai_openapi.main()
    assert json.loads(destination.read_text(encoding="utf-8")) == export_ai_openapi.build_contract()
    monkeypatch.setattr(sys, "argv", ["export_ai_openapi.py", "--check"])
    export_ai_openapi.main()
