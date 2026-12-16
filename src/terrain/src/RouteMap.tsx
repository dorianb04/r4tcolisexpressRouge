import { useEffect, useRef, useState } from "react";
import type * as Atlas from "azure-maps-control";
import { request, type Config, type MapRoute, type SimulationPlan } from "./api";
import "azure-maps-control/dist/atlas.min.css";

export function RouteMap({ plan, config }: { plan: SimulationPlan; config: Config }) {
  const container = useRef<HTMLDivElement>(null);
  const [route, setRoute] = useState<MapRoute>();
  const latestRoute = useRef<MapRoute | undefined>(undefined);
  const drawRoute = useRef<((value?: MapRoute) => void) | undefined>(undefined);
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
        const points = stops.map(s => new atlas.data.Feature(
          new atlas.data.Point([s.longitude, s.latitude]),
          { title: s.stop === 0 ? "D" : String(s.stop) }));
        map.layers.add(new atlas.layer.LineLayer(source, undefined, {
          strokeColor: "#315e45", strokeWidth: 5,
          filter: ["==", ["geometry-type"], "LineString"],
        }));
        map.layers.add(new atlas.layer.BubbleLayer(source, undefined, {
          radius: 15, color: "#315e45", strokeColor: "#ffffff", strokeWidth: 2,
          filter: ["==", ["geometry-type"], "Point"],
        }));
        map.layers.add(new atlas.layer.SymbolLayer(source, undefined, {
          iconOptions: { image: "none" },
          textOptions: { textField: ["get", "title"], color: "#ffffff", size: 12 },
          filter: ["==", ["geometry-type"], "Point"],
        }));
        drawRoute.current = value => {
          if (!active || !map) return;
          source.clear();
          source.add(points);
          if (value) source.add(new atlas.data.LineString(value.geometry));
          map.setCamera({ bounds: atlas.data.BoundingBox.fromPositions(
            value ? [...positions, ...value.geometry] : positions), padding: 45 });
        };
        drawRoute.current(latestRoute.current);
      });
    }).catch(report);
    return () => { active = false; drawRoute.current = undefined; map?.dispose(); };
    // Stops and the loading decision are immutable within a saved plan.
  }, [plan.id, config.maps_client_id]);

  useEffect(() => {
    latestRoute.current = route;
    drawRoute.current?.(route);
  }, [route]);

  async function calculate() {
    setBusy(true); setError(""); setRoute(undefined);
    try { setRoute(await request<MapRoute>(`/api/plans/${plan.id}/route`, {})); }
    catch (e) { setError(e instanceof Error ? e.message : "Itinéraire indisponible."); }
    finally { setBusy(false); }
  }
  return <section className="panel route-panel" aria-label="Simulation du trajet">
    <div className="route-heading"><div><h3>Trajet du chargement retenu</h3>
      <p>{included.size} clients · départ et retour au dépôt · coordonnées fictives</p></div>
      <button className="primary" disabled={busy || !complete || !config.maps_client_id}
        onClick={() => void calculate()}>{busy ? "Calcul du trajet…" : "Calculer avec Azure Maps"}</button></div>
    {!complete && <p role="status">Coordonnées absentes sur ce plan archivé. Récupérez un nouveau lot géolocalisé pour afficher ses arrêts.</p>}
    {complete && !config.maps_client_id && <p role="status">Les arrêts du lot sont géolocalisés. Le fond et le calcul routier Azure Maps restent indisponibles tant que l’accès authentifié du service n’est pas raccordé.</p>}
    {error && <p role="alert" className="error">{error} Aucun trajet routier n’est inventé.</p>}
    {mapError && <p role="alert" className="error">{mapError}</p>}
    {config.maps_client_id && complete && <div ref={container} className="route-canvas" aria-label="Carte Azure Maps des clients retenus" />}
    {route && <p className="route-summary"><strong>{Math.ceil(route.duration_seconds / 60)} min de conduite estimées</strong> · {route.source} · hors temps de déchargement et pauses.</p>}
    <ol className="route-stops">{stops.map(s => <li key={s.stop}>
      <strong>{s.stop === 0 ? "D" : s.stop}</strong><span>{s.name}
        <small>{s.latitude.toFixed(4)}° N, {s.longitude.toFixed(4)}° E</small></span>
      {s.stop !== 0 && <span>{plan.result.placements.filter(p => p.stop === s.stop).length} colis</span>}
    </li>)}{complete && <li><strong>D</strong><span>Retour au dépôt fictif</span></li>}</ol>
    <p className="field-note">L’ordre des clients reste celui du chargement et du déchargement. Azure Maps calcule le trajet routier en mode camion ; OR-Tools n’optimise pas encore cet ordre. Aucun recalcul de SLA, rechargement du camion ou départ réel n’est déclenché. Les gabarits extérieurs, créneaux, pauses et restrictions métier restent à raccorder.</p>
  </section>;
}
