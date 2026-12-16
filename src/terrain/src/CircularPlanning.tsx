import { useState } from "react";
import { request, type DeclaredReturn, type Parcel, type RouteStop, type SimulationPlan } from "./api";
import { ParcelBusinessDetails } from "./ClientScores";

export function PlanningDecision({ plan, busy, explanationEnabled, onExplain }: {
  plan: SimulationPlan; busy: boolean; explanationEnabled: boolean;
  onExplain: () => Promise<void>;
}) {
  const automatic = plan.result.automatic;
  if (!automatic) return null;
  return <><section className="panel planning-decision" aria-label="Choix automatique">
    <h3>{plan.result.robot.name} + {plan.result.vehicle.name}</h3>
    <p>Choisis ensemble · {automatic.returns.length} retour(s) proposé(s) sur les arrêts livrés
      {" · "}{new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(
        automatic.route.distance_m / 1000)} km aller-retour</p>
    <details><summary>Pourquoi cette proposition ?</summary>
      <p>{automatic.objective}</p>
      <p>{automatic.solver.evaluated_resource_pairs} / {automatic.solver.total_resource_pairs}
        {" "}couples robot/véhicule étudiés. OR-Tools propose l’ordre routier ; le moteur 3D
        vérifie ensuite chargement et déchargement. Recherche bornée, sans preuve d’optimum global.</p>
      {automatic.solver.search_truncated && <p>Budget de recherche atteint sur certaines
        alternatives : cette proposition n’épuise pas toutes les possibilités.</p>}
      <p>Lot : {automatic.lot_id} · {automatic.data_source} · référentiel {automatic.catalog_version}.
        Profils de simulation, pas une disponibilité confirmée de véhicules réels.</p>
      <p>Météo et perturbations politiques non raccordées. Aucun score de churn ou de
        satisfaction n’est inventé. La marge utilise un coût forfaitaire de simulation,
        pas un prix de revient complet.</p>
      <p>Les types électrique et vélo cargo sont référencés, mais non proposés tant que
        leurs caractéristiques, disponibilité, énergie et routage ne sont pas renseignés.</p>
      {automatic.returns.map(item => <p key={item.id}>
        Retour {item.reference} · arrêt {item.stop} · {item.weight_kg} kg · passage proposé,
        sans rendez-vous horaire ni gratuité contractuelle confirmés.</p>)}
      {automatic.return_bay && <p>Compartiment réservé aux retours : {automatic.return_bay.width}
        {" "}cm de largeur et {automatic.return_bay.reserved_weight_kg} kg de charge.
        Il reste vide au départ.</p>}
      {automatic.excluded_returns.map(item => <p key={item.id}>
        Retour {item.reference} non retenu : {item.reason}</p>)}
      <button className="secondary" disabled={busy || !explanationEnabled} onClick={() => void onExplain()}>
        {busy ? "Action en cours…" : "Expliquer avec l’IA"}</button>
      {!explanationEnabled && <p>Explication générative non activée : les autorisations
        Foundry doivent être approuvées et vérifiées. La proposition reste utilisable sans elle.</p>}
      <p className="field-note">Appel explicite au modèle génératif existant, sur les seuls
        faits agrégés du plan. Aucune adresse ni probabilité client n’est envoyée.</p>
      {plan.explanation && <div role="status"><p>{plan.explanation.summary}</p>
        <p className="field-note">Texte généré à vérifier · {plan.explanation.model_deployment}
          {" · "}sources : {plan.explanation.fact_ids.join(", ")}.
          Les chiffres des cartes font foi ; ce texte ne pilote aucune affectation.</p>
        {plan.explanation.source_plan_version !== plan.version - 1 &&
          <p>Le plan a évolué depuis cette explication. Demandez une nouvelle lecture si nécessaire.</p>}
      </div>}
    </details>
  </section><ParcelBusinessDetails plan={plan} /></>;
}

export function ReturnDeclaration({ disabled, onDeclared }: {
  disabled: boolean; onDeclared: () => void;
}) {
  const [open, setOpen] = useState(false);
  return <details className="panel return-declaration"
    onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>Intégrer un retour à la tournée</summary>
    {open && <ReturnForm disabled={disabled} onDeclared={onDeclared} />}
  </details>;
}

