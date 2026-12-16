"""Generate replayable, insert-only T-SQL for explicitly synthetic loading data."""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))

from app.fixtures import simulation_lot  # noqa: E402
from app.models import PlanRequest  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--service-date", required=True, type=date.fromisoformat)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    lot = simulation_lot(args.service_date)
    lot["data_source"] = "fabric-simulation"
    # Apply the same domain validation as imported orders before generating SQL.
    PlanRequest(robot_id="atlas", vehicle_id="van-demo", mode="sensitive", **{
        key: lot[key] for key in
        ("service_date", "parcels", "next_presentation_date", "planning_source", "route_stops")
    })
    identifier = f"PARIS-{args.service_date:%Y%m%d}-V1"
    payload = json.dumps(lot, ensure_ascii=True, separators=(",", ":")).replace("'", "''")
    schema = (Path(__file__).resolve().parents[1] / "src" / "api" / "schema.sql").read_text()
    script = "SET XACT_ABORT ON;\nBEGIN TRANSACTION;\n" + schema + f"""
DECLARE @payload nvarchar(max) = N'{payload}';
IF EXISTS (SELECT 1 FROM dbo.TransportSimulationLots WITH (UPDLOCK, HOLDLOCK)
           WHERE id = '{identifier}')
BEGIN
    IF EXISTS (SELECT 1 FROM dbo.TransportSimulationLots WHERE id = '{identifier}'
               AND HASHBYTES('SHA2_256', payload) <> HASHBYTES('SHA2_256', @payload))
        THROW 51000, 'Existing simulation lot differs: use a new version, never overwrite.', 1;
END
ELSE
    INSERT INTO dbo.TransportSimulationLots(id, payload) VALUES ('{identifier}', @payload);
COMMIT TRANSACTION;
SELECT id, JSON_VALUE(payload, '$.service_date') AS service_date,
       (SELECT COUNT(*) FROM OPENJSON(payload, '$.parcels')) AS parcel_count,
       (SELECT COUNT(*) FROM OPENJSON(payload, '$.route_stops')) AS stop_count
FROM dbo.TransportSimulationLots WHERE id = '{identifier}';
"""
    args.output.write_text(script, encoding="utf-8")
    print(f"Prepared synthetic lot {identifier}; no SQL executed.")


if __name__ == "__main__":
    main()
