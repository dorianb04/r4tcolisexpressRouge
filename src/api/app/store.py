import json
import struct
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UnicodeText,
    UniqueConstraint,
    create_engine,
    delete,
    event,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from .emissions import VehicleEnergyProfile, default_energy_profiles
from .models import PACKING_VERSION, POLICY_VERSION, DailyBudgetRequest
from .planning_models import PlanningCatalog, ReturnDeclaration, default_planning_catalog

metadata = MetaData()
lots = Table(
    "TransportSimulationLots", metadata,
    Column("id", String(64), primary_key=True),
    Column("payload", UnicodeText, nullable=False),
)
energy_profiles = Table(
    "TransportSimulationVehicleEnergyProfiles", metadata,
    Column("vehicle_id", String(64), primary_key=True),
    Column("payload", UnicodeText, nullable=False),
)
planning_catalogs = Table(
    "TransportSimulationPlanningCatalogs", metadata,
    Column("id", String(64), primary_key=True),
    Column("payload", UnicodeText, nullable=False),
)
return_declarations = Table(
    "TransportSimulationReturns", metadata,
    Column("id", String(36), primary_key=True),
    Column("owner", String(100), nullable=False, index=True),
    Column("lot_id", String(64), nullable=False),
    Column("reference", String(64), nullable=False),
    Column("payload", UnicodeText, nullable=False),
    UniqueConstraint("owner", "lot_id", "reference",
                     name="UQ_TransportSimulationReturns_Reference"),
)
plans = Table(
    "TransportSimulationPlans", metadata,
    Column("id", String(36), primary_key=True),
    Column("owner", String(100), nullable=False, index=True),
    Column("version", Integer, nullable=False),
    Column("payload", UnicodeText, nullable=False),
)
reservations = Table(
    "TransportSimulationReservations", metadata,
    Column("parcel_id", String(64), primary_key=True),
    Column("plan_id", String(36), ForeignKey(plans.c.id), nullable=False, index=True),
)
return_reservations = Table(
    "TransportSimulationReturnReservations", metadata,
    Column("return_id", String(36), ForeignKey(return_declarations.c.id), primary_key=True),
    Column("plan_id", String(36), ForeignKey(plans.c.id), nullable=False, index=True),
)
budgets = Table(
    "TransportSimulationDailyBudgets", metadata,
    Column("depot_id", String(64), primary_key=True),
    Column("service_date", Date, primary_key=True),
    Column("mode", String(16), nullable=False),
    Column("reference_cents", Integer, nullable=False),
    Column("cap_cents", Integer, nullable=False),
    Column("committed_cents", Integer, nullable=False),
    Column("opened_by", String(100), nullable=False),
    Column("opened_at", String(40), nullable=False),
    CheckConstraint("reference_cents > 0 AND cap_cents >= 0 AND committed_cents >= 0",
                    name="CK_TransportSimulationDailyBudgets_Amounts"),
    CheckConstraint("mode IN ('normal', 'sensitive')", name="CK_TransportSimulationDailyBudgets_Mode"),
)


class Conflict(Exception):
    pass


