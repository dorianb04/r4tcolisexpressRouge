import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowDownToLine, ArrowRight, Check, ClipboardList, Layers3, LoaderCircle,
  Package, Play, RotateCcw, ShieldCheck, Truck, Wifi, AlertTriangle, Leaf,
} from "lucide-react";
import {
  initialize, request, signIn, signedIn, passwordSignIn, passwordSignOut, workshopSignIn,
  type Config, type Parcel, type Robot,
  type SimulationPlan, type Vehicle, type DailyBudget, type SlaSummary, type RouteStop,
} from "./api";
import "./style.css";
import { LoadView } from "./LoadView";
import { RouteMap } from "./RouteMap";
import { CarbonPanel, carbonNumber } from "./CarbonPanel";
import { PlanningDecision, ReturnDeclaration } from "./CircularPlanning";
import { FleetResults, FleetSetup, isFleetPlan, type DeclaredTruck } from "./FleetPlanning";
import { ParcelContracts } from "./ParcelContracts";
import { ChatPanel } from "./ChatPanel";

const money = (cents: number) => new Intl.NumberFormat("fr-FR", {
  style: "currency", currency: "EUR", maximumFractionDigits: 2,
}).format(cents / 100);
const statuses = {
  proposed: "À valider", approved: "Approuvé • simulation",
  loading: "Chargement simulé", complete: "Simulation terminée",
  cancelled: "Annulé • réservations libérées",
};
const loss = (value: number | null, _ceiling?: number) => value !== null
  ? money(value) : "Non chiffrable";
const risk = (sla: SlaSummary) => sla.potential_loss_cents === null && sla.scenario_ceiling_cents === undefined
  ? `${money(sla.known_loss_cents)} chiffrés` : loss(sla.potential_loss_cents, sla.scenario_ceiling_cents);
const shortId = (id: string) => id.replace(/^COLIS-[a-f0-9]{32}-(\d{3})$/, "COLIS-$1");

