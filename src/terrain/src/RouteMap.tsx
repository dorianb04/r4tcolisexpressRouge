import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type * as Atlas from "azure-maps-control";
import { request, type Config, type DeclaredReturn, type MapRoute, type Parcel, type RouteStop, type SimulationPlan } from "./api";
import "azure-maps-control/dist/atlas.min.css";
import "./route-map-decisions.css";

const number = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 });
const sourceStop = (plan: SimulationPlan, rank: number) => rank === 0 ? 0
  : plan.result.automatic ? plan.result.automatic.source_stop_ids[String(rank)] : rank;
const atStop = (plan: SimulationPlan, stop: number) =>
  plan.request.parcels.filter(p => sourceStop(plan, p.stop) === stop);
const tracedIds = (plan: SimulationPlan) => plan.truck_id && plan.result.fleet
  ? plan.result.fleet.routes.find(route => route.truck_id === plan.truck_id)?.selected_ids ?? []
  : plan.result.placements.map(p => p.id);
interface MapReturn {
  id: string; reference: string; source_stop?: number; truck_id?: string;
  kind: "retained" | "excluded" | "unevaluated"; reason?: string;
}
function returnSummary(items: MapReturn[], stop: number) {
  const atPoint = items.filter(item => item.source_stop === stop);
  return [
    [atPoint.filter(item => item.kind === "retained").length, "collecte(s) retenue(s)"],
    [atPoint.filter(item => item.kind === "excluded").length, "retour(s) non retenu(s)"],
    [atPoint.filter(item => item.kind === "unevaluated").length, "retour(s) non évalué(s)"],
  ].filter(([count]) => count).map(([count, label]) => `${count} ${label}`).join(" · ");
}
function ReturnList({ items, truck, onStudy, studyDisabled }: {
  items: MapReturn[]; truck?: string; onStudy?: (id: string) => void; studyDisabled?: boolean;
}) {
  return <ul className="route-parcels" aria-label="Demandes de retour">{items.map(item =>
    <li key={item.id}>
      <strong>{item.reference}</strong>
      <span className={`route-decision-badge route-decision-${item.kind}`}>
        {item.kind === "retained" ? "Collecte retenue" :
          item.kind === "excluded" ? "Retour non retenu" : "Retour non évalué"}
        {item.truck_id && ` · Camion ${item.truck_id}`}
        {truck && item.truck_id && truck !== item.truck_id && " · hors parcours affiché"}
      </span>
      <p>{item.kind === "retained" ? "Collecte proposée dans ce plan, sans horaire confirmé."
        : item.kind === "excluded" ? `Motif archivé : ${item.reason}`
        : "Demande absente du snapshot : non évaluée dans ce plan. Recalcul nécessaire, aucun rejet établi."}</p>
      {onStudy && item.kind !== "retained" && <button className="secondary" disabled={studyDisabled}
        onClick={() => onStudy(item.id)}>Chercher une tournée pour {item.reference}</button>}
    </li>)}</ul>;
}
function parcelStatus(plan: SimulationPlan, id: string) {
  const decision = plan.result.decisions?.find(item => item.id === id);
  if (decision) return decision.selected ? "retained" : "excluded";
  if (plan.result.placements.some(p => p.id === id)) return "retained";
  return plan.result.excluded.some(p => p.id === id) ? "excluded" : "unknown";
}
function stopStatus(plan: SimulationPlan, stop: number, returns: MapReturn[] = []) {
  if (stop === 0) return { kind: "depot", text: "Départ et retour", otherTruck: false };
  const parcels = atStop(plan, stop);
  const retained = parcels.filter(p => parcelStatus(plan, p.id) === "retained").length;
  const excluded = parcels.filter(p => parcelStatus(plan, p.id) === "excluded").length;
  const unknown = parcels.length - retained - excluded;
  const selectedIds = new Set(tracedIds(plan));
  const onRoute = parcels.filter(p => selectedIds.has(p.id)).length;
  return { kind: retained && excluded ? "mixed" : retained ? "retained" : excluded ? "excluded" : "unknown",
    otherTruck: Boolean(plan.truck_id && retained && !onRoute),
    text: `${retained && excluded ? "Mixte · " : ""}${retained} retenu${retained > 1 ? "s" : ""} · ${excluded} écarté${excluded > 1 ? "s" : ""}${unknown ? ` · ${unknown} sans décision` : ""}${plan.truck_id && retained ? onRoute ? ` · ${onRoute} sur ce parcours` : " · autre camion, hors parcours affiché" : ""}${returnSummary(returns, stop) ? ` · ${returnSummary(returns, stop)}` : ""}` };
}
const weight = (plan: SimulationPlan, stop?: number) => number.format(
  plan.result.placements.filter(p => plan.request.parcels.some(item => item.id === p.id)
    && (stop === undefined || sourceStop(plan, p.stop) === stop))
    .reduce((sum, p) => sum + p.weight_kg, 0));

