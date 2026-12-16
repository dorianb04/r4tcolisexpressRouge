"""Publish the control-tower snapshots into the Fabric parcel database (dbo.r4t_tour_snapshot).

Minimal path for the final demo: the engine outputs already computed under docs/demo/palantir
(real Decision-1.1 answers, fleet plans, beliefs, accounts at risk) are written as JSON payloads,
idempotently per (kind, scenario, as_of). Only the additive r4t_tour_* table is written (CON-007).

    python tools/publier_tour.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo" / "palantir"
SERVER = os.environ.get(
    "R4T_FABRIC_SQL_SERVER",
    "qzovzsba4mme5lekugg2h4vvju-yafhkf35mzmeplznvdd7tu2ffa.database.fabric.microsoft.com,1433")
DATABASE = os.environ.get("R4T_FABRIC_SQL_DB", "R4TColisExpress-45abf7f0-e176-4309-be92-2fb2b7bd6ddb")
AS_OF = "2026-12-16T08:00:00"

SNAPSHOTS = [
    ("impact", "neige-lyon", "impact-neige-lyon.json"),
    ("plan", "avant", "plan-avant.json"),
    ("plan", "si-oui", "plan-si-oui.json"),
    ("plan", "si-non", "plan-si-non.json"),
    ("croyance", "zara-360", "croyance-zara-360.json"),
    ("croyance", "sans-nouvelles", "croyance-sans-nouvelles.json"),
    ("comptes", "a-risque", "comptes-a-risque.json"),
]


def _policy() -> dict:
    policy = json.loads((ROOT / "src" / "r4t_ai" / "policy-v1.json").read_text(encoding="utf-8"))
    return {
        **policy,
        "source_effective": "src/r4t_ai/policy-v1.json",
        "note": "Repli : le registre des paramètres (Fabric App) n'a encore aucune version active.",
    }


def _parametres(plan: dict, accounts: dict) -> dict:
    retention = (plan.get("policy") or {}).get("retention")
    return {
        "a_integrer_au_registre": [
            {"cle": "retention", "valeur": retention, "source": "hypothèse HYP-F16 (r4t_fleet)"},
            {"cle": "acquisition_cost_eur", "valeur": 500.0, "source": "hypothèse HYP-B15 (r4t_belief)"},
            {"cle": "comptes_a_risque", "valeur": accounts["accounts_at_risk"], "source": accounts["source"]},
        ],
    }


def build_rows() -> list[tuple[str, str, str]]:
    rows = []
    loaded = {}
    for kind, scenario, name in SNAPSHOTS:
        loaded[name] = json.loads((DEMO / name).read_text(encoding="utf-8"))
        rows.append((kind, scenario, json.dumps(loaded[name], ensure_ascii=False, separators=(",", ":"))))
    rows.append(("politique", "active", json.dumps(_policy(), ensure_ascii=False)))
    rows.append(("parametres", "tour", json.dumps(
        _parametres(loaded["plan-avant.json"], loaded["comptes-a-risque.json"]), ensure_ascii=False)))
    return rows


def _lit(value: str) -> str:
    return "N'" + value.replace("'", "''") + "'"


def build_sql(rows) -> str:
    lines = ["SET NOCOUNT ON;", "SET XACT_ABORT ON;", "BEGIN TRANSACTION;"]
    for kind, scenario, payload in rows:
        key = f"kind = {_lit(kind)} AND scenario = {_lit(scenario)} AND as_of = '{AS_OF}'"
        lines.append(
            f"IF EXISTS (SELECT 1 FROM dbo.r4t_tour_snapshot WHERE {key})\n"
            f"  UPDATE dbo.r4t_tour_snapshot SET payload = {_lit(payload)}, created_at = SYSUTCDATETIME() WHERE {key};\n"
            f"ELSE\n"
            f"  INSERT INTO dbo.r4t_tour_snapshot (kind, scenario, as_of, payload) "
            f"VALUES ({_lit(kind)}, {_lit(scenario)}, '{AS_OF}', {_lit(payload)});")
    lines.append("COMMIT TRANSACTION;")
    lines.append("SELECT kind, scenario, as_of, LEN(payload) AS chars, created_at "
                 "FROM dbo.r4t_tour_snapshot ORDER BY kind, scenario;")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print the row summary, write nothing")
    parser.add_argument("--sqlcmd", default=os.environ.get("SQLCMD", "sqlcmd"))
    args = parser.parse_args(argv)
    rows = build_rows()
    for kind, scenario, payload in rows:
        print(f"{kind:10} {scenario:15} {len(payload):>7} chars")
    if args.dry_run:
        return 0
    script = ROOT / "tools" / "sql" / ".publier_tour.generated.sql"
    script.write_text(build_sql(rows), encoding="utf-8")
    try:
        done = subprocess.run(
            [args.sqlcmd, "-S", SERVER, "-d", DATABASE, "--authentication-method", "ActiveDirectoryAzCli",
             "-W", "-b", "-i", str(script)], check=False)
    finally:
        script.unlink(missing_ok=True)
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
