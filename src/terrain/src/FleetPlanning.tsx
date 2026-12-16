import { useState } from "react";
import { type Config, type SimulationPlan, type Vehicle, request } from "./api";
import { LoadView } from "./LoadView";
import { RouteMap } from "./RouteMap";
import { carbonNumber } from "./CarbonPanel";
import { ParcelBusinessDetails } from "./ClientScores";
import "./FleetPlanning.css";

export interface DeclaredTruck { id: string; vehicle_profile_id: string }
interface FleetTrip {
  truck_id: string; selected_ids: string[];
  request: SimulationPlan["request"]; result: SimulationPlan["result"];
  emissions: NonNullable<SimulationPlan["emissions"]>;
}
interface FleetProposal {
  routes: FleetTrip[]; trucks: DeclaredTruck[]; unused_truck_ids: string[];
  search_truncated: boolean; limitations: string[];
}
type FleetPlan = SimulationPlan & { result: SimulationPlan["result"] & { fleet: FleetProposal } };
export function isFleetPlan(plan: SimulationPlan | undefined): plan is FleetPlan {
  return !!plan && "fleet" in plan.result && typeof plan.result.fleet === "object"
    && plan.result.fleet !== null && "routes" in plan.result.fleet
    && Array.isArray(plan.result.fleet.routes);
}
const money = (value: number) => new Intl.NumberFormat("fr-FR", {
  style: "currency", currency: "EUR",
}).format(value / 100);

export function FleetSetup({ trucks, vehicles, disabled, onChange }: {
  trucks: DeclaredTruck[]; vehicles: Vehicle[]; disabled: boolean;
  onChange: (value: DeclaredTruck[]) => void;
}) {
  return <details className="panel" open={trucks.length > 0}>
    <summary>Plusieurs camions · {trucks.length} unité(s) déclarée(s)</summary>
    <p>Déclarez les unités à préparer et leur profil de simulation. Un profil peut servir
      à plusieurs camions distincts ; ce n’est pas un inventaire réel ni une disponibilité vérifiée.</p>
    <fieldset disabled={disabled} className="fleet-fields">
      <legend>Camions de cette proposition</legend>
      {trucks.map((truck, index) => <div className="fleet-unit" key={index}>
        <label>Identifiant camion {index + 1}<input value={truck.id} maxLength={64}
          pattern="[a-zA-Z0-9_-]{1,64}" required onChange={event => onChange(
            trucks.map((item, i) => i === index ? { ...item, id: event.target.value } : item))} /></label>
        <label>Profil du camion {index + 1}<select value={truck.vehicle_profile_id}
          onChange={event => onChange(trucks.map((item, i) => i === index
            ? { ...item, vehicle_profile_id: event.target.value } : item))}>
          {vehicles.map(vehicle => <option key={vehicle.id} value={vehicle.id}>{vehicle.name}</option>)}
        </select></label>
        <button className="text-button" onClick={() => onChange(trucks.filter((_, i) => i !== index))}
          aria-label={`Retirer le camion ${index + 1}`}>Retirer</button>
      </div>)}
      <button className="secondary" disabled={!vehicles.length || trucks.length >= 22}
        onClick={() => {
          let index = 1;
          while (trucks.some(truck => truck.id === `CAMION-${index}`)) index += 1;
          onChange([...trucks, { id: `CAMION-${index}`, vehicle_profile_id: vehicles[0].id }]);
        }}>Ajouter un camion</button>
    </fieldset>
    <p className="field-note">22 unités maximum. Aucun camion n’est ajouté en base.
      La déclaration sera conservée avec la proposition.</p>
  </details>;
}

