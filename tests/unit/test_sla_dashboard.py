"""Tableau de bord du SLA (tools/sla_dashboard.py) : lecture de l'extraction, distances, synthèse."""

import importlib.util
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sla_dashboard", ROOT / "tools" / "sla_dashboard.py")
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)

HEADER = "|".join(dashboard.COLUMNS)


def row(colis_id, *, dims=("30", "20", "10"), origin=("37000", "Tours"), dest=("69001", "Lyon"),
        country="France", kind="particulier", picked="2026-12-01T10:00:00",
        presented="2026-12-03T10:00:00", state="Livre"):
    values = [
        str(colis_id), "1", kind, "3", *dims, "1.0", origin[0], origin[1], "France",
        dest[0], dest[1], country, state, "2026-12-01T08:00:00", picked or "NULL",
        presented or "NULL", presented or "NULL", "0", "0", "0", "8.000",
    ]
    return "|".join(values)


def write_extract(tmp_path, rows):
    path = tmp_path / "extraction.psv"
    path.write_text("\n".join([HEADER, "-" * 20, *rows]), encoding="utf-8")
    return path


DISTANCES = {
    "road_km": {"37000|Tours>69001|Lyon": 446.6, "37000|Tours>37100|Tours": 4.0},
    "communes": {},
    "source": "test",
}


def test_read_extract_skips_header_and_dashes(tmp_path):
    rows = dashboard.read_extract(write_extract(tmp_path, [row(1), row(2)]))
    assert [r.text("colis_id") for r in rows] == ["1", "2"]


def test_small_parcel_on_road_distance_is_three_working_days_and_late_is_counted(tmp_path):
    rows = dashboard.read_extract(write_extract(tmp_path, [
        row(1, presented="2026-12-04T10:00:00"),
        row(2, presented="2026-12-07T10:00:00"),
    ]))
    report = dashboard.analyse(rows, DISTANCES, datetime(2026, 12, 14, 23, 59, 59))
    assert report["computed"] == 2 and report["distance_basis"]["route"] == 2
    assert report["statuses"]["met"] == 1 and report["statuses"]["breached"] == 1
    exposure = dashboard.summarise_exposures(report["exposures"], report["policy"])
    assert exposure["particulier"]["count"] == 1 and exposure["particulier"]["cents"] == 300


def test_unknown_pair_without_coordinates_is_not_computable_and_never_guessed(tmp_path):
    rows = dashboard.read_extract(write_extract(tmp_path, [row(1, dest=("75001", "Paris"))]))
    report = dashboard.analyse(rows, DISTANCES, datetime(2026, 12, 14, 23, 59, 59))
    assert report["computed"] == 0 and report["statuses"]["not_computable"] == 1


def test_registered_parcel_not_picked_up_for_more_than_24_hours_is_alerted(tmp_path):
    rows = dashboard.read_extract(write_extract(tmp_path, [
        row(1, picked=None, presented=None, state="Enregistre"),
    ]))
    report = dashboard.analyse(rows, DISTANCES, datetime(2026, 12, 14, 23, 59, 59))
    assert [alert.parcel_id for alert in report["unpicked"].alerts] == ["1"]
    assert "276" in dashboard.render_markdown(report)