function ParcelList({ parcels, plan }: { parcels: Parcel[]; plan: SimulationPlan }) {
  const rank = new Map((plan.result.unload_order ?? []).map((id, i) => [id, i]));
  const selectedIds = new Set(tracedIds(plan));
  return <ul className="route-parcels">{[...parcels].sort((a, b) =>
    (rank.get(a.id) ?? Number.MAX_SAFE_INTEGER) - (rank.get(b.id) ?? Number.MAX_SAFE_INTEGER)).map(p => {
    const placement = plan.result.placements.find(item => item.id === p.id);
    const excluded = plan.result.excluded.find(item => item.id === p.id);
    const decision = plan.result.decisions?.find(item => item.id === p.id);
    const status = parcelStatus(plan, p.id);
    const reason = decision?.reason || excluded?.reason;
    return <li key={p.id} className={`route-parcel-${status}`}>
      <strong>{p.id}</strong>
      <span className={`route-decision-badge route-decision-${status}`}>
        {status === "retained" ? "Retenu" : status === "excluded" ? "Écarté" : "Statut non renseigné"}
        {decision?.truck_id && ` · Camion ${decision.truck_id}`}
        {plan.truck_id && status === "retained" && (selectedIds.has(p.id)
          ? " · Parcours affiché" : " · Autre camion, hors parcours affiché")}</span>
      <span>{placement?.length ?? p.length_cm} × {placement?.width ?? p.width_cm} × {placement?.height ?? p.height_cm} cm · {number.format(p.weight_kg)} kg</span>
      <span>Échéance {p.due.split("-").reverse().join("/")}{p.fragile && <em>Fragile</em>}</span>
      {reason && <p><b>Motif enregistré :</b> {reason}</p>}
      {decision ? <div className="route-business-decision">
        <p><b>Priorité calculée :</b> {number.format(decision.priority)}</p>
        {decision.facts.length > 0 && <dl>{decision.facts.map((fact, i) =>
          <div key={i}><dt>{fact.label}</dt><dd>{fact.value ?? "Non renseigné"}</dd></div>)}</dl>}
        {decision.comparison && <p><b>Comparaison enregistrée :</b> {decision.comparison}</p>}
        {decision.search_truncated && <p>Recherche limitée : cette comparaison ne prouve pas un optimum global.</p>}
      </div> : <>
        {(excluded?.priority_reason || placement?.priority_reason) && <p><b>Priorité enregistrée :</b> {excluded?.priority_reason || placement?.priority_reason}</p>}
        <p className="field-note">Comparaison détaillée non disponible sur ce plan archivé.</p>
      </>}
    </li>;
  })}</ul>;
}