export function FleetResults({ plan, config, busy, canApprove, onAction, onSave, onBudget, onNew, onPickupPlan }: {
  plan: FleetPlan; config: Config; busy: boolean; canApprove: boolean;
  onAction: (work: () => Promise<void>) => Promise<void>;
  onSave: (plan: SimulationPlan) => void; onBudget: () => void; onNew: () => void;
  onPickupPlan: (plan: SimulationPlan) => void;
}) {
  const [selectedId, setSelectedId] = useState(plan.result.fleet.routes[0].truck_id);
  const [tab, setTab] = useState<"loading" | "route">("loading");
  const [focus, setFocus] = useState<string>();
  const fleet: FleetProposal = plan.result.fleet;
  const trip = fleet.routes.find(item => item.truck_id === selectedId) ?? fleet.routes[0];
  const next = plan.result.load_order[plan.loaded.length];
  const nextTrip = fleet.routes.find(item => item.selected_ids.includes(next));
  const executionBlockers = plan.execution?.rule_checks.filter(item => item.status !== "passed") ?? [];
  const blocked = plan.result.blockers.length > 0 || !plan.execution || executionBlockers.length > 0;
  async function change(action: string) {
    await onAction(async () => onSave(await request<SimulationPlan>(`/api/plans/${plan.id}/${action}`,
      { version: plan.version, ...(action === "load" ? { parcel_id: next } : {}) })));
  }
  return <div aria-label="Proposition multi-camions">
    <h2>{fleet.routes.length} tournée(s) proposée(s) · {fleet.trucks.length} camion(s) déclaré(s)</h2>
    <div className="metrics">
      <div className="metric"><span>Colis affectés une seule fois</span>
        <strong>{plan.result.metrics.selected} / {plan.request.parcels.length}</strong></div>
      <div className="metric"><span>Marge avant SLA · flotte</span>
        <strong>{money(plan.result.metrics.margin_cents)}</strong></div>
      <div className="metric"><span>CO₂ · flotte</span><strong>
        {plan.emissions?.status === "estimated"
          ? `${carbonNumber(plan.emissions.emissions_kgco2e)} kgCO₂e` : "À compléter"}</strong></div>
    </div>
    <p>Priorités métier : {plan.result.automatic?.objective}. Le volume et le poids sont des
      contraintes ; ils ne constituent pas une note de valeur client.</p>
    <div className="fleet-nav" role="group" aria-label="Camions affectés">
      {fleet.routes.map(item => <button key={item.truck_id} className="secondary"
        aria-pressed={trip.truck_id === item.truck_id}
        onClick={() => { setSelectedId(item.truck_id); setFocus(undefined); }}>
        {item.truck_id} · {item.selected_ids.length} colis
      </button>)}
    </div>
    {fleet.unused_truck_ids.length > 0 && <p>Sans tournée retenue dans cette recherche :
      {" "}{fleet.unused_truck_ids.join(", ")}.</p>}
    <section className="panel" aria-label={`Tournée ${trip.truck_id}`}>
      <h3>{trip.truck_id} · {trip.result.vehicle.name}</h3>
      <p>{trip.result.robot.name} · {trip.result.metrics.selected} colis ·
        {" "}{trip.result.metrics.weight_kg} kg · {trip.result.metrics.volume_percent} % du volume
        {" · "}{money(trip.result.metrics.margin_cents)} avant SLA
        {" · "}{trip.emissions.status === "estimated"
          ? `${carbonNumber(trip.emissions.emissions_kgco2e)} kgCO₂e` : "CO₂ non chiffrable"}</p>
      <div className="tabs" role="group" aria-label="Vue de la flotte">
        <button className="tab" aria-pressed={tab === "loading"}
          onClick={() => setTab("loading")}>Chargement du camion</button>
        <button className="tab" aria-pressed={tab === "route"}
          onClick={() => setTab("route")}>Trajets et colis du lot</button>
      </div>
      {tab === "loading" ? <>
        <LoadView key={trip.truck_id} vehicle={trip.result.vehicle}
          placements={trip.result.placements} loaded={plan.loaded.filter(id => trip.selected_ids.includes(id))}
          selected={focus} onSelect={setFocus}
          returnBay={trip.result.automatic?.return_bay ?? undefined} />
        <details><summary>Ordre de chargement · {trip.truck_id}</summary>
          <ol>{trip.result.load_order.map(id => <li key={id}>{id}
            {plan.loaded.includes(id) ? " · chargé" : ""}</li>)}</ol></details>
      </> : <RouteMap key={`${plan.id}:${trip.truck_id}`} config={config} onPickupPlan={onPickupPlan}
        plan={{ ...plan, truck_id: trip.truck_id }} />}
    </section>
    <ParcelBusinessDetails plan={plan} />
    {blocked && <div className="blockers"><h3>Arbitrage nécessaire avant approbation</h3>
      <ul>{[...plan.result.blockers, ...executionBlockers.map(item => item.detail)].map(
        reason => <li key={reason}>{reason}</li>)}</ul>
      {!plan.execution?.budget && canApprove &&
        <button className="secondary" onClick={onBudget}>Configurer l’enveloppe journalière</button>}
    </div>}
    <div className="execution-bar">
      <p>{plan.loaded.length} / {plan.result.load_order.length} chargements simulés
        {nextTrip && ` · prochain : ${nextTrip.truck_id} / ${next}`}</p>
      {plan.status === "proposed" ? <button className="primary"
        disabled={busy || blocked || !canApprove} onClick={() => void change("approve")}>
        Approuver la flotte simulée</button> : ["approved", "loading"].includes(plan.status)
        ? <button className="primary" disabled={busy || !next} onClick={() => void change("load")}>
          Simuler le prochain chargement</button> : <strong>
          {plan.status === "cancelled" ? "Proposition annulée" : "Chargement simulé terminé"}</strong>}
    </div>
    {["proposed", "approved"].includes(plan.status) && !plan.loaded.length &&
      <button className="text-button" disabled={busy || !canApprove}
        onClick={() => void change("cancel")}>Annuler la flotte et libérer les réservations</button>}
    <details className="panel"><summary>Méthode, données manquantes et limites</summary>
      <p>Recherche gloutonne bornée par gain marginal, avec rechargement 3D de chaque tournée.
        Aucun optimum global n’est garanti. {fleet.search_truncated
          ? "Budget global atteint : certaines unités ou alternatives n’ont pas été explorées." : ""}</p>
      <ul>{fleet.limitations.map(item => <li key={item}>{item}</li>)}</ul>
      <p>La probabilité de churn, la satisfaction, la météo, les perturbations et le coût complet
        ne sont pas raccordés à ce lot : ils ne deviennent ni des zéros ni des points inventés.</p>
    </details>
    <button className="text-button" disabled={busy} onClick={onNew}>Nouveau scénario</button>
  </div>;
}