function ReturnForm({ disabled, onDeclared }: { disabled: boolean; onDeclared: () => void }) {
  const [source, setSource] = useState<{
    lot_id: string; service_date: string; route_stops: RouteStop[];
  }>();
  const [busy, setBusy] = useState(false);
  const [declared, setDeclared] = useState<DeclaredReturn[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [customPickup, setCustomPickup] = useState(false);
  const usedStops = new Set([...(source?.route_stops.map(item => item.stop) ?? []),
    ...declared.map(item => item.declaration.stop)]);
  const pickupStop = Array.from({ length: 100 }, (_, i) => i + 1).find(id => !usedStops.has(id));

  async function loadSource() {
    setBusy(true); setError(""); setNotice("");
    try {
      const [lot, saved] = await Promise.all([
        request<{ lot_id?: string; service_date: string;
          parcels: Parcel[]; route_stops: RouteStop[] }>("/api/orders/demo"),
        request<{ lot_id: string; returns: DeclaredReturn[] }>("/api/returns"),
      ]);
      if (saved.lot_id !== (lot.lot_id ?? "GENERATED-DEMO"))
        throw new Error("Le lot a changé pendant la lecture. Relisez les retours.");
      setSource({ ...lot, lot_id: lot.lot_id ?? "GENERATED-DEMO" });
      setDeclared(saved.returns);
    } catch (e) { setError(e instanceof Error ? e.message : "Lot source indisponible."); }
    finally { setBusy(false); }
  }
  return <>
    <p>Demandez un enlèvement à un point connu ou à une adresse dont vous fournissez les coordonnées,
      pendant une période autorisée.
      Les dimensions et le poids sont nécessaires pour réserver une zone séparée.
      Aucun retour fictif n’est ajouté automatiquement.</p>
    <button className="secondary" disabled={disabled || busy}
      onClick={() => void loadSource()}>{busy ? "Lecture…" : source
        ? "Relire les retours enregistrés" : "Lire les arrêts du lot source"}</button>
    {source && <>
      <p>{declared.length} retour(s) enregistré(s) pour ce lot.</p>
      {declared.length > 0 && <ul aria-label="Retours déclarés">
        {declared.map(item => <li key={item.id}>{item.declaration.reference}
          {" · "}arrêt {item.declaration.stop} · du {item.declaration.ready_date}
          {" "}au {item.declaration.latest_date}</li>)}
      </ul>}
      <form onSubmit={event => {
        event.preventDefault();
        const form = event.currentTarget;
        const fields = new FormData(form);
        setBusy(true); setError(""); setNotice("");
        void request<DeclaredReturn>("/api/returns", {
          lot_id: source.lot_id, reference: fields.get("reference"),
          stop: customPickup ? pickupStop : Number(fields.get("stop")),
          ...(customPickup ? { pickup_point: {
            stop: pickupStop, name: String(fields.get("pickupName")),
            longitude: Number(fields.get("longitude")), latitude: Number(fields.get("latitude")),
          } } : {}),
          length_cm: Number(fields.get("length")), width_cm: Number(fields.get("width")),
          height_cm: Number(fields.get("height")), weight_kg: Number(fields.get("weight")),
          ready_date: fields.get("ready"), latest_date: fields.get("latest"),
          fragile: fields.get("fragile") === "on", transport_authorized: true,
          can_rotate: fields.get("rotate") === "on",
        }).then(saved => {
          setDeclared(items => [...items, saved]);
          form.reset(); setCustomPickup(false); onDeclared();
          setNotice("Retour enregistré. Ouvrez la carte, relisez les demandes et choisissez un détour maximal pour chercher une tournée. Le plan actuel reste inchangé.");
        }).catch(e => setError(e instanceof Error ? e.message : "Déclaration non confirmée."))
          .finally(() => setBusy(false));
      }}>
        <fieldset disabled={disabled || busy} className="return-fields">
          <legend>Retour déclaré · {source.lot_id}</legend>
          <label>Référence sans donnée personnelle
            <input name="reference" required pattern="[a-zA-Z0-9_-]{1,64}" maxLength={64} /></label>
          <label>Point de collecte
            <select name="stop" aria-label="Point de collecte"
              onChange={event => setCustomPickup(event.target.value === "custom")}>
              {source.route_stops.filter(stop => stop.stop !== 0)
                .map(stop => <option key={stop.stop} value={stop.stop}>{stop.name}</option>)}
              {pickupStop !== undefined && <option value="custom">Autre adresse : coordonnées à fournir</option>}
            </select></label>
          {customPickup && <>
            <label>Adresse ou nom du point<input name="pickupName" maxLength={100} required /></label>
            <label>Longitude de collecte<input name="longitude" type="number" step="any" min="-180" max="180" required /></label>
            <label>Latitude de collecte<input name="latitude" type="number" step="any" min="-90" max="90" required /></label>
            <p className="field-note">Position fixe fournie par le demandeur : aucun géocodage ni déplacement d’adresse automatique.</p>
          </>}
          <label>Longueur (cm)<input name="length" type="number" min="1" max="100000" required /></label>
          <label>Largeur (cm)<input name="width" type="number" min="1" max="100000" required /></label>
          <label>Hauteur (cm)<input name="height" type="number" min="1" max="100000" required /></label>
          <label>Poids (kg)<input name="weight" type="number" min="0.001" max="500" step="0.001" required /></label>
          <label>Disponible à partir du
            <input name="ready" type="date" defaultValue={source.service_date} required /></label>
          <label>Dernière date autorisée
            <input name="latest" type="date" defaultValue={source.service_date} required /></label>
          <label className="return-checkbox"><input name="fragile" type="checkbox" /> Colis fragile</label>
          <label className="return-checkbox"><input name="rotate" type="checkbox" /> Rotation au sol autorisée</label>
          <label className="return-checkbox"><input type="checkbox" required />
            Collecte autorisée sur cette période ; contenu et conditions de transport vérifiés.</label>
          <button type="submit" className="secondary">{busy ? "Enregistrement…" : "Déclarer le retour"}</button>
        </fieldset>
      </form></>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="error">{error} En cas d’incertitude, vérifiez les retours enregistrés avant de répéter la déclaration.</p>}
    <p className="field-note">Aucun horaire n’est promis sans disponibilités client et temps
      de service. Les droits de rétractation, garanties et retours gratuits déjà promis
      ne sont pas modifiés.</p>
  </>;
}