class Store:
    def __init__(self, url: str, initialize: bool = False, client_id: str | None = None):
        options = {}
        if url.startswith("sqlite"):
            options["connect_args"] = {"check_same_thread": False, "timeout": 10}
            if url.endswith(":memory:"):
                options["poolclass"] = StaticPool
        self.engine = create_engine(url, pool_pre_ping=True, **options)
        if url.startswith("mssql"):
            from azure.identity import ManagedIdentityCredential

            credential = ManagedIdentityCredential(client_id=client_id)

            @event.listens_for(self.engine, "do_connect")
            def token_connect(dialect, connection_record, args, params):
                # ODBC access tokens are length-prefixed UTF-16LE buffers.
                args[0] = args[0].replace(";Trusted_Connection=Yes", "")
                token = credential.get_token("https://database.windows.net/.default")
                encoded = token.token.encode("utf-16-le")
                params["attrs_before"] = {1256: struct.pack("<I", len(encoded)) + encoded}

            self.credential = credential
        if initialize:
            metadata.create_all(self.engine)
            self.seed_energy_profiles()
            self.seed_planning_catalog()

    def check(self):
        with self.engine.connect() as conn:
            for table in (plans, reservations, budgets, energy_profiles,
                          planning_catalogs, return_declarations, return_reservations):
                conn.execute(select(next(iter(table.c))).limit(1))

    def seed_energy_profiles(self):
        """Explicit insert-only defaults; never overwrite a configured vehicle."""
        for profile in default_energy_profiles():
            try:
                with self.engine.begin() as conn:
                    exists = conn.execute(select(energy_profiles.c.vehicle_id).where(
                        energy_profiles.c.vehicle_id == profile.vehicle_id)).first()
                    if exists is None:
                        conn.execute(insert(energy_profiles).values(
                            vehicle_id=profile.vehicle_id, payload=profile.model_dump_json()))
            except IntegrityError:
                # Another initializer may have inserted this exact key.
                if self.energy_profile(profile.vehicle_id) is None:
                    raise

    def energy_profile(self, vehicle_id: str) -> VehicleEnergyProfile | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(energy_profiles.c.payload).where(
                energy_profiles.c.vehicle_id == vehicle_id)).first()
        if row is None:
            return None
        profile = VehicleEnergyProfile.model_validate_json(row.payload)
        if profile.vehicle_id != vehicle_id:
            raise ValueError("Identifiant de profil energetique incoherent en base.")
        return profile

    def seed_planning_catalog(self):
        """Insert the existing simulation reference only; never invent fleet assets."""
        try:
            with self.engine.begin() as conn:
                exists = conn.execute(select(planning_catalogs.c.id).where(
                    planning_catalogs.c.id == "default")).first()
                if exists is None:
                    conn.execute(insert(planning_catalogs).values(
                        id="default", payload=default_planning_catalog().model_dump_json()))
        except IntegrityError:
            if self.planning_catalog() is None:
                raise

    def planning_catalog(self) -> PlanningCatalog | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(planning_catalogs.c.payload).where(
                planning_catalogs.c.id == "default")).first()
        return PlanningCatalog.model_validate_json(row.payload) if row else None

    def declare_return(self, owner: str, body: ReturnDeclaration) -> dict:
        data = {"id": str(uuid4()), "declaration": body.model_dump(mode="json"),
                "source": "operator-declared-simulation", "declared_at": self.audit(
                    "return-declared", owner)["at"], "simulation": True}
        try:
            with self.engine.begin() as conn:
                conn.execute(insert(return_declarations).values(
                    id=data["id"], owner=owner, lot_id=body.lot_id, reference=body.reference,
                    payload=json.dumps(data, ensure_ascii=False)))
        except IntegrityError as exc:
            raise Conflict("Reference de retour deja declaree pour ce lot.") from exc
        return data

    def declared_returns(self, owner: str, lot_id: str) -> list[dict]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(return_declarations.c.payload).where(
                return_declarations.c.owner == owner,
                return_declarations.c.lot_id == lot_id).order_by(return_declarations.c.id)
            ).all()
        data = [json.loads(row.payload) for row in rows]
        for item in data:
            ReturnDeclaration.model_validate(item["declaration"])
        return data

    def read_lot(self, identifier: str) -> dict | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(lots.c.payload).where(lots.c.id == identifier)).first()
        return json.loads(row.payload) if row else None

    @staticmethod
    def budget_key(depot_id: str, service_date: date):
        return (budgets.c.depot_id == depot_id, budgets.c.service_date == service_date)

    @staticmethod
    def budget_view(row) -> dict | None:
        if row is None:
            return None
        data = dict(row._mapping)
        data["service_date"] = data["service_date"].isoformat()
        data["envelope_percent"] = 25 if data["mode"] == "sensitive" else 10
        data["limit_cents"] = min(
            data["cap_cents"], data["reference_cents"] * data["envelope_percent"] // 100)
        data["remaining_cents"] = data["limit_cents"] - data["committed_cents"]
        return data

    def daily_budget(self, depot_id: str, service_date: date) -> dict | None:
        with self.engine.connect() as conn:
            return self.budget_view(conn.execute(
                select(budgets).where(*self.budget_key(depot_id, service_date))).first())

    def open_budget(self, owner: str, request: DailyBudgetRequest) -> dict:
        values = request.model_dump()
        key = self.budget_key(request.depot_id, request.service_date)
        try:
            with self.engine.begin() as conn:
                row = conn.execute(select(budgets).where(*key)).first()
                if row is not None:
                    if any(row._mapping[name] != value for name, value in values.items()):
                        raise Conflict("Enveloppe journaliere deja ouverte : reference, plafond "
                                       "et politique conserves. Aucun cumul n'est remis a zero.")
                else:
                    conn.execute(insert(budgets).values(
                        **values, committed_cents=0, opened_by=owner,
                        opened_at=datetime.now(timezone.utc).isoformat()))
                return self.budget_view(conn.execute(select(budgets).where(*key)).one())
        except IntegrityError as exc:
            raise Conflict("Enveloppe creee simultanement : rechargez la journee.") from exc

    def execution_context(self, conn, data: dict) -> dict:
        request = data["request"]
        selected = {p["id"] for p in data["result"]["placements"]}
        rows = conn.execute(select(reservations).where(
            reservations.c.parcel_id.in_(selected))).all()
        assigned = sorted(row.parcel_id for row in rows if row.plan_id == data["id"])
        conflicts = sorted(row.parcel_id for row in rows if row.plan_id != data["id"])
        return_ids = [item["id"] for item in
                      data["result"].get("automatic", {}).get("returns", [])]
        return_rows = conn.execute(select(return_reservations).where(
            return_reservations.c.return_id.in_(return_ids))).all()
        return_conflicts = sorted(row.return_id for row in return_rows
                                  if row.plan_id != data["id"])
        assigned_returns = {row.return_id for row in return_rows if row.plan_id == data["id"]}
        active = data["status"] in ("approved", "loading", "complete")
        budget = self.budget_view(conn.execute(select(budgets).where(*self.budget_key(
            request.get("depot_id", "DEPOT-SIM"),
            date.fromisoformat(request["service_date"])))).first())
        extra = request["additional_cost_cents"]
        after = (budget["committed_cents"] if active or data["status"] == "cancelled"
                 else budget["committed_cents"] + extra
                 ) if budget else None
        budget_status = "passed"
        if budget is None:
            budget_detail = ("Aucune enveloppe renseignee : approbation de simulation possible. "
                             "Les couts restent estimes, sans autorisation financiere reelle.")
        elif budget["mode"] != request["mode"]:
            budget_status = "blocked"
            budget_detail = ("Politique differente de l'enveloppe journaliere. Les comparaisons "
                             "restent possibles, pas l'execution sous une autre politique.")
        elif after > budget["limit_cents"]:
            budget_status = "blocked"
            budget_detail = ("Cumul depot/journee depasse : supplement propose inclus. "
                             "Aucun nouveau scenario ne remet le compteur a zero.")
        else:
            budget_detail = ("Cumul depot/journee controle atomiquement a la validation. "
                             "Reference, plafond et politique fixes a l'ouverture.")
        return {
            "assigned_ids": assigned, "conflicting_ids": conflicts,
            "reserved": (bool(selected) and set(assigned) == selected
                         and assigned_returns == set(return_ids)),
            "conflicting_return_ids": return_conflicts,
            "budget": budget, "projected_cents": after,
            "rule_checks": [
                {"id": "assignments", "title": "3. Un colis, un seul plan actif",
                 "status": "blocked" if conflicts or return_conflicts else "passed",
                 "detail": ("Colis deja affectes : " + ", ".join(conflicts) if conflicts else
                            "Retours deja affectes : " + ", ".join(return_conflicts)
                            if return_conflicts else
                            "Colis reserves pour ce plan." if active and assigned else
                            "Aucun conflit constate ; reservation atomique a la validation. "
                            "Un scenario seul ne reserve rien."),
                 "parcel_ids": conflicts or assigned},
                {"id": "daily-budget", "title": "4. Suivi budgetaire facultatif de simulation",
                 "status": budget_status, "detail": budget_detail, "parcel_ids": []},
            ],
        }

    def with_execution(self, conn, data: dict) -> dict:
        # Live shared state is intentionally separate from the immutable result.
        return {**data, "execution": self.execution_context(conn, data)}

    def create(self, owner: str, request: dict, result: dict, emissions: dict | None = None) -> dict:
        data = {"id": str(uuid4()), "version": 0, "status": "proposed",
                "request": request, "result": result, "loaded": [],
                "events": [self.audit("proposed", owner)]}
        if emissions is not None:
            data["emissions"] = emissions
        with self.engine.begin() as conn:
            conn.execute(insert(plans).values(
                id=data["id"], owner=owner, version=0,
                payload=json.dumps(data, ensure_ascii=False)))
            return self.with_execution(conn, data)

    def save_emissions(
        self, identifier: str, owner: str, version: int, emissions: dict,
    ) -> dict | None:
        with self.engine.begin() as conn:
            row = conn.execute(select(plans.c.payload).where(
                plans.c.id == identifier, plans.c.owner == owner)).first()
            if row is None:
                return None
            data = json.loads(row.payload)
            if data["version"] != version:
                raise Conflict("Version obsolete : rechargez le plan avant de recalculer le CO2.")
            data["version"] += 1
            data["emissions"] = emissions
            data["events"].append({
                **self.audit("emissions-estimated", owner),
                "calculation_version": emissions["calculation_version"],
                "profile_version": (emissions.get("profile") or {}).get("version"),
                "distance_method": emissions["distance_method"],
                "total_distance_km": emissions["total_distance_km"],
            })
            changed = conn.execute(update(plans).where(
                plans.c.id == identifier, plans.c.owner == owner, plans.c.version == version,
            ).values(version=data["version"], payload=json.dumps(data, ensure_ascii=False)))
            if changed.rowcount != 1:
                raise Conflict("Plan modifie simultanement : rechargez avant de recalculer le CO2.")
            return self.with_execution(conn, data)

    def save_explanation(self, identifier: str, owner: str, version: int,
                         explanation: dict) -> dict | None:
        with self.engine.begin() as conn:
            row = conn.execute(select(plans.c.payload).where(
                plans.c.id == identifier, plans.c.owner == owner)).first()
            if row is None:
                return None
            data = json.loads(row.payload)
            if data["version"] != version:
                raise Conflict("Plan modifie pendant la generation ; explication non enregistree.")
            data["explanation"] = explanation
            data["version"] += 1
            data["events"].append({
                **self.audit("planning-explained", owner),
                "model_deployment": explanation["model_deployment"],
                "provider_response_id": explanation["provider_response_id"],
                "source_plan_version": version, "advisory_only": True,
            })
            changed = conn.execute(update(plans).where(
                plans.c.id == identifier, plans.c.owner == owner, plans.c.version == version,
            ).values(version=data["version"], payload=json.dumps(data, ensure_ascii=False)))
            if changed.rowcount != 1:
                raise Conflict("Plan modifie simultanement ; explication non enregistree.")
            return self.with_execution(conn, data)

    @staticmethod
    def audit(action: str, actor: str, parcel_id: str | None = None):
        return {"action": action, "actor": actor, "parcel_id": parcel_id,
                "at": datetime.now(timezone.utc).isoformat()}

    def get(self, identifier: str, owner: str) -> dict | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(plans.c.payload).where(
                plans.c.id == identifier, plans.c.owner == owner)).first()
            return self.with_execution(conn, json.loads(row[0])) if row else None

    def mutate(self, identifier: str, owner: str, version: int,
               action: str, parcel_id: str | None = None) -> dict | None:
        try:
            return self._mutate(identifier, owner, version, action, parcel_id)
        except IntegrityError as exc:
            raise Conflict("Colis ou retour deja reserve par un autre plan : rechargez le scenario. "
                           "Aucun supplement ni chargement confirme.") from exc

    def _mutate(self, identifier: str, owner: str, version: int,
                action: str, parcel_id: str | None) -> dict | None:
        with self.engine.begin() as conn:
            row = conn.execute(select(plans.c.payload).where(
                plans.c.id == identifier, plans.c.owner == owner)).first()
            if not row:
                return None
            data = json.loads(row[0])
            if data["version"] != version:
                raise Conflict("Version obsolete : rechargez le plan.")
            if data["result"].get("packing_version") != PACKING_VERSION:
                raise Conflict("Ancien plan 2D : recalculez un plan 3D avant toute action.")
            if data["result"].get("policy_version") != POLICY_VERSION and action != "cancel":
                raise Conflict("Anciennes regles de chargement : recalculez le plan avant toute action.")
            context = self.execution_context(conn, data)
            key = self.budget_key(data["request"]["depot_id"],
                                  date.fromisoformat(data["request"]["service_date"]))
            extra = data["request"]["additional_cost_cents"]
            if action == "approve":
                if data["status"] != "proposed" or data["result"]["blockers"]:
                    raise Conflict("Plan non approuvable ; consulter les blocages.")
                failures = [r["detail"] for r in context["rule_checks"] if r["status"] != "passed"]
                if failures:
                    raise Conflict(" ".join(failures))
                # The guarded update and global parcel PK cover approvals on
                # different plans/owners/replicas, within this same transaction.
                if context["budget"] is not None:
                    charged = conn.execute(update(budgets).where(
                        *key, budgets.c.mode == data["request"]["mode"],
                        budgets.c.committed_cents + extra <= context["budget"]["limit_cents"],
                    ).values(committed_cents=budgets.c.committed_cents + extra))
                    if charged.rowcount != 1:
                        raise Conflict("Cumul depot/journee depasse lors d'une validation concurrente.")
                data["budget_charge_cents"] = extra if context["budget"] is not None else 0
                conn.execute(insert(reservations), [
                    {"parcel_id": p["id"], "plan_id": identifier}
                    for p in sorted(data["result"]["placements"], key=lambda p: p["id"])
                ])
                return_ids = [item["id"] for item in
                              data["result"].get("automatic", {}).get("returns", [])]
                if return_ids:
                    conn.execute(insert(return_reservations), [
                        {"return_id": item, "plan_id": identifier}
                        for item in sorted(return_ids)
                    ])
                data["status"] = "approved"
            elif action == "cancel":
                if data["status"] not in ("proposed", "approved") or data["loaded"]:
                    raise Conflict("Annulation interdite apres le premier chargement simule.")
                if data["status"] == "approved":
                    if not context["reserved"]:
                        raise Conflict("Reservations incoherentes : annulation non confirmee.")
                    charge = data.get("budget_charge_cents", extra)
                    if charge:
                        released = conn.execute(update(budgets).where(
                            *key, budgets.c.committed_cents >= charge,
                        ).values(committed_cents=budgets.c.committed_cents - charge))
                        if released.rowcount != 1:
                            raise Conflict("Budget incoherent : annulation non confirmee.")
                    conn.execute(delete(reservations).where(reservations.c.plan_id == identifier))
                    conn.execute(delete(return_reservations).where(
                        return_reservations.c.plan_id == identifier))
                data["status"] = "cancelled"
            elif action == "load":
                if data["status"] not in ("approved", "loading"):
                    raise Conflict("Le plan doit etre approuve avant chargement.")
                if not context["reserved"]:
                    raise Conflict("Reservations absentes : chargement non confirme.")
                order = data["result"]["load_order"]
                if len(data["loaded"]) >= len(order) or order[len(data["loaded"])] != parcel_id:
                    raise Conflict("Colis hors sequence ou deja charge.")
                data["loaded"].append(parcel_id)
                data["status"] = "complete" if len(data["loaded"]) == len(order) else "loading"
            else:
                raise Conflict("Transition inconnue.")
            data["version"] += 1
            data["events"].append(self.audit(action, owner, parcel_id))
            # A stale plan rolls back its reservations, budget and audit as well.
            changed = conn.execute(update(plans).where(
                plans.c.id == identifier, plans.c.owner == owner,
                plans.c.version == version).values(
                    version=data["version"], payload=json.dumps(data, ensure_ascii=False)))
            if changed.rowcount != 1:
                raise Conflict("Modification concurrente : rechargez le plan.")
            return self.with_execution(conn, data)
