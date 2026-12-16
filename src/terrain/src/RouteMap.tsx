import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type * as Atlas from "azure-maps-control";
import { request, type Config, type MapRoute, type RouteStop, type SimulationPlan } from "./api";
import "azure-maps-control/dist/atlas.min.css";

const number = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 });
const atStop = (plan: SimulationPlan, stop: number) => plan.result.placements.filter(p => p.stop === stop);
const weight = (plan: SimulationPlan, stop?: number) => number.format(
  plan.result.placements.filter(p => stop === undefined || p.stop === stop)
    .reduce((sum, p) => sum + p.weight_kg, 0));

function StopContents({ stop, plan }: { stop: RouteStop; plan: SimulationPlan }) {
  const rank = new Map((plan.result.unload_order ?? []).map((id, i) => [id, i]));
  const parcels = atStop(plan, stop.stop).sort((a, b) =>
    (rank.get(a.id) ?? Number.MAX_SAFE_INTEGER) - (rank.get(b.id) ?? Number.MAX_SAFE_INTEGER));
  const returns = plan.result.automatic?.returns.filter(item => item.stop === stop.stop) ?? [];
  return <div className="route-stop-content">
    <span className="route-card-eyebrow">{stop.stop === 0 ? "DÉPART ET RETOUR" : `ARRÊT ${stop.stop}`}</span>
    <h4>{stop.name}</h4>
    <p className="route-coordinates">{stop.latitude.toFixed(4)}°, {stop.longitude.toFixed(4)}° · point fourni</p>
    {stop.stop === 0 ? <>
      <p><strong>{plan.result.placements.length} colis · {weight(plan)} kg</strong></p>
      <p>{plan.result.vehicle.name} · {plan.request.service_date.split("-").reverse().join("/")}</p>
      <p>Départ du dépôt, livraisons dans l’ordre du chargement, puis retour au même point.</p>
    </> : <>
      <p><strong>{parcels.length} colis retenu{parcels.length > 1 ? "s" : ""} · {weight(plan, stop.stop)} kg</strong></p>
      <p className="field-note">Colis dans l’ordre de déchargement du plan.</p>
      {returns.length > 0 && <p><strong>{returns.length} retour(s) à collecter ensuite</strong>
        {" · "}{returns.map(item => item.reference).join(", ")} · proposition sans horaire confirmé.</p>}
      <ul className="route-parcels">{parcels.map(p => {
        const order = plan.request.parcels.find(item => item.id === p.id);
        return <li key={p.id}><strong>{p.id}</strong>
          <span>{p.length} × {p.width} × {p.height} cm · {number.format(p.weight_kg)} kg</span>
          <span>{order ? `Échéance ${order.due.split("-").reverse().join("/")}` : "Échéance non renseignée"}
            {p.fragile && <em>Fragile</em>}</span>
        </li>;
      })}</ul>
    </>}
  </div>;
}

