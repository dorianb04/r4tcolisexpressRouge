"""Publish the control-tower snapshots into the Fabric parcel database (dbo.r4t_tour_snapshot).

Minimal path for the final demo: the engine outputs already computed under docs/demo/palantir
(real Decision-1.1 answers, fleet plans, beliefs, accounts at risk) are written as JSON payloads,
idempotently per (kind, scenario, as_of). Only the additive r4t_tour_* table is written (CON-007).
``--live`` recomputes from live Fabric data instead (fleet plan on the SLA extraction, beliefs and
Quai questions for open handovers of dbo.r4t_transfer), as_of = now; ``--loop 120`` repeats it.

    python tools/publier_tour.py [--dry-run]
    python tools/publier_tour.py --live --loop 120
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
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


def build_sql(rows, as_of: str = AS_OF, prune: bool = False) -> str:
    lines = ["SET NOCOUNT ON;", "SET XACT_ABORT ON;", "BEGIN TRANSACTION;"]
    for kind, scenario, payload in rows:
        key = f"kind = {_lit(kind)} AND scenario = {_lit(scenario)} AND as_of = '{as_of}'"
        lines.append(
            f"IF EXISTS (SELECT 1 FROM dbo.r4t_tour_snapshot WHERE {key})\n"
            f"  UPDATE dbo.r4t_tour_snapshot SET payload = {_lit(payload)}, created_at = SYSUTCDATETIME() WHERE {key};\n"
            f"ELSE\n"
            f"  INSERT INTO dbo.r4t_tour_snapshot (kind, scenario, as_of, payload) "
            f"VALUES ({_lit(kind)}, {_lit(scenario)}, '{as_of}', {_lit(payload)});")
    if prune:
        # Own additive table only: keep the demo baseline and the last 30 minutes of live snapshots.
        lines.append(f"DELETE FROM dbo.r4t_tour_snapshot WHERE as_of > '{AS_OF}' "
                     "AND as_of < DATEADD(MINUTE, -30, SYSUTCDATETIME());")
    lines.append("COMMIT TRANSACTION;")
    lines.append("SELECT kind, scenario, as_of, LEN(payload) AS chars FROM dbo.r4t_tour_snapshot "
                 f"WHERE as_of = '{as_of}' ORDER BY kind, scenario;")
    return "\n".join(lines) + "\n"


def _sqlcmd(sqlcmd: str, *extra: str, capture: bool = False):
    command = [sqlcmd, "-S", SERVER, "-d", DATABASE, "--authentication-method", "ActiveDirectoryAzCli", *extra]
    for attempt in range(3):
        try:
            return subprocess.run(command, check=True, capture_output=capture, text=capture,
                                  encoding="utf-8" if capture else None, stdin=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            time.sleep(3)


def query_json(sqlcmd: str, select: str) -> list[dict]:
    """Read-only FOR JSON query, returned as a single value."""
    out = _sqlcmd(sqlcmd, "-h", "-1", "-W", "-y", "0", "-b", "-Q",
                  f"SET NOCOUNT ON; SELECT ({select} FOR JSON PATH) AS j", capture=True).stdout
    text = "".join(out.splitlines()).strip()
    return json.loads(text) if text and text != "NULL" else []


def _dt(value):
    from datetime import datetime
    return datetime.fromisoformat(value) if value else None


def _fleet_rows(sqlcmd: str, now) -> list[tuple[str, str, str]]:
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "tools"))
    import plan_flotte as pf

    local = ROOT / ".local" / "tour"
    local.mkdir(parents=True, exist_ok=True)
    extraction = local / "extraction.psv"
    _sqlcmd(sqlcmd, "-W", "-s", "|", "-w", "4000", "-b",
            "-i", str(ROOT / "tools" / "sql" / "extraction_sla.sql"), "-o", str(extraction))
    try:
        policy = pf.load_policy()
        geo = pf.Geography.from_files(policy=policy)
        parcels = pf.load_active_parcels(extraction, geo)
    finally:
        extraction.unlink(missing_ok=True)
    accounts = json.loads(pf.ACCOUNTS.read_text(encoding="utf-8"))["accounts_at_risk"]
    impact = pf.parse_impact_matrix(json.loads((DEMO / "impact-neige-lyon.json").read_text(encoding="utf-8")))
    vans = pf.default_fleet(policy)
    solver = pf.FleetSolver(geo, policy)
    before = solver.plan(parcels, vans, now, computed_at=now, accounts_at_risk=accounts)
    after = solver.plan(parcels, vans, now, impact=impact, previous=before, computed_at=now,
                        accounts_at_risk=accounts)
    plans = {"avant": before}
    what_if = after.get("what_if") or {}
    if what_if.get("variable"):
        for name, value in (("si-oui", 1.0), ("si-non", 0.0)):
            forced = solver.plan(parcels, vans, now, impact=impact.with_value(what_if["variable"], value),
                                 previous=before, computed_at=now, what_if=False, accounts_at_risk=accounts)
            forced["what_if"] = {**what_if, "this_branch": "if_true" if value else "if_false"}
            plans[name] = forced
        before["what_if"] = {**(before.get("what_if") or {}), "next_incident": impact.incident_id}
    return [("plan", name, json.dumps(pf.aggregate(plan, 200), ensure_ascii=False, separators=(",", ":")))
            for name, plan in plans.items()]


def _quai_rows(sqlcmd: str, now) -> list[tuple[str, str, str]]:
    from types import SimpleNamespace
    sys.path.insert(0, str(ROOT / "src"))
    from r4t_belief import believe, parcel_core_events, position_eta

    rows, questions = [], []
    transfers = query_json(sqlcmd, "SELECT t.id, t.parcel_id, t.sender, t.destination, t.tour, p.warehouse, "
                           "p.truck, p.contract_due FROM dbo.r4t_transfer t LEFT JOIN dbo.r4t_parcel p "
                           "ON p.id = t.parcel_id WHERE t.received_at IS NULL")
    for t in transfers:
        pid = t["parcel_id"].replace("'", "")
        events = [SimpleNamespace(action=e["action"], occurred_at=_dt(e["occurred_at"]),
                                  recorded_at=_dt(e.get("recorded_at")), data=json.loads(e.get("data") or "{}"))
                  for e in query_json(sqlcmd, "SELECT action, occurred_at, recorded_at, data FROM dbo.r4t_event "
                                      f"WHERE parcel_id = N'{pid}'")]
        truck = (t.get("truck") or t.get("destination") or "").replace("'", "")
        positions = [SimpleNamespace(truck=p["truck"], occurred_at=_dt(p["occurred_at"]), eta=_dt(p.get("eta")))
                     for p in query_json(sqlcmd, "SELECT TOP 20 truck, occurred_at, eta FROM dbo.r4t_position "
                                         f"WHERE truck = N'{truck}' ORDER BY occurred_at DESC")]
        parcel = SimpleNamespace(id=pid, warehouse=t.get("warehouse") or t.get("sender") or "")
        try:
            belief = believe(parcel_core_events(parcel, events, positions), now,
                             deadline=_dt(t.get("contract_due")),
                             eta=position_eta(positions[0] if positions else None)).to_dict()
        except (ValueError, TypeError) as error:
            belief = {"parcel_id": pid, "error": str(error)}
        rows.append(("croyance", f"transfert-{pid}", json.dumps(belief, ensure_ascii=False, default=str)))
        first = (belief.get("questions") or [None])[0]
        questions.append({"parcel_id": pid, "transfer_id": t["id"], "de": t["sender"], "vers": t["destination"],
                          "role": (first or {}).get("to_role") or "Quai", "question": first,
                          "source": "dbo.r4t_transfer (non reçu)"})
    rows.append(("quai", "questions", json.dumps({"as_of": now.isoformat(), "questions": questions},
                                                 ensure_ascii=False, default=str)))
    return rows


def publish(rows, sqlcmd: str, as_of: str, prune: bool) -> int:
    script = ROOT / ".local" / "tour" / "publier_tour.generated.sql"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(build_sql(rows, as_of, prune), encoding="utf-8")
    try:
        return _sqlcmd(sqlcmd, "-W", "-b", "-i", str(script)).returncode
    finally:
        script.unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print the row summary, write nothing")
    parser.add_argument("--live", action="store_true", help="recompute from live Fabric data (as_of = now)")
    parser.add_argument("--loop", type=int, default=0, help="with --live: repeat every N seconds")
    parser.add_argument("--sqlcmd", default=os.environ.get("SQLCMD", "sqlcmd"))
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.live:
        rows = build_rows()
        for kind, scenario, payload in rows:
            print(f"{kind:10} {scenario:15} {len(payload):>7} chars")
        return 0 if args.dry_run else publish(rows, args.sqlcmd, AS_OF, prune=False)
    from datetime import datetime, timezone
    while True:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        started = time.perf_counter()
        rows = []
        for step in (_quai_rows, _fleet_rows):
            try:
                rows += step(args.sqlcmd, now)
            except (subprocess.CalledProcessError, ValueError, KeyError, TypeError) as error:
                detail = (getattr(error, "stderr", None) or getattr(error, "output", None) or str(error))
                print(f"[{now:%H:%M:%S}Z] {step.__name__} en échec : {str(detail)[-300:]}",
                      file=sys.stderr, flush=True)
        if rows and not args.dry_run:
            try:
                publish(rows, args.sqlcmd, now.strftime("%Y-%m-%dT%H:%M:%S"), prune=True)
            except subprocess.CalledProcessError as error:
                print(f"[{now:%H:%M:%S}Z] publication en échec (code {error.returncode}), nouvel essai au cycle suivant",
                      file=sys.stderr, flush=True)
        print(f"[{now:%H:%M:%S}Z] {len(rows)} instantanés en {time.perf_counter() - started:.1f} s", flush=True)
        if args.loop <= 0:
            return 0
        time.sleep(max(5, args.loop - (time.perf_counter() - started)))


if __name__ == "__main__":
    sys.exit(main())
