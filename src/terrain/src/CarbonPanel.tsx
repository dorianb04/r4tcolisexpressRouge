import { useState } from "react";
import { Leaf, RotateCcw } from "lucide-react";
import type { SimulationPlan } from "./api";

export const carbonNumber = (value: string | null | undefined) => value === null || value === undefined
  ? "Non calculé" : new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 3 }).format(Number(value));

export function CarbonPanel({ plan, busy, onEstimate }: {
  plan: SimulationPlan;
  busy: boolean;
  onEstimate: (distance: string | null) => Promise<void>;
}) {
  const estimate = plan.emissions;
  const profile = estimate?.profile;
  const [method, setMethod] = useState<"auto" | "manual">(
    estimate?.distance_method === "operator-round-trip" ? "manual" : "auto");
  const [distance, setDistance] = useState(estimate?.total_distance_km ?? "");
  const estimated = estimate?.status === "estimated";
  const automaticMethod = plan.result.automatic ? "azure-maps-matrix" : "geographic-road-uplift";
  const pendingChanges = estimated && (method === "manual"
    ? estimate.distance_method !== "operator-round-trip"
      || Number(distance) !== Number(estimate.total_distance_km)
    : estimate.distance_method !== automaticMethod);

  return <section className="panel carbon-panel" aria-label="Simulation CO2 du chargement">
    <div className="route-heading"><div><h3><Leaf size={17} /> Carburant et impact carbone du départ</h3>
      <p>{plan.result.vehicle.name} · {plan.result.placements.length} colis retenus sur {plan.request.parcels.length} · retour au dépôt inclus</p>
    </div><span className="tag">ESTIMATION · PAS UNE MESURE</span></div>
    {estimated ? <div className="carbon-totals" role="status">
      <div><span>Impact estimé</span><strong>{carbonNumber(estimate.emissions_kgco2e)} <small>kgCO₂e</small></strong></div>
      <div><span>Carburant estimé</span><strong>{carbonNumber(estimate.fuel_l)} <small>L de gazole B7</small></strong></div>
      <div><span>Tournée aller-retour</span><strong>{carbonNumber(estimate.total_distance_km)} <small>km</small></strong></div>
    </div> : <p role="status" className="carbon-warning">{estimate?.reason ?? "Ce plan archivé ne contient pas d’estimation carbone. Calculez-la avec le profil véhicule en base et les hypothèses ci-dessous."}</p>}
    {estimated && <p className="field-note">{estimate.reason}</p>}
    {estimated && <p className="carbon-warning">{estimate.selected_count} / {estimate.demand_count} colis couverts ; {estimate.excluded_count} non retenus. Leurs futurs transports ne sont pas inclus. Aucun gain à service équivalent n’est déduit de cette estimation.</p>}

    <form className="carbon-inputs" onSubmit={event => {
      event.preventDefault();
      void onEstimate(method === "manual" ? distance : null);
    }}>
      <div><label htmlFor="carbon-distance-method">Distance de tournée</label>
        <select id="carbon-distance-method" value={method} disabled={busy} onChange={event => setMethod(event.target.value as "auto" | "manual")}>
          <option value="auto">{plan.result.automatic ? "Distances routières archivées du plan"
            : "Estimer avec les arrêts du chargement"}</option>
          <option value="manual">Utiliser un kilométrage connu</option>
        </select></div>
      {method === "manual" && <div>
        <label htmlFor="carbon-distance">Kilométrage total, retour au dépôt compris (km)</label>
        <input id="carbon-distance" type="number" inputMode="decimal" min="0.001" max="10000" step="0.001"
          value={distance} disabled={busy} required onChange={event => setDistance(event.target.value)}
          aria-describedby="carbon-distance-help" />
      </div>}
      <button className="secondary" disabled={busy} type="submit"><RotateCcw size={15} />{busy ? "Calcul…" : "Recalculer l’impact"}</button>
    </form>
    {pendingChanges && <p role="status" className="carbon-warning">Saisie non appliquée : les chiffres affichés restent ceux de l’estimation enregistrée. Recalculez l’impact pour les mettre à jour.</p>}
    <p id="carbon-distance-help" className="field-note">{plan.result.automatic
      ? "Sans saisie, le calcul réutilise la matrice Azure Maps archivée avec cette proposition, retour inclus, sans majoration géographique. Un nouveau plan est nécessaire pour actualiser le trajet."
      : "Sans saisie, le programme majore de 25 % la distance géographique entre arrêts et retour : hypothèse de simulation, pas un trajet routier vérifié."}
      {" "}Un kilométrage connu peut être saisi explicitement. Aucun appel Maps ni repli silencieux n’est effectué par ce recalcul.</p>

    <details className="carbon-method"><summary>Profil véhicule en base et méthode de calcul</summary>
      {profile ? <>
        <dl><dt>Véhicule / énergie</dt><dd>{plan.result.vehicle.name} / gazole B7</dd>
          <dt>Consommation moyenne</dt><dd>{carbonNumber(profile.consumption_l_per_100km)} L/100 km</dd>
          <dt>Facteur carburant</dt><dd>{carbonNumber(profile.factor_kgco2e_per_l)} kgCO₂e/L</dd>
          <dt>Périmètre</dt><dd>France · amont du carburant + combustion, sans double comptage</dd>
          <dt>Version du profil</dt><dd>{profile.version}</dd></dl>
        <p>{profile.consumption_source}</p><p>{profile.factor_source}</p>
        <p><a href={profile.source_url} target="_blank" rel="noreferrer">Référentiel à vérifier avant usage réel : Base Empreinte ADEME</a></p>
        <p><strong>Litres = km × L/100 km ÷ 100. kgCO₂e = litres × kgCO₂e/L.</strong> Le profil est lu côté serveur, pas fourni par le navigateur. Les deux types de véhicule possèdent des hypothèses distinctes enregistrées en base. Pas d’ajustement automatique au remplissage ou à la conduite sans modèle étayé.</p>
      </> : <p>Profil énergétique manquant sur cet instantané. Le responsable doit le renseigner en base ; aucun facteur nul ou profil générique de remplacement n’est utilisé.</p>}
      {estimate && <><p>Calcul {estimate.calculation_version} · {new Date(estimate.calculated_at).toLocaleString("fr-FR")} · instantané enregistré dans le plan ; un recalcul utilise la version courante du profil. Arrondis d’affichage à trois décimales, calcul sans arrondi intermédiaire.</p>
        <ul>{estimate.limitations.map(item => <li key={item}>{item}</li>)}</ul></>}
    </details>
    {estimate && estimate.segments.length > 0 && <details className="carbon-method">
      <summary>Segments estimés, retour au dépôt compris</summary>
      <div className="table-wrap"><table><caption>{estimate.distance_method === "azure-maps-matrix"
        ? "Distances routières issues de la matrice Azure Maps archivée"
        : "Distance indicative entre arrêts, pas un itinéraire routier vérifié"}</caption>
        <thead><tr><th>Départ</th><th>Arrivée</th><th>km estimés</th><th>Colis à bord</th></tr></thead>
        <tbody>{estimate.segments.map((segment, index) => <tr key={index}>
          <td>{segment.origin_stop === 0 ? "Retour de client" : `Arrêt ${segment.origin_stop}`}</td>
          <td>{segment.destination_stop === 0 ? "Retour de client" : `Arrêt ${segment.destination_stop}`}</td>
          <td>{carbonNumber(segment.km)}</td><td>{segment.empty ? "Retour à vide — compté"
            : `${segment.parcel_count} livraison(s)${segment.return_count ? ` + ${segment.return_count} retour(s)` : ""}`}</td>
        </tr>)}</tbody></table></div>
    </details>}
  </section>;
}