export function RouteMap({ plan, config }: { plan: SimulationPlan; config: Config }) {
  const container = useRef<HTMLDivElement>(null);
  const [route, setRoute] = useState<MapRoute>();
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
  const included = new Set(plan.result.placements.map(p => p.stop));
  const stops = [...(plan.request.route_stops ?? [])]
    .filter(s => s.stop === 0 || included.has(s.stop)).sort((a, b) => a.stop - b.stop);
  const complete = included.size > 0 && stops.some(s => s.stop === 0)
    && [...included].every(id => stops.some(s => s.stop === id));

  useEffect(() => {
    if (!config.maps_client_id || !container.current || !complete) return;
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
    // Stops and the loading decision are immutable within a saved plan.
  }, [plan.id, config.maps_client_id]);

  useEffect(() => {
    latestRoute.current = route;
    drawRoute.current?.(route);
  }, [route]);

  useEffect(() => {
    focusStop.current?.(stops.find(s => s.stop === activeStop));
  }, [activeStop, mapView]);

  async function calculate() {
    setBusy(true); setError(""); setRoute(undefined);
    try { setRoute(await request<MapRoute>(`/api/plans/${plan.id}/route`, {})); }
    catch (e) { setError(e instanceof Error ? e.message : "Itinéraire indisponible."); }
    finally { setBusy(false); }
  }
  function closeStop() {
    mapView?.markers.find(({ stop }) => stop.stop === activeStop)?.host
      .querySelector("button")?.focus({ preventScroll: true });
    setActiveStop(undefined);
  }
  return <section className="panel route-panel" aria-label="Simulation du trajet"
    onKeyDown={event => { if (event.key === "Escape" && activeStop !== undefined) closeStop(); }}>
    <div className="route-heading"><div><h3>Trajet du chargement retenu</h3>
      <p>{included.size} clients · {plan.result.placements.length} colis · {weight(plan)} kg · France</p></div>
      <div className="route-actions"><button className="secondary" disabled={!mapView}
        onClick={() => { setActiveStop(undefined); drawRoute.current?.(latestRoute.current); }}>Voir toute la tournée</button>
      <button className="primary" disabled={busy || !complete || !config.maps_client_id}
        onClick={() => void calculate()}>{busy ? "Calcul du trajet…" : "Tracer le parcours"}</button></div></div>
    {!complete && <p role="status">Coordonnées absentes sur ce plan archivé. Récupérez un nouveau lot géolocalisé pour afficher ses arrêts.</p>}
    {complete && !config.maps_client_id && <p role="status">Les arrêts du lot sont géolocalisés. Le fond et le calcul routier Azure Maps restent indisponibles tant que l’accès authentifié du service n’est pas raccordé.</p>}
    {error && <p role="alert" className="error">{error} Aucun trajet routier n’est inventé.</p>}
    {mapError && <p role="alert" className="error">{mapError}</p>}
    {config.maps_client_id && complete && <div className="route-map-frame">
      {!mapView && !mapError && <p role="status" className="route-map-loading">Chargement de la carte Azure Maps…</p>}
      <div ref={container} className="route-canvas" aria-label="Carte Azure Maps des clients retenus" />
      <span className="route-map-legend"><i /> Parcours routier {route ? "tracé" : "à calculer"} · coordonnées fictives</span>
    </div>}
    {mapView?.markers.map(({ stop, host }) => createPortal(
      <button className={`route-pin${activeStop === stop.stop ? " selected" : ""}`}
        aria-label={`${stop.stop === 0 ? "Dépôt" : `Arrêt ${stop.stop}`} · ${stop.name} · voir les colis`}
        aria-expanded={activeStop === stop.stop}
        onClick={() => setActiveStop(activeStop === stop.stop ? undefined : stop.stop)}>
        <span className="route-pin-number">{stop.stop === 0 ? "D" : stop.stop}</span>
        <span><strong>{stop.name}</strong><small>{stop.stop === 0 ? "Départ et retour"
          : `${atStop(plan, stop.stop).length} colis · ${weight(plan, stop.stop)} kg`}</small></span>
      </button>, host, String(stop.stop)))}
    {mapView && activeStop !== undefined && stops.filter(s => s.stop === activeStop).map(stop =>
      createPortal(<section className="route-popup" aria-label={`Détail arrêt ${stop.stop}`}>
        <button className="route-popup-close" aria-label="Fermer la fiche de l’arrêt"
          onClick={closeStop}>×</button>
        <StopContents stop={stop} plan={plan} />
      </section>, mapView.popup, String(stop.stop)))}
    <p className="field-note">{mapView ? "Touchez une fiche sur la carte pour voir les colis à cet arrêt. " : ""}
      Le tracé respecte l’ordre de déchargement et revient au dépôt. Aucun itinéraire n’est dessiné avant le calcul Azure Maps.</p>
    {route && <p className="route-summary" role="status"><strong>{Math.ceil(route.duration_seconds / 60)} min de conduite estimées</strong> · {route.source} · hors temps de déchargement et pauses.</p>}
    <ol className="route-stops" aria-label="Ordre des étapes">{stops.map(s => <li key={s.stop}>
      <button aria-pressed={activeStop === s.stop} onClick={() => setActiveStop(s.stop)}>
        <strong>{s.stop === 0 ? "D" : s.stop}</strong><span>{s.name}
          <small>{s.stop === 0 ? "Départ du dépôt" : `${atStop(plan, s.stop).length} colis à livrer`}</small></span>
      </button>
    </li>)}{complete && <li><button aria-pressed={activeStop === 0} onClick={() => setActiveStop(0)}>
      <strong>D</strong><span>Retour au dépôt<small>Même point que le départ</small></span>
    </button></li>}</ol>
    <details className="route-manifest" open={!config.maps_client_id || Boolean(mapError)}>
      <summary>Consulter les colis par arrêt, sans la carte</summary>
      <div>{stops.map(stop => <article key={stop.stop}><StopContents stop={stop} plan={plan} /></article>)}</div>
    </details>
    <p className="field-note">{plan.result.automatic
      ? "L’ordre a été proposé par OR-Tools puis vérifié par le placement 3D avant l’enregistrement du plan."
      : "L’ordre fourni reste celui du chargement et du déchargement ; il n’est pas optimisé par ce bouton."}
      {" "}Azure Maps trace ensuite le circuit routier en mode camion, sans déplacer de colis ni modifier le plan.
      Les durées de ce nouveau tracé peuvent différer de la matrice historique archivée pour le CO₂.
      Gabarits extérieurs, créneaux, pauses et restrictions métier restent à raccorder.</p>
  </section>;
}
