from unittest.mock import Mock

import pytest

from r4t_ai.cli import main


def test_operational_failure_is_json_and_nonzero(monkeypatch, capsys):
    monkeypatch.setattr("r4t_ai.cli.execute", Mock(return_value={
        "status": "completed", "requires_human": True,
        "guard": {"error": {"code": "decision_rate_limited"}},
    }))
    with pytest.raises(SystemExit) as error:
        main(["classify-claim", "--input", "unused.json"])
    assert error.value.code == 1
    assert "decision_rate_limited" in capsys.readouterr().out


def test_human_validation_is_not_an_operational_failure(monkeypatch, capsys):
    monkeypatch.setattr("r4t_ai.cli.execute", Mock(return_value={
        "status": "completed", "requires_human": True,
        "reasons": ["mandatory_human_replan_approval"],
    }))
    main(["classify-claim", "--input", "unused.json"])
    assert "mandatory_human_replan_approval" in capsys.readouterr().out
