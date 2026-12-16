import type { Parcel, SimulationPlan } from "./api";

export function contractAmount(parcel: Pick<Parcel, "revenue_cents" | "sla_refund_percent">) {
  if (!Number.isSafeInteger(parcel.revenue_cents) || parcel.revenue_cents < 0 ||
      parcel.sla_refund_percent == null) return null;
  return Math.floor((parcel.revenue_cents * parcel.sla_refund_percent + 50) / 100);
}
const money = (value: number) => new Intl.NumberFormat("fr-FR", {
  style: "currency", currency: "EUR",
}).format(value / 100);

export function ParcelContracts({ plan }: { plan: SimulationPlan }) {
  return <details className="panel" aria-label="Montants contractuels SLA">
    <summary>SLA contractuel · montant par colis</summary>
    <p>Prix du transport × taux contractuel déclaré, arrondi au centime.
      Les conditions restent séparées : retard recevable, réclamation et absence d’exclusion.
      Ce montant n’est ni une probabilité de retard, ni un versement automatique.</p>
    <div className="table-wrap"><table><caption>Montants contractuels par colis</caption>
      <thead><tr><th>Colis</th><th>Montant contractuel</th><th>Base du contrat</th></tr></thead>
      <tbody>{plan.request.parcels.map(parcel => {
        const amount = contractAmount(parcel);
        return <tr key={parcel.id}><td>{parcel.id}</td>
          <td>{amount === null ? "Contrat à renseigner" : money(amount)}</td>
          <td>{amount === null ? "Prix ou taux contractuel manquant"
            : `${money(parcel.revenue_cents)} × ${parcel.sla_refund_percent} %`}</td></tr>;
      })}</tbody></table></div>
  </details>;
}
