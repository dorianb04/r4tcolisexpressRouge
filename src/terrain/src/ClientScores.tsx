import type { SimulationPlan } from "./api";
import { contractAmount } from "./ParcelContracts";

const money = (value: number) => new Intl.NumberFormat("fr-FR", {
  style: "currency", currency: "EUR",
}).format(value / 100);

export function ParcelBusinessDetails({ plan }: { plan: SimulationPlan }) {
  const decisions = new Map(plan.result.decisions?.map(item => [item.id, item]));
  const selected = new Set(plan.result.placements.map(item => item.id));
  const stops = new Map(plan.request.route_stops?.map(item => [item.stop, item.name]));
  const clients = [...new Set(plan.request.parcels.map(item => item.stop))].sort((a, b) => a - b);
  const scores = plan.result.customer_scores;
  return <details className="panel" aria-label="Critères et contrats par colis">
    <summary>{scores ? "Clients de démonstration et scores" : "Critères métier et contrats"}
      {" · "}{clients.length} arrêt(s)</summary>
    {scores ? <section aria-label="Scores des clients">
      <p>Jeu de clients explicitement déclaré · {scores.version}. Score monétaire de valeur en jeu,
        pas une probabilité de churn ni une perte attendue.</p>
      <div className="client-score-list">{scores.clients.map(client => <details key={client.id}>
        <summary>{client.name} · score {money(client.score_cents)}</summary>
        <p>{client.id} · {client.parcel_ids.filter(id => selected.has(id)).length}
          /{client.parcel_ids.length} colis affectés.</p>
        <dl><dt>Montants contractuels conditionnels</dt><dd>{money(client.contract_amount_cents)}</dd>
          <dt>Contribution de rétention simulée</dt><dd>{money(client.retention_value_cents)}</dd>
          <dt>Signal de rétention déclaré dans le jeu de clients</dt>
          <dd>{client.at_risk ? "Compte signalé à risque" : "Aucun signal déclaré"}</dd>
          <dt>Chiffre d’affaires annuel synthétique</dt><dd>{money(client.annual_revenue_cents)}</dd>
          <dt>Coût d’acquisition de la politique</dt><dd>{money(client.acquisition_cost_cents)}</dd></dl>
        <p>Rétention = (CA annuel + acquisition) × 0,10 si signal déclaré, répartie sur les
          colis actifs du client. Score = contrats + rétention. Source : {scores.policy}.</p>
        <p>La valeur guide la sélection après les engagements obligatoires et les contraintes.
          Les kilomètres puis le CO₂ départagent ensuite les propositions. La marge et le
          nombre de colis ne passent pas devant cette valeur.</p>
      </details>)}</div>
    </section> : <p>Identité et score numérique client : non disponibles. Le lot ne fournit pas de lien
      qualifié entre ses colis de simulation et un compte client Fabric.</p>}
    <p>Classement hiérarchique, sans pondération inventée : promesses P1, dates utiles P2,
      anti-oubli P3, puis {scores ? "valeur en jeu, kilomètres et CO₂" :
        "nombre de colis ou marge selon la politique historique archivée"}.
      Les libellés sont ceux du lot ; aucun rapprochement avec un compte client réel n’est supposé.</p>
    <div className="client-score-list">{clients.map(stop => {
      const parcels = plan.request.parcels.filter(item => item.stop === stop);
      const ranks = parcels.map(item => decisions.get(item.id)?.priority ??
        plan.result.placements.find(p => p.id === item.id)?.priority ??
        plan.result.excluded.find(p => p.id === item.id)?.priority);
      const unknownContracts = parcels.filter(item => contractAmount(item) === null).length;
      const contractualAmount = parcels.reduce((sum, item) => sum + (contractAmount(item) ?? 0), 0);
      return <details key={stop}>
        <summary>{stops.get(stop) ?? `Arrêt ${stop}`} ·
          {" "}{parcels.filter(item => selected.has(item.id)).length}/{parcels.length} affectés
          {" · "}Priorités P1:{ranks.filter(rank => rank === 1).length}
          {" / "}P2:{ranks.filter(rank => rank === 2).length}
          {" / "}P3:{ranks.filter(rank => rank === 3).length}</summary>
        <p>Recettes de transport : {money(parcels.reduce((sum, item) => sum + item.revenue_cents, 0))}.
          {" "}Reports déclarés : {parcels.reduce((sum, item) => sum + item.reports, 0)}.</p>
        <p>Remboursement contractuel conditionnel renseigné : {unknownContracts === parcels.length
          ? "Non chiffrable" : money(contractualAmount)}.
          {unknownContracts > 0 && ` ${unknownContracts} contrat(s) à renseigner : pas un total complet.`}
          {" "}Prix × taux déclaré ; ni exposition prédite ni remboursement automatiquement dû.</p>
        <p>Churn prédit, satisfaction mesurée, météo et coût complet : données non qualifiées,
          sans contribution chiffrée. {scores ? "La rétention affichée provient uniquement du jeu de clients déclaré." :
          "La rétention client n’est pas chiffrée."}</p>
        {parcels.map(parcel => {
          const decision = decisions.get(parcel.id);
          const amount = contractAmount(parcel);
          return <details key={parcel.id}><summary>{parcel.id} ·
            {selected.has(parcel.id) ? " affecté" : " non retenu"}
            {decision?.truck_id && ` · ${decision.truck_id}`}</summary>
            <p>SLA contractuel : {amount === null ? "Contrat à renseigner" : money(amount)}.
              {" "}Conditionnel : prix du transport × taux déclaré, sous réserve d’une réclamation
              recevable et d’absence d’exclusion. Ce montant n’est pas un versement automatique.</p>
            <p>{decision?.reason ?? "Consulter le motif du chargement archivé."}</p>
            <dl>{decision?.facts.map(fact => <div key={fact.label}>
              <dt>{fact.label}</dt><dd>{fact.value ?? "Non renseigné / non consommé"}</dd>
            </div>)}</dl>
            <p>{decision?.comparison ?? "Pas de comparaison métier archivée."}</p>
            {decision?.search_truncated && <p>Recherche bornée : alternatives non exhaustives.</p>}
          </details>;
        })}
      </details>;
    })}</div>
  </details>;
}
