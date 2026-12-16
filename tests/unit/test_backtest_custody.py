"""Replay of the legacy history through the custody-gap rules (tools/backtest_custody.py)."""

import importlib.util
import sys
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "backtest_custody", Path(__file__).resolve().parents[2] / "tools" / "backtest_custody.py",
)
backtest = importlib.util.module_from_spec(SPEC)
sys.modules.setdefault(SPEC.name, backtest)
SPEC.loader.exec_module(backtest)

EXTRACTION = """colis_id|etat|horodatage|entrepot_id|camion_id|commentaire
--------|----|----------|-----------|---------|-----------
1|Enregistre|2026-12-10T08:00:00|NULL|NULL|
1|EnTransit|2026-12-10T14:00:00|1|NULL|
1|Perdu|2026-12-11T04:00:00|NULL|NULL|Colis declare perdu apres recherche
2|Enregistre|2026-12-10T08:00:00|NULL|NULL|
2|EnTransit|2026-12-10T14:00:00|2|NULL|
2|EnLivraison|2026-12-10T18:00:00|NULL|3|Premiere mise en livraison
2|Livre|2026-12-10T22:00:00|NULL|NULL|Colis livre
3|EnTransit|2026-12-09T14:00:00|1|NULL|
3|Enregistre|2026-12-09T08:00:00|NULL|NULL|
3|EnLivraison|2026-12-10T14:00:00|NULL|2|
3|Livre|2026-12-10T16:00:00|NULL|NULL|
4|Enregistre|2026-12-12T08:00:00|NULL|NULL|
4|Perdu|2026-12-12T11:00:00|NULL|NULL|
5|Enregistre|2026-12-13T08:00:00|NULL|NULL|
5|EnTransit|2026-12-14T09:00:00|4|NULL|Note | avec barre
6|Enregistre|2026-12-14T20:00:00|NULL|NULL|

(16 rows affected)
"""


@pytest.fixture
def results():
    extraction = backtest.parse(EXTRACTION, "ab" * 32)
    return extraction, backtest.build(extraction, thresholds=(6, 14))


def test_extraction_is_parsed_in_time_order_with_nulls_and_free_text_ignored():
    extraction = backtest.parse(EXTRACTION)
    assert extraction.rows == 16 and list(extraction.histories) == ["1", "2", "3", "4", "5", "6"]
    assert [event.state for event in extraction.histories["3"]][:2] == ["Enregistre", "EnTransit"]
    transit = extraction.histories["1"][1]
    assert (transit.warehouse, transit.truck) == ("1", None)
    assert [backtest.outcome(events) for events in extraction.histories.values()] == [
        "lost_in_transit", "delivered", "delivered", "lost_before_pickup", "in_progress",
        "in_progress",
    ]
    with pytest.raises(ValueError, match="En-tête"):
        backtest.parse("id|etat\n--|--\n")
    with pytest.raises(ValueError, match="Ligne 3"):
        backtest.parse(EXTRACTION.replace("2026-12-10T08:00:00", "10/12/2026", 1))


def test_transit_loss_is_flagged_eight_hours_before_its_declaration_at_six_hours(results):
    _, built = results
    retained = built["retained"]
    assert retained.hours == 6
    assert (retained.losses, retained.flagged_losses, retained.leads) == (1, 1, [8 * 3600])
    assert (retained.flagged["delivered"], retained.totals["delivered"]) == (1, 2)
    assert retained.delivered_contexts == {"after_pickup": 1}
    assert retained.open_now == 1
    late = next(row for row in built["sensitivity"] if row.hours == 14)
    assert (late.flagged_losses, late.flagged["delivered"]) == (0, 1)


def test_pre_pickup_losses_are_replayed_through_the_24_hour_rule(results):
    pickup = results[1]["pickup"]
    assert (pickup.losses, pickup.flagged_losses, dict(pickup.delays)) == (1, 0, {3: 1})
    assert (pickup.pickups, pickup.late_pickups) == (4, 1)
    assert (pickup.waiting, pickup.waiting_now) == (1, 0)


def test_report_is_aggregated_french_and_deterministic(results):
    extraction, built = results
    report = backtest.render(extraction, built)
    assert report == backtest.render(extraction, backtest.build(extraction, thresholds=(6, 14)))
    assert "| 6 h (retenu) | 1 / 1 (100,0 %) | 8 h | 1 / 2 (50,0 %) |" in report
    assert "| 14 h | 0 / 1 (0,0 %) | — |" in report
    assert "Pertes signalées avant leur déclaration : 0 / 1 (0,0 %)." in report
    assert f"`{'ab' * 32}`" in report
    assert "declare" not in report and "barre" not in report


def test_command_line_writes_the_same_file_twice_and_refuses_bad_input(tmp_path, capsys):
    events, output = tmp_path / "evenements.psv", tmp_path / "backtest.md"
    events.write_text(EXTRACTION, encoding="utf-8")
    assert backtest.main([str(events), "--output", str(output), "--thresholds", "6,14"]) == 0
    first = output.read_bytes()
    assert backtest.main([str(events), "--output", str(output), "--thresholds", "6,14"]) == 0
    assert output.read_bytes() == first and b"\r\n" not in first
    events.write_text("colis|etat\n", encoding="utf-8")
    assert backtest.main([str(events), "--output", str(output)]) == 2
    assert "Entrée illisible" in capsys.readouterr().err