function StopContents({ stop, plan, returns, onStudy, studyDisabled }: {
  stop: RouteStop; plan: SimulationPlan; returns: MapReturn[];
  onStudy?: (id: string) => void; studyDisabled?: boolean;
}) {
  const parcels = atStop(plan, stop.stop);
  const retained = parcels.filter(p => parcelStatus(plan, p.id) === "retained");
  const collections = returns.filter(item => item.source_stop === stop.stop);
  const operation = plan.result.pickup_insertion?.operations.find(item => item.source_stop === stop.stop);
  return <div className="route-stop-content">
    <span className="route-card-eyebrow">{stop.stop === 0 ? "DÉPART ET RETOUR" : `ARRÊT ${stop.stop}`}</span>
    <h4>{stop.name}</h4>
    <p className="route-coordinates">{stop.latitude.toFixed(4)}°, {stop.longitude.toFixed(4)}° · point fourni</p>
    {stop.stop === 0 ? <>
      <p><strong>{plan.request.parcels.filter(p => parcelStatus(plan, p.id) === "retained").length} colis · {weight(plan)} kg</strong></p>
      <p>{plan.result.vehicle.name} · {plan.request.service_date.split("-").reverse().join("/")}</p>
      <p>Départ du dépôt, livraisons dans l’ordre du chargement, puis retour au même point.</p>
    </> : <>
      <p><strong>{retained.length} colis retenu{retained.length > 1 ? "s" : ""} · {weight(plan, stop.stop)} kg</strong></p>
      <p className={`route-stop-status route-status-${stopStatus(plan, stop.stop).kind}`}>{stopStatus(plan, stop.stop).text}</p>
      <p className="field-note">Colis retenus dans l’ordre de déchargement du plan, puis colis écartés. Un arrêt uniquement écarté ne fait pas partie du parcours.</p>
      {operation && <p>Opérations : {operation.delivery_ids.length} livraison(s), puis
        {" "}{operation.collection_ids.length} collecte(s). Charge : {number.format(operation.load_before_kg)}
        {" → "}{number.format(operation.load_after_kg)} kg.</p>}
      {collections.length > 0 && <ReturnList items={collections} truck={plan.truck_id}
        onStudy={onStudy} studyDisabled={studyDisabled} />}
      <ParcelList parcels={parcels} plan={plan} />
    </>}
  </div>;
}