function App() {
  const [fromPortal] = useState(() => new URLSearchParams(location.search).get("from") === "portal");
  const [config, setConfig] = useState<Config>();
  const [connected, setConnected] = useState(false);
  const [robots, setRobots] = useState<Robot[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [robotId, setRobotId] = useState("atlas");
  const [vehicleId, setVehicleId] = useState("van-demo");
  const [mode, setMode] = useState<"normal" | "sensitive">("sensitive");
  const [canApprove, setCanApprove] = useState(false);
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [serviceDate, setServiceDate] = useState("");
  const [nextPresentation, setNextPresentation] = useState("");
  const [planningSource, setPlanningSource] = useState<"provided" | "fictitious-calendar">("provided");
  const [routeStops, setRouteStops] = useState<RouteStop[] | null>(null);
  const [extra, setExtra] = useState("0");
  const [depotId, setDepotId] = useState("DEPOT-SIM");
  const [dailyReference, setDailyReference] = useState("200");
  const [dailyCap, setDailyCap] = useState("50");
  const [dailyBudget, setDailyBudget] = useState<DailyBudget | null>(null);
  const [budgetLoading, setBudgetLoading] = useState(false);
  const [plan, setPlan] = useState<SimulationPlan>();
  const [trucks, setTrucks] = useState<DeclaredTruck[]>([]);
  const [focus, setFocus] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"loading" | "orders" | "route" | "carbon">("loading");
  const resultRef = useRef<HTMLElement>(null);
  const budgetRef = useRef<HTMLDetailsElement>(null);
  const preparationRef = useRef<HTMLDetailsElement>(null);
  const sessionGeneration = useRef(0);

  useEffect(() => {
    initialize().then(async value => {
      setConfig(value);
      await loadWorkshop();
    }).catch(e => setError(e instanceof Error ? e.message : "Initialisation impossible."));
  }, []);

  async function loadWorkshop() {
    if (!signedIn()) return;
    const generation = sessionGeneration.current;
    const catalog = await request<{ robots: Robot[]; vehicles: Vehicle[]; can_approve: boolean }>("/api/catalog");
    if (generation !== sessionGeneration.current || !signedIn()) return;
    setRobots(catalog.robots); setVehicles(catalog.vehicles); setCanApprove(catalog.can_approve);
    // Only an opaque ID is stored in the URL; the API rechecks ownership.
    const saved = new URLSearchParams(location.search).get("plan");
    if (saved && /^[0-9a-f-]{36}$/.test(saved)) {
      const restored = await request<SimulationPlan>(`/api/plans/${saved}`);
      if (generation !== sessionGeneration.current || !signedIn()) return;
      setPlan(restored); setParcels(restored.request.parcels);
      if (isFleetPlan(restored)) setTrucks(restored.result.fleet.trucks);
      setServiceDate(restored.request.service_date);
      setRobotId(restored.request.robot_id); setVehicleId(restored.request.vehicle_id);
      setMode(restored.request.mode); setExtra(String(restored.request.additional_cost_cents / 100));
      setNextPresentation(restored.request.next_presentation_date ?? "");
      setPlanningSource(restored.request.planning_source ?? "provided");
      setRouteStops(restored.request.route_stops ?? null);
      setDepotId(restored.request.depot_id ?? "DEPOT-SIM"); setConnected(true);
    }
  }

  function clearWorkshop() {
    sessionGeneration.current += 1;
    setRobots([]); setVehicles([]); setCanApprove(false); setConnected(false);
    setParcels([]); setPlan(undefined); setFocus(undefined); setDailyBudget(null);
    setTrucks([]);
    setServiceDate(""); setNextPresentation(""); setRouteStops(null);
    setExtra("0"); setDepotId("DEPOT-SIM"); setDailyReference("200"); setDailyCap("50");
  }

  useEffect(() => {
    if (!config || !signedIn() || !serviceDate || !/^[a-zA-Z0-9_-]{1,64}$/.test(depotId)) {
      setDailyBudget(null); setBudgetLoading(false); return;
    }
    let current = true;
    setDailyBudget(null); setBudgetLoading(true);
    request<{ budget: DailyBudget | null }>(`/api/budgets/${encodeURIComponent(depotId)}/${serviceDate}`)
      .then(value => {
        if (!current) return;
        setDailyBudget(value.budget);
        if (value.budget) {
          setDailyReference(String(value.budget.reference_cents / 100));
          setDailyCap(String(value.budget.cap_cents / 100));
        }
      })
      .catch(e => { if (current) setError(e instanceof Error ? e.message : "Lecture du budget impossible."); })
      .finally(() => { if (current) setBudgetLoading(false); });
    return () => { current = false; };
  }, [config, depotId, serviceDate]);

  const legacy2d = Boolean(plan && plan.result.packing_version !== "3d-v1");
  const legacy = Boolean(plan && (legacy2d || plan.result.policy_version !== config?.policy_version));
  const locked = Boolean(plan && !legacy && plan.status !== "proposed");
  const robot = robots.find(r => r.id === robotId);
  const calculationHint = busy ? "Action en cours : patientez."
    : locked ? "Plan verrouillé : terminez ou annulez ce scénario avant d’en préparer un autre."
      : !robot ? "Chargement du catalogue : choisissez ensuite un robot préparateur."
        : !connected ? "Prochaine étape : simulez la connexion du robot préparateur."
          : !parcels.length ? "Prochaine étape : récupérez les commandes du lot de simulation."
            : "Prêt à calculer : aucun mouvement physique ni engagement de dépense.";
  const vehicle = vehicles.find(v => v.id === vehicleId);
  const selected = plan?.result.placements.find(p => p.id === focus);
  const next = plan?.result.load_order[plan.loaded.length];
  const metrics = plan?.result.metrics;
  const executionBlocked = !plan?.execution || plan.execution.rule_checks.some(r => r.status !== "passed");
  const blockers = [...new Set([...(plan?.result.blockers ?? []),
    ...(plan?.execution?.rule_checks.filter(r => r.status !== "passed").map(r => r.detail) ?? [])])];
  const placements = new Map(plan?.result.placements.map(p => [p.id, p]));
  const stops = new Map<number, string[]>();
  for (const id of plan?.result.unload_order ?? []) {
    const placement = placements.get(id);
    if (placement) stops.set(placement.stop, [...(stops.get(placement.stop) ?? []), id]);
  }

  function invalidate() {
    setPlan(undefined); setFocus(undefined); setError("");
    const params = new URLSearchParams(location.search);
    params.delete("plan");
    history.replaceState(null, "", `${location.pathname}${params.size ? `?${params}` : ""}`);
  }
  async function action(work: () => Promise<void>) {
    setBusy(true); setError("");
    try { await work(); }
    catch (e) { setError(e instanceof Error ? e.message : "Action impossible."); }
    finally { setBusy(false); }
  }
  function savePlan(value: SimulationPlan) {
    setPlan(value);
    if (value.execution) setDailyBudget(value.execution.budget);
    const params = new URLSearchParams(location.search);
    params.set("plan", value.id);
    history.replaceState(null, "", `${location.pathname}?${params}`);
  }
  function returnToPortal() {
    if (busy) return;
    if (parcels.length && !plan && !window.confirm(
      "Ce scénario n’a pas encore été calculé et ne sera pas conservé. Revenir au portail ?",
    )) return;
    history.back();
  }
  async function importOrders(distinct = false) {
    await action(async () => {
      const data = await request<{ service_date: string; parcels: Parcel[];
        next_presentation_date: string | null; planning_source: "fictitious-calendar";
        route_stops?: RouteStop[] }>(
        `/api/orders/demo${distinct ? "?distinct=true" : ""}`);
      invalidate(); setParcels(data.parcels); setServiceDate(data.service_date);
      if (preparationRef.current) preparationRef.current.open = true;
      setNextPresentation(data.next_presentation_date ?? ""); setPlanningSource(data.planning_source);
      setRouteStops(data.route_stops ?? null);
    });
  }
  function cents(value: string) {
    if (!/^\d+([.,]\d{1,2})?$/.test(value)) throw new Error("Saisissez un montant positif avec deux décimales maximum.");
    const amount = Math.round(Number(value.replace(",", ".")) * 100);
    if (!Number.isSafeInteger(amount) || amount > 1_000_000) throw new Error("Montant limité à 10 000 €.");
    return amount;
  }
  async function refreshPlan() {
    if (plan) savePlan(await request<SimulationPlan>(`/api/plans/${plan.id}`));
  }
  async function openDailyBudget() {
    await action(async () => {
      setDailyBudget(await request<DailyBudget>("/api/budgets", {
        depot_id: depotId, service_date: serviceDate, mode,
        reference_cents: cents(dailyReference), cap_cents: cents(dailyCap),
      }));
      if (plan) await refreshPlan();
    });
  }
  function showBudget() {
    if (!budgetRef.current) return;
    if (preparationRef.current) preparationRef.current.open = true;
    budgetRef.current.open = true;
    budgetRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  async function calculate() {
    await action(async () => {
      savePlan(await request<SimulationPlan>("/api/plans", {
        depot_id: depotId, robot_id: robotId, vehicle_id: vehicleId, mode, service_date: serviceDate,
        parcels, additional_cost_cents: cents(extra),
        next_presentation_date: nextPresentation || null, planning_source: planningSource,
        route_stops: routeStops,
      }));
      if (preparationRef.current) preparationRef.current.open = false;
      setTab("loading"); resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  async function calculateAutomatic(chosenMode = mode) {
    await action(async () => {
      const value = await request<SimulationPlan>("/api/plans/automatic", {
        depot_id: depotId, mode: chosenMode,
        objective_policy: "value-first-v1",
        ...(trucks.length ? { trucks } : {}),
      });
      savePlan(value); setParcels(value.request.parcels); setFocus(undefined);
      setRobotId(value.request.robot_id); setVehicleId(value.request.vehicle_id);
      setMode(value.request.mode); setServiceDate(value.request.service_date);
      setNextPresentation(value.request.next_presentation_date ?? "");
      setPlanningSource(value.request.planning_source ?? "provided");
      setRouteStops(value.request.route_stops ?? null); setExtra("0"); setConnected(true);
      if (preparationRef.current) preparationRef.current.open = false;
      setTab("loading");
      resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  function acceptPickupPlan(value: SimulationPlan) {
    savePlan(value); setParcels(value.request.parcels); setFocus(undefined);
    setRobotId(value.request.robot_id); setVehicleId(value.request.vehicle_id);
    setMode(value.request.mode); setServiceDate(value.request.service_date);
    setNextPresentation(value.request.next_presentation_date ?? "");
    setPlanningSource(value.request.planning_source ?? "provided");
    setRouteStops(value.request.route_stops ?? null); setExtra("0"); setConnected(true);
    setTab("route");
  }
  async function viewMode(chosenMode: "normal" | "sensitive") {
    if (!plan || locked || legacy || busy) return;
    await action(async () => {
      const value = await request<SimulationPlan>("/api/plans", { ...plan.request, mode: chosenMode });
      setMode(chosenMode); setFocus(undefined); setTab("loading"); savePlan(value);
    });
  }
  function chooseMode(chosenMode: "normal" | "sensitive") {
    if (busy || locked || chosenMode === mode) return;
    if (plan?.result.automatic && !legacy) { void calculateAutomatic(chosenMode); return; }
    if (plan && !legacy) { void viewMode(chosenMode); return; }
    invalidate(); setMode(chosenMode);
  }

  return <div className="app-shell"><div className="main-shell workshop">
    <header className="topbar"><span><Package size={20} /><strong>Box Radar</strong></span><div className="session-tools">
      {fromPortal && <button className="text-button" disabled={busy} onClick={returnToPortal}>← Retour au portail</button>}
      <span className="demo-pill">SIMULATION • DONNÉES FICTIVES</span>
      {config?.auth_mode === "password" && signedIn() && <button className="text-button" disabled={busy} onClick={() => action(async () => {
        try { await passwordSignOut(); } finally { clearWorkshop(); }
      })}>Se déconnecter</button>}</div></header>
    <main>
      <div className="page-heading"><div><p className="eyebrow">PRÉPARER LE PROCHAIN DÉPART</p><h1>Atelier de chargement</h1></div><Truck size={30} /></div>
      {fromPortal && <p className="field-note">Votre plan calculé est enregistré et peut être repris depuis son adresse après connexion. Les sessions restent séparées du portail ; aucun identifiant de connexion n’est transmis.</p>}
      {error && <div role="alert" className="error"><AlertTriangle size={20} /><span>{error} Une action en erreur n’est pas confirmée ; rechargez le plan avant de la répéter.</span></div>}
      {!config ? <div className="empty"><LoaderCircle className="spin" /> Connexion au service…</div>
        : !signedIn()
          ? <div className="login-card"><h2>Votre atelier est protégé</h2>
            {config.auth_mode === "password" ? <>{config.local_profile_switcher
              ? <><p>Choisissez le profil Atelier pour préparer le chargement du camion. Session partagée limitée à 15 minutes.</p>
                <button className="primary" disabled={busy} onClick={() => action(async () => {
                  clearWorkshop();
                  await workshopSignIn();
                  await loadWorkshop();
                })}><Truck size={20} />{busy ? "Connexion…" : "Entrer dans l’atelier"}</button></>
              : <p>Utilisez le compte temporaire partagé de la démonstration. Connexion limitée à 15 minutes.</p>}
              <details open={!config.local_profile_switcher}><summary>Utiliser un autre compte</summary>
              <form onSubmit={event => {
                event.preventDefault();
                const form = event.currentTarget;
                const fields = new FormData(form);
                const username = String(fields.get("username") ?? "");
                const password = String(fields.get("password") ?? "");
                form.reset();
                void action(async () => {
                  clearWorkshop();
                  await passwordSignIn(username, password);
                  await loadWorkshop();
                });
              }}>
                <label htmlFor="login-username">Identifiant</label><input id="login-username" name="username" autoComplete="username" maxLength={64} required disabled={busy} />
                <label htmlFor="login-password">Mot de passe</label><input id="login-password" name="password" type="password" autoComplete="current-password" maxLength={256} required disabled={busy} />
                <button className="primary" disabled={busy} type="submit">{busy ? "Connexion…" : "Se connecter"}</button>
              </form></details></>
              : <><p>Connectez-vous avec votre compte d’équipe.</p><button className="primary" onClick={() => action(signIn)}>Se connecter avec Microsoft</button></>}
          </div>
          : <>
            <div className="period-bar"><span>Période</span><div className="period-toggle" role="group" aria-label="Période de simulation">
              <button aria-pressed={mode === "normal"} disabled={busy || locked} onClick={() => chooseMode("normal")}>Courante</button>
              <button aria-pressed={mode === "sensitive"} disabled={busy || locked} onClick={() => chooseMode("sensitive")}>Sensible</button>
            </div>{locked && <small>Plan verrouillé : nouveau scénario requis pour changer de période.</small>}</div>
            <section className="panel automatic-start" aria-label="Planification automatique">
              <div><h2>Un départ, une proposition</h2><p>Le moteur lit le lot source, compare les robots et véhicules,
                puis calcule l’ordre routier et le chargement. Vous contrôlez la proposition.</p>
                <p className="field-note">Calcul Azure Maps sur données de simulation. Aucun départ physique ni coût complet garanti.</p></div>
              <button className="primary" disabled={busy || locked || !robots.length}
                onClick={() => void calculateAutomatic()}>{busy ? <LoaderCircle size={18} className="spin" /> : <Play size={16} />}
               {busy ? "Recherche en cours…" : trucks.length ? "Proposer les tournées" : "Proposer une tournée"}</button>
            </section>
            <FleetSetup trucks={trucks} vehicles={vehicles} disabled={busy || locked}
              onChange={value => { invalidate(); setTrucks(value); }} />
            <ReturnDeclaration disabled={busy || locked} onDeclared={() => setError("")} />
            <details ref={preparationRef} className="preparation"><summary>Mode manuel et réglages du superviseur · {robot?.name ?? "robot"} · {vehicle?.name ?? "véhicule"}</summary>
            <section className="panel compact-setup" aria-label="Préparer le scénario">
              <div><label htmlFor="robot">Robot préparateur</label><select id="robot" value={robotId} disabled={busy || locked} onChange={e => { invalidate(); setConnected(false); setRobotId(e.target.value); }}>{robots.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select>
                <p className="field-note">{robot?.max_kg ?? "—"} kg par prise · {robot?.max_side_cm ?? "—"} cm max. · {robot?.fragile ? "fragiles acceptés" : "sans fragiles"}</p>
                <button className="text-button" disabled={busy || locked || connected || !robot} onClick={() => setConnected(true)}><Wifi size={14} />{connected ? "Robot simulé connecté" : "Simuler la connexion"}</button></div>
              <div><label htmlFor="vehicle">Véhicule à préparer</label><select id="vehicle" disabled={busy || locked} value={vehicleId} onChange={e => { invalidate(); setVehicleId(e.target.value); }}>{vehicles.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select>
                <p className="field-note">{vehicle ? `${vehicle.length_cm} × ${vehicle.width_cm} × ${vehicle.height_cm} cm · ${vehicle.payload_kg} kg utiles` : "—"}</p></div>
            </section>
            <section className="orders-bar"><div className="orders-copy"><h2>{parcels.length ? `${parcels.length} commandes dans votre atelier` : "Récupérez les commandes pour commencer."}</h2>
              {serviceDate && <p>Départ : {serviceDate} · Prochaine présentation du planning : <strong>{nextPresentation || "inconnue"}</strong></p>}
              <p>{config.orders_source === "fabric" ? "Lot de simulation conservé dans Fabric" : "Lot de simulation généré"} · indépendant du dossier sélectionné dans le portail.</p>
              {parcels.length > 0 && <p>{planningSource === "fictitious-calendar" ? "Calendrier fourni" : "Planning fourni"} · ordre des arrêts fourni, trajet non optimisé.</p>}</div>
              <div className="order-actions"><button className="secondary" disabled={busy || locked} onClick={() => importOrders()}><ArrowDownToLine size={16} />{parcels.length ? "Recharger le lot" : "Récupérer les commandes"}</button>{parcels.length > 0 && <button className="text-button" disabled={busy || locked} onClick={() => importOrders(true)}>Nouveau lot distinct</button>}</div>
            </section>
            {canApprove && <details ref={budgetRef} className="panel daily-budget" aria-label="Enveloppe journalière du dépôt">
              <summary>Réglages du superviseur · {dailyBudget ? `${money(dailyBudget.remaining_cents)} disponibles sur la journée` : "budget de la journée à ouvrir pour valider"}</summary>
              <div className="daily-fields">
                <div><label htmlFor="depot">Dépôt simulé</label><input id="depot" value={depotId} maxLength={64} disabled={busy || locked} onChange={e => { invalidate(); setDepotId(e.target.value); }} /></div>
                <div><label htmlFor="extra">Surcoût simulé de la solution (€)</label><input id="extra" inputMode="decimal" value={extra} disabled={busy || locked} onChange={e => { invalidate(); setExtra(e.target.value); }} /></div>
                <div><label htmlFor="daily-reference">Référence de la journée (€)</label><input id="daily-reference" inputMode="decimal" value={dailyReference} disabled={busy || locked || !!dailyBudget} onChange={e => setDailyReference(e.target.value)} /></div>
                <div><label htmlFor="daily-cap">Plafond partagé de la journée (€)</label><input id="daily-cap" inputMode="decimal" value={dailyCap} disabled={busy || locked || !!dailyBudget} onChange={e => setDailyCap(e.target.value)} /></div>
              </div>
              {dailyBudget ? <p>Enveloppe ouverte en <strong>{dailyBudget.mode === "sensitive" ? "période sensible" : "période courante"}</strong> : min({money(dailyBudget.cap_cents)}, {dailyBudget.envelope_percent} % de {money(dailyBudget.reference_cents)}) = <strong>{money(dailyBudget.limit_cents)}</strong>. Réservé : {money(dailyBudget.committed_cents)}.</p>
                : <button className="secondary" disabled={busy || budgetLoading || !serviceDate || !/^[a-zA-Z0-9_-]{1,64}$/.test(depotId)} onClick={openDailyBudget}>{budgetLoading ? "Lecture de la journée…" : "Ouvrir l’enveloppe simulée de la journée"}</button>}
              <p className="field-note">Une seule enveloppe cumulée par dépôt et jour, fixée à l’ouverture : +10 % en période courante, +25 % en période sensible. Le surcoût s’ajoute au coût du véhicule ({vehicle ? money(vehicle.reference_cost_cents) : "—"}), consomme cette enveloppe à l’approbation et ne réserve aucun renfort réel. Aucun plafond supplémentaire par scénario, aucune dépense réelle.</p>
            </details>}
            <div className="calculate-row"><span id="calculation-hint" role="status">{calculationHint}</span><button className="primary" aria-describedby="calculation-hint" disabled={busy || !robot || !connected || !parcels.length || locked} onClick={calculate}>{busy ? <LoaderCircle size={18} className="spin" /> : <Play size={16} />} Calculer le chargement <ArrowRight size={17} /></button></div>
            </details>

            <section className="results" ref={resultRef} aria-label="Résultat du chargement">
              {plan && <ParcelContracts plan={plan} />}
              {isFleetPlan(plan) ? <FleetResults key={plan.id} plan={plan} config={config} busy={busy}
                canApprove={canApprove} onAction={action} onSave={savePlan}
                onBudget={showBudget} onNew={invalidate} onPickupPlan={acceptPickupPlan} /> : <>
              <div className="result-heading"><h2>Le plan proposé</h2>{plan && <span className="tag connected">{statuses[plan.status]}</span>}</div>
              {plan && <p className="field-note planning-note">{planningSource === "fictitious-calendar" ? "Calendrier fourni" : "Planning fourni"} · départ {serviceDate} · prochain passage {nextPresentation || "inconnu"} · {plan.result.automatic ? "ordre routier proposé par OR-Tools, vérifié en 3D" : "trajet non optimisé"}.</p>}
              {plan && <PlanningDecision plan={plan} busy={busy}
                explanationEnabled={config?.generative_explanation_enabled === true}
                onExplain={() => action(async () => savePlan(await request<SimulationPlan>(
                  `/api/plans/${plan.id}/explanation`, { version: plan.version })))} />}
              {plan && <button className="carbon-impact" onClick={() => setTab("carbon")} aria-label="Voir le détail de l’impact carbone">
                <Leaf size={23} /><span><span>Impact carbone estimé · {plan.result.vehicle.name}</span>
                  <strong>{plan.emissions?.status === "estimated"
                    ? `${carbonNumber(plan.emissions.emissions_kgco2e)} kgCO₂e` : "À compléter"}</strong>
                  <small>{plan.emissions?.status === "estimated"
                    ? `${carbonNumber(plan.emissions.total_distance_km)} km · retour compris · ${plan.emissions.selected_count}/${plan.emissions.demand_count} colis couverts · hypothèses de simulation`
                    : plan.emissions?.reason ?? "Ouvrir CO₂ pour calculer l’estimation de ce plan"}</small></span>
              </button>}
              <div className="tabs" role="group" aria-label="Vue du résultat">
                <button aria-pressed={tab === "loading"} className={tab === "loading" ? "tab active-tab" : "tab"} onClick={() => setTab("loading")}><Layers3 size={16} /> Chargement</button>
                <button aria-pressed={tab === "route"} className={tab === "route" ? "tab active-tab" : "tab"} onClick={() => setTab("route")}>Trajet</button>
                <button aria-pressed={tab === "carbon"} className={tab === "carbon" ? "tab active-tab" : "tab"} onClick={() => setTab("carbon")}><Leaf size={16} /> CO₂</button>
                <button aria-pressed={tab === "orders"} className={tab === "orders" ? "tab active-tab" : "tab"} onClick={() => setTab("orders")}><ClipboardList size={16} /> Commandes <span>{parcels.length}</span></button>
              </div>
              {tab === "carbon" ? plan ? <CarbonPanel key={`${plan.id}:${plan.emissions?.calculated_at ?? ""}`} plan={plan} busy={busy} onEstimate={distance => action(async () => {
                savePlan(await request<SimulationPlan>(`/api/plans/${plan.id}/emissions`, {
                  version: plan.version, total_distance_km: distance,
                }));
              })} /> : <div className="empty"><p>Calculez un chargement pour estimer l’impact du véhicule choisi.</p></div>
                : tab === "route" ? plan ? <RouteMap key={plan.id} plan={plan} config={config} onPickupPlan={acceptPickupPlan} /> : <div className="empty"><p>Calculez un chargement pour retrouver ses clients sur la carte.</p></div>
                : tab === "orders" ? <div className="panel table-wrap"><table><caption>Lot à préparer</caption><thead><tr><th>Colis</th><th>Gabarit (cm)</th><th>Poids</th><th>Échéance</th><th>Charge au-dessus</th><th>Vigilance</th></tr></thead><tbody>{parcels.map(p => <tr key={p.id}><td>{p.id}</td><td>{p.length_cm} × {p.width_cm} × {p.height_cm}</td><td>{p.weight_kg} kg</td><td>{p.due}</td><td>{p.stackable ? `${p.max_supported_load_kg} kg max.` : "Interdite"}</td><td>{p.damage_hold ? "Contrôle avarie" : !p.available ? "Indisponible" : p.reports ? `${p.reports} reports` : p.fragile ? "Fragile" : "Standard"}</td></tr>)}</tbody></table></div>
                : !plan ? <div className="empty result-empty"><Truck size={44} /><h3>Votre tournée et son chargement apparaîtront ici.</h3><p>Choisissez « Proposer une tournée ». Le choix robot/véhicule est automatique ; le mode manuel reste disponible.</p></div>
                  : <>
                    {legacy && <div className="blockers"><h3>{legacy2d ? "Ancien plan 2D — recalcul nécessaire" : "Nouvelles règles de chargement — recalcul nécessaire"}</h3><p>Résultats archivés, non réinterprétés avec les nouvelles règles. Approbation et chargement interdits.</p><button className="secondary" disabled={busy} onClick={() => importOrders()}>Récupérer un nouveau lot 3D</button></div>}
                    {!legacy && blockers.length > 0 && <div className="blockers"><h3><AlertTriangle size={18} /> Arbitrage nécessaire</h3><ul>{blockers.map(reason => <li key={reason}>{reason}</li>)}</ul>
                      {executionBlocked && plan.execution?.budget && <p className="budget-ledger">Suppléments de la journée : {money(plan.execution.budget.committed_cents)} réservés · {money(plan.execution.projected_cents ?? 0)} après ce scénario · plafond {money(plan.execution.budget.limit_cents)}.</p>}
                      {!dailyBudget && canApprove && <button className="secondary" onClick={showBudget}>Configurer l’enveloppe journalière</button>}<button className="text-button" disabled={busy} onClick={() => action(refreshPlan)}>Revérifier les blocages</button></div>}
                    <div className="metrics"><Metric label="Colis retenus" value={`${metrics?.selected} / ${parcels.length}`} /><Metric label="Remplissage en volume" value={legacy ? "Non calculé" : `${metrics?.volume_percent} %`} /><Metric label="Marge avant SLA" value={money(metrics?.margin_cents ?? 0)} /><Metric label="Perte potentielle SLA" value={plan.result.sla ? risk(plan.result.sla) : "Non calculé"} detail={plan.result.sla?.potential_loss_cents === null ? plan.result.sla.scenario_ceiling_cents !== undefined ? `Plafond prudent · dont ${money(plan.result.sla.known_loss_cents)} calculés` : "Montant partiel · ancien calcul à actualiser" : undefined} /></div>
                    {!legacy && <div className="result-grid">
                      <div className="panel load-map"><LoadView key={plan.id} vehicle={plan.result.vehicle} placements={plan.result.placements} loaded={plan.loaded} selected={focus} onSelect={setFocus} returnBay={plan.result.automatic?.return_bay ?? undefined} />
                        {selected && <div className="placement-detail" data-testid="parcel-detail"><strong>{selected.id} • P{selected.priority} • Arrêt {selected.stop}</strong><span>{selected.priority_reason}</span><span>{selected.length} × {selected.width} × {selected.height} cm • {selected.weight_kg} kg</span><span>Position x / y / z : {selected.x} / {selected.y} / {selected.z} cm</span><span>{selected.z === 0 ? "Au sol" : `Support : ${selected.supports.map(shortId).join(", ")}`} · Charge au-dessus : {selected.supported_load_kg} / {selected.max_supported_load_kg} kg{selected.fragile ? " • Fragile" : ""}</span></div>}
                      </div>
                      <section className="panel unload-panel" aria-label="Déchargement dans l’ordre des clients"><h3>Déchargement dans l’ordre des clients</h3><p className="field-note">Extraction par l’arrière, sans déplacer les colis du client suivant.</p><ol className="stop-list">{[...stops].map(([stop, ids]) => <li key={stop}><h4>Client / arrêt {stop}</h4><div>{ids.map(id => <button key={id} title={id} aria-label={`Arrêt ${stop} · ${id}`} className={focus === id ? "parcel-chip focused" : "parcel-chip"} onClick={() => setFocus(id)}>{shortId(id)}</button>)}</div></li>)}</ol></section>
                    </div>}
                    <div className="execution-bar"><div><strong>{plan.status === "cancelled" ? "Plan annulé : colis et supplément libérés." : plan.status === "complete" ? "Tous les colis prévus sont chargés." : next ? `Prochain colis : ${shortId(next)}` : "Plan sans colis"}</strong><p>{plan.loaded.length} / {plan.result.load_order.length} chargements confirmés · coût simulé {money(metrics?.cost_cents ?? 0)}</p></div>
                      {plan.status === "proposed" ? <button className="primary" disabled={busy || legacy || !!plan.result.blockers.length || executionBlocked || !canApprove} onClick={() => action(async () => savePlan(await request<SimulationPlan>(`/api/plans/${plan.id}/approve`, { version: plan.version })))}><ShieldCheck size={17} /> Approuver la simulation</button>
                        : !["complete", "cancelled"].includes(plan.status) ? <button className="primary" disabled={busy || legacy || !next} onClick={() => action(async () => savePlan(await request<SimulationPlan>(`/api/plans/${plan.id}/load`, { version: plan.version, parcel_id: next })))}><Package size={17} /> Simuler le chargement</button> : <span className="tag connected"><Check size={15} /> {plan.status === "cancelled" ? "Annulé" : "Terminé"}</span>}
                    </div>
                    {["proposed", "approved"].includes(plan.status) && plan.loaded.length === 0 && <button className="text-button" disabled={busy || !canApprove || legacy2d} onClick={() => action(async () => savePlan(await request<SimulationPlan>(`/api/plans/${plan.id}/cancel`, { version: plan.version })))}>Annuler ce plan et libérer ses réservations</button>}
                    <details className="panel sla-panel" aria-label="Exposition SLA"><summary>Comprendre la perte potentielle SLA</summary>
                      {plan.result.sla ? <><p className="sla-total"><strong>{risk(plan.result.sla)}</strong> · {plan.result.sla.at_risk} colis potentiellement en retard</p><p>Retenus : <strong>{loss(plan.result.sla.selected_loss_cents, plan.result.sla.selected_ceiling_cents)}</strong> · Non retenus : <strong>{loss(plan.result.sla.deferred_loss_cents, plan.result.sla.deferred_ceiling_cents)}</strong>.</p>
                        {plan.result.sla.potential_loss_cents === null && <p>{plan.result.sla.scenario_ceiling_cents !== undefined ? "Plafond prudent du scénario : remboursements calculés + remboursement maximal des colis encore incertains." : "Ancien calcul : seule la part chiffrée est affichée, pas un total complet."} Part calculée : {money(plan.result.sla.known_loss_cents)} · {plan.result.sla.unknown_delivery ?? 0} date(s) inconnue(s) · {plan.result.sla.unpriced} taux manquant(s). Aucune date de livraison n’est inventée.</p>}
                        <p>{plan.result.sla.version === "conditional-indemnity-v1" ? `Ancien calcul archivé : report fixe de ${plan.result.sla.deferral_days} jours. Non appliqué aux nouveaux plans.` : `Dates du planning : retenus au ${plan.request.service_date} ; colis admissibles non retenus au ${plan.request.next_presentation_date ?? "jour inconnu"}. Un colis indisponible, en avarie ou incompatible n’a pas de date présumée.`}</p>
                        <p className="field-note">Prix du transport × taux déclaré (25 / 50 / 75 / 100 %), arrondi au centime, demi-centime vers le haut. Date inconnue : plafond au taux fourni. Taux inconnu : plafond à 100 %, maximum du barème de simulation, sans attribuer ce taux au client. Ce plafond suppose les dates du planning pour les autres colis ; il ne couvre pas tous les aléas futurs. Exposition conditionnelle sous réserve d’une réclamation recevable et d’absence d’exclusion ; pas une indemnité due, un paiement ou une perte attendue. La marge reste avant SLA. Validation humaine requise par DEC-002 au-delà de 20 €.</p>
                        <div className="table-wrap"><table><caption>Exposition conditionnelle du lot</caption><thead><tr><th>Colis</th><th>Décision</th><th>Échéance</th><th>Présentation du planning</th><th>Retard</th><th>Prix transport</th><th>Taux</th><th>Exposition / plafond</th></tr></thead><tbody>{plan.result.sla.rows.map(row => <tr key={row.id}><td>{row.id}</td><td>{row.selected ? "Retenu" : "Non retenu"}</td><td>{row.due}</td><td>{row.assumed_delivery ?? "Inconnue"}</td><td>{row.late_days === null ? "Inconnu" : `${row.late_days} j`}</td><td>{money(row.transport_price_cents)}</td><td>{row.rate_percent === null ? `Non fourni${row.ceiling_rate_percent !== undefined ? ` · plafond ${row.ceiling_rate_percent} %` : ""}` : `${row.rate_percent} %`}</td><td>{loss(row.loss_cents, row.ceiling_cents)}</td></tr>)}</tbody></table></div>{!plan.result.sla.rows.length && <p>Aucun retard sous ces hypothèses.</p>}</> : <p>SLA non calculé sur ce plan archivé. Absence de calcul ne signifie pas zéro risque.</p>}
                    </details>
                    {!legacy && <details className="panel sequence"><summary>Séquence de chargement</summary><p className="field-note">Supports avant colis supérieurs, fond avant portes. Trajectoires non certifiées.</p><ol>{plan.result.load_order.map((id, i) => <li key={id}><button className={focus === id ? "sequence-item focused" : "sequence-item"} onClick={() => setFocus(id)}><span className={plan.loaded.includes(id) ? "order-index done" : "order-index"}>{plan.loaded.includes(id) ? <Check size={13} /> : i + 1}</span><strong>{id}</strong><span>{plan.loaded.includes(id) ? "Chargé" : id === next ? "Suivant" : "En attente"}</span></button></li>)}</ol></details>}
                    {plan.result.excluded.length > 0 && <details className="panel excluded"><summary>{plan.result.excluded.length} colis non retenus · motifs</summary><ul>{plan.result.excluded.map(p => <li key={p.id}><strong>{p.id} · P{p.priority}</strong><span>{p.reason} · {p.priority_reason}{p.arbitration ? " • Arbitrage obligatoire" : ""}</span></li>)}</ul></details>}
                    <details className="panel limits"><summary>Sources, limites et journal de preuve</summary>
                      {plan.request.planning_source === "fictitious-calendar" && <p>Calendrier du dépôt : tournées de suivi lundi, mercredi, vendredi ; fermé les 25 décembre et 1er janvier. Ce calendrier fournit une prochaine opportunité, pas une tournée routière faisable ni une remise garantie. En réel, le planificateur amont devra fournir les dates par colis selon trajet, créneaux, camion et ressources.</p>}
                      <p>Volume : {metrics?.loaded_volume_m3?.toLocaleString("fr-FR")} / {metrics?.vehicle_volume_m3?.toLocaleString("fr-FR")} m³ · charge : {metrics?.weight_kg} kg · {metrics?.stacked} colis en hauteur.</p><ul>{plan.result.limitations.map(item => <li key={item}>{item}</li>)}</ul><p>Politique : {plan.result.policy_version} · Plan : {plan.id} · Optimum global non garanti.</p><ol>{plan.events.map((event, i) => <li key={i}>{new Date(event.at).toLocaleTimeString("fr-FR")} — {event.action}{event.parcel_id ? ` • ${event.parcel_id}` : ""}</li>)}</ol>
                    </details>
                    {plan.execution?.reserved && <p className="field-note">Un nouveau scénario ne libère rien. Annulation avant le premier chargement uniquement ; ensuite l’affectation du colis reste conservée.</p>}
                    {!canApprove && <p className="field-note">Le rôle Simulation.Supervisor est nécessaire pour approuver.</p>}
                    <button className="text-button" disabled={busy} onClick={invalidate}><RotateCcw size={15} /> Nouveau scénario — conserver celui-ci dans son lien</button>
                  </>}
              </>}
            </section>
          </>}
      <footer className="page-footer"><span><ShieldCheck size={14} /> Simulation uniquement · validation humaine · aucun robot physique connecté</span></footer>
    </main>
    {config?.auth_mode === "password" && signedIn() && <ChatPanel plan={plan} onPickupPlan={acceptPickupPlan} />}
  </div></div>;
}

function Metric({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