export function RouteMap({ plan, config, onPickupPlan }: {
  plan: SimulationPlan; config: Config; onPickupPlan?: (proposal: SimulationPlan) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [route, setRoute] = useState<MapRoute>();
  const routeContext = useRef(0);
  const latestRoute = useRef<MapRoute | undefined>(undefined);
  const drawRoute = useRef<((value?: MapRoute) => void) | undefined>(undefined);
  const focusStop = useRef<((stop?: RouteStop) => void) | undefined>(undefined);
  const [activeStop, setActiveStop] = useState<number>();
  const [mapView, setMapView] = useState<{
    markers: { stop: RouteStop; host: HTMLElement }[]; popup: HTMLElement;
  }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mapError, setMapError] = useState("");
  const [declaredReturns, setDeclaredReturns] = useState<DeclaredReturn[]>([]);
  const [returnsError, setReturnsError] = useState("");
  const [returnsRefresh, setReturnsRefresh] = useState(0);
  const [maxDetour, setMaxDetour] = useState("");
  const [pickupBusy, setPickupBusy] = useState(false);
  const [pickupNotice, setPickupNotice] = useState("");
  const [pickupError, setPickupError] = useState("");
  const detourValid = maxDetour.trim() !== "" && Number.isSafeInteger(Number(maxDetour))
    && Number(maxDetour) >= 0 && Number(maxDetour) <= 2_000_000;
  async function studyPickup(id: string) {
    if (!detourValid) { setPickupError("Renseignez un seuil de détour entier entre 0 et 2 000 000 mètres."); return; }
    if (!onPickupPlan) return;
    setPickupBusy(true); setPickupNotice(""); setPickupError("");
    try {
      const result = await request<
        { status: "proposed"; plan: SimulationPlan } | {
          status: "alternative-date-to-confirm" | "unavailable"; detail: string; reasons: string[];
          alternative?: { date: string; detail: string; within_declared_window: boolean } | null;
        }>(`/api/plans/${plan.id}/pickup-proposal`, {
          version: plan.version, return_id: id, max_detour_m: Number(maxDetour),
        });
      if (result.status === "proposed") onPickupPlan(result.plan);
      else setPickupNotice([result.detail, ...result.reasons,
        ...(result.alternative ? [`Date alternative à confirmer : ${result.alternative.date}. ${result.alternative.detail}${
          result.alternative.within_declared_window ? "" : " Hors période demandée : disponibilité client à confirmer."}`] : [
          "Aucune autre date de passage connue ; confirmation humaine nécessaire."])].join(" "));
    } catch (e) { setPickupError(e instanceof Error ? e.message : "Insertion non confirmée."); }
    finally { setPickupBusy(false); }
  }
  const onStudy = onPickupPlan ? (id: string) => { void studyPickup(id); } : undefined;
  const lotId = plan.result.automatic?.lot_id;
  useEffect(() => {
    let active = true;
    setDeclaredReturns([]); setReturnsError("");
    if (lotId) void request<{ lot_id: string; returns: DeclaredReturn[] }>("/api/returns")
      .then(saved => {
        if (!active) return;
        if (saved.lot_id !== lotId) {
          setReturnsError("Les demandes courantes concernent un autre lot ; aucun rapprochement ajouté au plan archivé.");
          return;
        }
        setDeclaredReturns(saved.returns);
      }).catch(e => {
        if (active) setReturnsError(e instanceof Error ? e.message : "Lecture des demandes de retour indisponible.");
      });
    return () => { active = false; };
  }, [plan.id, plan.version, lotId, returnsRefresh]);
  const automatic = plan.result.automatic;
  const archivedIds = new Set([
    ...automatic?.returns.map(item => item.id) ?? [],
    ...automatic?.excluded_returns.map(item => item.id) ?? [],
  ]);
  const returns: MapReturn[] = [
    ...automatic?.returns.map(item => ({ ...item, kind: "retained" as const })) ?? [],
    ...automatic?.excluded_returns.map(item => ({ ...item, kind: "excluded" as const,
      source_stop: declaredReturns.find(saved => saved.id === item.id)?.declaration.stop })) ?? [],
    ...declaredReturns.filter(item => !archivedIds.has(item.id)).map(item => ({
      id: item.id, reference: item.declaration.reference, source_stop: item.declaration.stop,
      kind: "unevaluated" as const,
    })),
  ];
  const selectedIds = new Set(tracedIds(plan));
  const included = new Set(plan.request.parcels.filter(p => selectedIds.has(p.id))
    .map(p => sourceStop(plan, p.stop)));
  for (const item of automatic?.returns ?? []) {
    if (!plan.truck_id || item.truck_id === plan.truck_id) included.add(item.source_stop);
  }
  const parcelStops = new Set(plan.request.parcels.map(p => sourceStop(plan, p.stop)));
  const suppliedPoints = [...(plan.result.automatic?.source_stops ?? plan.request.route_stops ?? [])];
  for (const saved of declaredReturns) {
    const point = saved.declaration.pickup_point;
    if (point && !suppliedPoints.some(existing => existing.stop === point.stop)) suppliedPoints.push(point);
  }
  const stops = suppliedPoints
    .filter(s => (s.stop === 0 || parcelStops.has(s.stop) || returns.some(item => item.source_stop === s.stop))
      && Number.isFinite(s.longitude) && Number.isFinite(s.latitude)).sort((a, b) => a.stop - b.stop);
  const unlocated = plan.request.parcels.filter(p => !stops.some(s => s.stop === sourceStop(plan, p.stop)));
  const complete = included.size > 0 && stops.some(s => s.stop === 0)
    && [...included].every(id => stops.some(s => s.stop === id));
  const mappable = stops.some(s => s.stop !== 0);
  const mapPointsKey = JSON.stringify(stops.map(s => [s.stop, s.longitude, s.latitude]));

  useEffect(() => {
    routeContext.current++;
    latestRoute.current = undefined;
    setRoute(undefined); setMapView(undefined); setActiveStop(undefined);
    setBusy(false); setError(""); setMapError("");
    if (!config.maps_client_id || !container.current || !mappable) return;
    let active = true;
    let map: Atlas.Map | undefined;
    let failed = false;
    const report = () => {
      if (active && !failed) {
        failed = true;
        setMapError("Fond Azure Maps indisponible. Vérifiez la connexion et les droits ; aucun fond de remplacement n’est présenté comme Azure Maps.");
      }
    };
    void import("azure-maps-control").then(atlas => {
      if (!active || !container.current) return;
      const positions = stops.map(s => [s.longitude, s.latitude]);
      map = new atlas.Map(container.current, {
        language: "fr-FR", view: "Auto", showFeedbackLink: false,
        authOptions: {
          authType: atlas.AuthenticationType.anonymous,
          clientId: config.maps_client_id,
          getToken: (resolve, reject) => {
            void request<{ token: string }>("/api/maps-token")
              .then(value => { if (active) resolve(value.token); })
              .catch(() => { report(); reject("Azure Maps authentication unavailable"); });
          },
        },
      });
      map.events.add("error", report);
      map.events.add("ready", () => {
        if (!active || !map) return;
        const source = new atlas.source.DataSource();
        map.sources.add(source);
        map.controls.add(new atlas.control.ZoomControl(), { position: atlas.ControlPosition.TopRight });
        map.layers.add(new atlas.layer.LineLayer(source, undefined, {
          strokeColor: "#315e45", strokeWidth: 5,
          filter: ["==", ["geometry-type"], "LineString"],
        }));
        const markers = stops.map(stop => {
          const host = document.createElement("div");
          map!.markers.add(new atlas.HtmlMarker({
            position: [stop.longitude, stop.latitude], htmlContent: host, anchor: "bottom",
          }));
          return { stop, host };
        });
        const popupHost = document.createElement("div");
        const popup = new atlas.Popup({ content: popupHost, closeButton: false, pixelOffset: [0, -55] });
        focusStop.current = stop => {
          if (!active || !map) return;
          if (!stop) { popup.close(); return; }
          popup.setOptions({ position: [stop.longitude, stop.latitude] });
          map.setCamera({ center: [stop.longitude, stop.latitude] });
          popup.open(map);
        };
        setMapView({ markers, popup: popupHost });
        drawRoute.current = value => {
          if (!active || !map) return;
          source.clear();
          if (value) source.add(new atlas.data.LineString(value.geometry));
          map.setCamera({ bounds: atlas.data.BoundingBox.fromPositions(
            value ? [...positions, ...value.geometry] : positions),
            padding: { top: 100, bottom: 65, left: 80, right: 80 }, maxZoom: 15 });
        };
        drawRoute.current(latestRoute.current);
      });
    }).catch(report);
    return () => {
      active = false; drawRoute.current = undefined; focusStop.current = undefined; map?.dispose();
    };
    // Stops are immutable within a saved plan; changing trucks changes the route scope.
  }, [plan.id, plan.truck_id, config.maps_client_id, mapPointsKey]);
  useEffect(() => {
    if (plan.result.pickup_insertion && config.maps_client_id && complete) void calculate();
  }, [plan.id, mapPointsKey]);

  useEffect(() => {
    latestRoute.current = route;
    drawRoute.current?.(route);
  }, [route]);

  useEffect(() => {
    focusStop.current?.(stops.find(s => s.stop === activeStop));
  }, [activeStop, mapView]);

  async function calculate() {
    const context = routeContext.current;
    setBusy(true); setError(""); setRoute(undefined);
    try {
      const value = await request<MapRoute>(`/api/plans/${plan.id}/route${plan.truck_id
        ? `?truck_id=${encodeURIComponent(plan.truck_id)}` : ""}`, {});
      if (context === routeContext.current) setRoute(value);
    }
    catch (e) { if (context === routeContext.current) setError(e instanceof Error ? e.message : "Itinéraire indisponible."); }
    finally { if (context === routeContext.current) setBusy(false); }
  }
  function closeStop() {
    mapView?.markers.find(({ stop }) => stop.stop === activeStop)?.host
      .querySelector("button")?.focus({ preventScroll: true });
    setActiveStop(undefined);
  }
  return <section className="panel route-panel" aria-label="Simulation du trajet"
    onKeyDown={event => { if (event.key === "Escape" && activeStop !== undefined) closeStop(); }}>
    <div className="route-heading"><div><h3>Colis du plan et trajet retenu</h3>
      <p>{plan.request.parcels.length} colis du plan · {included.size} client{included.size > 1 ? "s" : ""} sur ce parcours · {weight(plan)} kg retenus au total · France</p></div>
      <div className="route-actions"><button className="secondary" disabled={!mapView}
        onClick={() => { setActiveStop(undefined); drawRoute.current?.(latestRoute.current); }}>Voir toute la tournée</button>
      <button className="primary" disabled={busy || !complete || !config.maps_client_id}
        onClick={() => void calculate()}>{busy ? "Calcul du trajet…" : "Tracer le parcours"}</button></div></div>
    {plan.truck_id && <p className="field-note">Parcours affiché : camion {plan.truck_id}.
      {" "}Les affectations aux autres camions restent visibles, hors de ce tracé.</p>}
    {automatic && <div className="route-returns" aria-label="Retours du plan et demandes courantes">
      <p>Éléments disponibles : <strong>{returns.filter(item => item.kind === "retained").length} collecte(s) retenue(s)</strong>
        {" · "}{returns.filter(item => item.kind === "excluded").length} demande(s) non retenue(s)
        {" · "}{returns.filter(item => item.kind === "unevaluated").length} non évaluée(s).</p>
      <button className="secondary" onClick={() => setReturnsRefresh(value => value + 1)}>Relire les demandes de retour</button>
      {onPickupPlan && <>
        <label>Détour maximal accepté (m)
          <input type="number" min="0" max="2000000" step="1" value={maxDetour}
            onChange={event => setMaxDetour(event.target.value)} />
        </label>
        <p className="field-note">Seuil choisi pour cette demande, pas une règle métier validée.
          La recherche examine les tournées de ce plan, sans disponibilité GPS en temps réel.
          Elle crée une nouvelle proposition à confirmer, sans modifier l’ancienne.</p>
      </>}
      {pickupBusy && <p role="status">Mesure du détour et contrôle du chargement…</p>}
      {pickupNotice && <p role="status">{pickupNotice}</p>}
      {pickupError && <p role="alert">{pickupError}</p>}
      <p className="field-note">Les demandes absentes du snapshot nécessitent un recalcul.
        Relire ne modifie ni le plan ni le parcours.</p>
      {returnsError && <p role="alert">{returnsError} Les collectes archivées restent affichées ; la liste courante n’est pas confirmée.</p>}
      {returns.some(item => !stops.some(stop => stop.stop === item.source_stop)) &&
        <ReturnList items={returns.filter(item => !stops.some(stop => stop.stop === item.source_stop))}
          truck={plan.truck_id} onStudy={onStudy} studyDisabled={pickupBusy || !detourValid} />}
    </div>}
    {plan.result.pickup_insertion && <div role="status" className="field-note">
      <strong>Nouvelle proposition d’enlèvement · détour mesuré {number.format(plan.result.pickup_insertion.detour_m)} m</strong>
      {" / seuil "}{number.format(plan.result.pickup_insertion.max_detour_m)} m.
      {" "}{plan.result.pickup_insertion.same_delivery_stop
        ? "Collecte pendant un arrêt de livraison existant : la géométrie peut rester identique."
        : "Point de collecte ajouté au circuit, avec nouvel ordre de visite et chargement vérifié."}
      {" "}Disponibilité physique et horaires non confirmés ; approbation humaine nécessaire.
      {plan.result.pickup_insertion.limitations.map(item => <p key={item}>{item}</p>)}
    </div>}
    {!mappable && <p role="status">Coordonnées absentes sur ce plan archivé. Récupérez un nouveau lot géolocalisé pour afficher ses arrêts.</p>}
    {unlocated.length > 0 && <p role="status">{unlocated.length} colis sans coordonnées exploitables : voir leur fiche ci-dessous. Aucun point n’est inventé.</p>}
    {mappable && !config.maps_client_id && <p role="status">Les arrêts du lot sont géolocalisés. Le fond et le calcul routier Azure Maps restent indisponibles tant que l’accès authentifié du service n’est pas raccordé.</p>}
    {error && <p role="alert" className="error">{error} Aucun trajet routier n’est inventé.</p>}
    {mapError && <p role="alert" className="error">{mapError}</p>}
    {config.maps_client_id && mappable && <div className="route-map-frame">
      {!mapView && !mapError && <p role="status" className="route-map-loading">Chargement de la carte Azure Maps…</p>}
      <div ref={container} className="route-canvas" aria-label="Carte Azure Maps des colis retenus et écartés du plan" />
      <span className="route-map-legend"><i /> Parcours routier {route ? "tracé" : "à calculer"} · coordonnées simulées</span>
    </div>}
    <p className="route-decision-legend" aria-label="Légende des décisions">
      <span className="route-decision-badge route-decision-retained">Retenus</span>
      <span className="route-decision-badge route-decision-excluded">Écartés · hors parcours</span>
      <span className="route-decision-badge route-decision-mixed">Mixte · retenus et écartés</span>
      {plan.truck_id && <span className="route-decision-badge route-decision-other-truck">Autres camions · hors parcours affiché</span>}
    </p>
    {mapView?.markers.map(({ stop, host }) => createPortal(
      <button className={`route-pin route-status-${stopStatus(plan, stop.stop).kind}${stopStatus(plan, stop.stop).otherTruck ? " route-other-truck" : ""}${activeStop === stop.stop ? " selected" : ""}`}
        data-traced-stop={stop.stop === 0 || included.has(stop.stop)}
        aria-label={`${stop.stop === 0 ? "Retour de client" : `Arrêt ${stop.stop}`} · ${stop.name} · ${stopStatus(plan, stop.stop, returns).text} · voir les colis et retours`}
        aria-expanded={activeStop === stop.stop}
        onClick={() => setActiveStop(activeStop === stop.stop ? undefined : stop.stop)}>
        <span className="route-pin-number">{stop.stop === 0 ? "D" : stop.stop}</span>
        <span><strong>{stop.name}</strong><small>{stop.stop === 0 ? "Départ et retour"
          : stopStatus(plan, stop.stop, returns).text}</small></span>
      </button>, host, String(stop.stop)))}
    {mapView && activeStop !== undefined && stops.filter(s => s.stop === activeStop).map(stop =>
      createPortal(<section className="route-popup" aria-label={`Détail arrêt ${stop.stop}`}>
        <button className="route-popup-close" aria-label="Fermer la fiche de l’arrêt"
          onClick={closeStop}>×</button>
        <StopContents stop={stop} plan={plan} returns={returns} onStudy={onStudy} studyDisabled={pickupBusy || !detourValid} />
      </section>, mapView.popup, String(stop.stop)))}
    <p className="field-note">{mapView ? "Touchez une fiche sur la carte pour voir les colis à cet arrêt. " : ""}
      Le tracé ne dessert que les arrêts retenus{plan.truck_id ? " pour le camion affiché" : ""} et revient au dépôt, jamais les arrêts uniquement écartés. Aucun itinéraire n’est dessiné avant le calcul Azure Maps.</p>
    {route && <p className="route-summary" role="status"><strong>{Math.ceil(route.duration_seconds / 60)} min de conduite estimées</strong> · {route.source} · hors temps de déchargement et pauses.</p>}
    <ol className="route-stops" aria-label="Arrêts du plan, y compris écartés">{stops.map(s => <li key={s.stop}>
      <button className={`route-status-${stopStatus(plan, s.stop).kind}`}
        aria-pressed={activeStop === s.stop} onClick={() => setActiveStop(s.stop)}>
        <strong>{s.stop === 0 ? "D" : s.stop}</strong><span>{s.name}
          <small>{stopStatus(plan, s.stop, returns).text}</small></span>
      </button>
    </li>)}{complete && <li><button aria-pressed={activeStop === 0} onClick={() => setActiveStop(0)}>
      <strong>D</strong><span>Retour au dépôt<small>Même point que le départ</small></span>
    </button></li>}</ol>
    <details className="route-manifest" open={!config.maps_client_id || Boolean(mapError)}>
      <summary>Consulter les colis par arrêt, sans la carte</summary>
      <div>{stops.map(stop => <article key={stop.stop}><StopContents stop={stop} plan={plan}
        returns={returns} onStudy={onStudy} studyDisabled={pickupBusy || !detourValid} /></article>)}
        {unlocated.length > 0 && <article className="route-stop-content"><h4>Colis sans arrêt géolocalisé</h4>
          <ParcelList parcels={unlocated} plan={plan} /></article>}</div>
    </details>
    <p className="field-note">{plan.result.automatic
      ? "L’ordre a été proposé par OR-Tools puis vérifié par le placement 3D avant l’enregistrement du plan."
      : "L’ordre fourni reste celui du chargement et du déchargement ; il n’est pas optimisé par ce bouton."}
      {" "}Azure Maps trace ensuite le circuit routier en mode camion, sans déplacer de colis ni modifier le plan.
      Les durées de ce nouveau tracé peuvent différer de la matrice historique archivée pour le CO₂.
      Gabarits extérieurs, créneaux, pauses et restrictions métier restent à raccorder.</p>
  </section>;
}
