"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const storageKey = "r4t-network-decisions-v1";
  const labels = {feasible: "Faisable sur le modèle", infeasible: "Non faisable", conditional: "Conditionnel"};
  const outcomes = {retain: "Retenu pour étude", reject: "Rejeté", revise: "À réviser"};
  const number = new Intl.NumberFormat("fr-FR", {maximumFractionDigits: 3});
  const date = new Intl.DateTimeFormat("fr-FR", {dateStyle: "short", timeStyle: "short", timeZone: "Europe/Paris"});
  let comparison = null;
  let dirty = true;
  let busy = false;
  let localDecisionsEnabled = false;

  function node(tag, text, className) {
    const result = document.createElement(tag);
    if (text !== undefined) result.textContent = text;
    if (className) result.className = className;
    return result;
  }
  const fmt = value => value === null || value === undefined ? "Non défini / incomplet" : number.format(Number(value));
  const when = value => date.format(new Date(value));
  function message(id, text) {
    $(id).textContent = text;
    $(id).hidden = !text;
  }
  function scrollTable(headers, rows, caption) {
    const wrapper = node("div", undefined, "table-scroll");
    wrapper.tabIndex = 0;
    wrapper.setAttribute("role", "region");
    wrapper.setAttribute("aria-label", caption);
    const table = node("table");
    table.append(node("caption", caption));
    const head = node("thead");
    const header = node("tr");
    headers.forEach(text => {
      const th = node("th", text);
      th.scope = "col";
      header.append(th);
    });
    head.append(header);
    table.append(head);
    const body = node("tbody");
    rows.forEach(values => {
      const row = node("tr");
      values.forEach(text => row.append(node("td", text)));
      body.append(row);
    });
    table.append(body);
    wrapper.append(table);
    return wrapper;
  }
  function list(parent, values) {
    const ul = node("ul");
    values.forEach(value => ul.append(node("li", value)));
    parent.append(ul);
  }
  function renderDetails(result) {
    const detail = node("details");
    detail.append(node("summary", `${result.id} — ${result.label} · ${labels[result.feasibility]} · ${result.issues.length} contrôle(s) signalé(s)`));
    detail.append(node("p", result.description));
    if (!result.comparison_eligible) detail.append(node("p", `${result.comparison_reason}. Les totaux restent diagnostiques, sans gain à service équivalent.`, "conditional"));
    detail.append(node("p", `Coûts : ${fmt(result.fixed_cost_eur)} € fixes pour les véhicules activés + kilomètres × 0,80 € (carburant inclus, non ajouté une seconde fois) + ${result.handling_count} transferts × 0,25 € = ${fmt(result.cost_eur)} € couverts.`));
    if (result.issues.length) list(detail, result.issues.map(issue => `${issue.level === "hard" ? "Contrainte violée" : "Inconnu"} · ${issue.code} : ${issue.message}`));
    else detail.append(node("p", "Aucune violation des contraintes déclarées. Cela ne démontre ni sécurité physique ni faisabilité routière réelle.", "feasible"));
    detail.append(scrollTable(
      ["Trajet / véhicule", "Origine → destination", "Départ → arrivée (Paris)", "Charge kg / m³", "Colis / vide", "km", "Facteur kgCO₂e/véh-km", "kgCO₂e", "Coût km (€)"],
      result.trips.map(trip => [
        `${trip.id} / ${trip.vehicle_id}`, `${trip.origin} → ${trip.destination}`,
        `${when(trip.departure)} → ${when(trip.arrival)}`,
        `${fmt(trip.mass_kg)} / ${fmt(trip.volume_m3)}`,
        trip.empty ? "VIDE — compté" : `${trip.parcel_ids.length} colis`,
        fmt(trip.km), fmt(trip.normalized_factor_kg), fmt(trip.emissions_kgco2e), fmt(trip.cost_eur),
      ]),
      `Détail des trajets ${result.id} — émissions = km × facteur normalisé, vides inclus`,
    ));
    detail.append(node("p", "Allocation indicative des trajets chargés au prorata des masses ; résidu d'arrondi réconcilié sur le dernier identifiant. Les émissions à vide restent non allouées. Le détail exact est dans la réponse API ; ce n'est pas une émission marginale par colis.", "muted"));
    const exceptions = result.parcels.filter(parcel => parcel.status !== "on_time");
    if (exceptions.length) {
      detail.append(node("h3", "Retards, non-servis et service non évaluable"));
      list(detail, exceptions.map(parcel => `${parcel.id} — ${{late: "En retard", unserved: "Non servi", unknown: "Inconnu"}[parcel.status]} : ${parcel.reasons.join(" ; ")}`));
    }
    return detail;
  }
  function renderAssumptions(study) {
    const target = $("assumptions");
    target.replaceChildren();
    target.append(node("p", `${study.id} · ${study.version} · calculateur ${comparison.calculator_version}`));
    target.append(node("p", `Révision des résultats : ${comparison.revision}`));
    target.append(node("p", `SHA-256 des entrées : ${comparison.input_hash}`));
    target.append(node("p", `Coût : ${study.cost_scope}. Carbone : transport uniquement en CO₂e. Fenêtres et capacités de traitement (colis distincts/horizon) sont des hypothèses synthétiques, pas des données d'exploitation.`));
    list(target, study.factors.map(factor => `${factor.id} · ${factor.version} · ${factor.value} ${factor.unit} · ${factor.scope} · ${factor.activity} · SYNTHÉTIQUE · ${factor.source} · ${factor.geography} · ${factor.period}`));
    list(target, study.exclusions);
    target.append(scrollTable(
      ["Nœud", "Type", "Ouverture → fermeture (Paris)", "Capacité / horizon", "Transfert (min)"],
      study.nodes.map(item => [item.id, item.label, `${when(item.open_at)} → ${when(item.close_at)}`, item.handling_capacity ?? "Inconnue", item.transfer_minutes]),
      "Nœuds fictifs — six dépôts et deux destinations",
    ));
    target.append(scrollTable(
      ["Matrice orientée", "km", "Méthode / version", "Provenance"],
      study.distances.map(item => [`${item.origin} → ${item.destination}`, fmt(item.km), `${item.method} / ${item.version}`, item.source]),
      "Distances fictives, jamais présentées comme des trajets routiers",
    ));
    target.append(scrollTable(
      ["Colis", "Origine → destination", "kg / m³", "Disponible (Paris)", "Échéance initiale (Paris)"],
      study.scenarios[0].demand.map(item => [item.id, `${item.origin} → ${item.destination}`, `${fmt(item.mass_kg)} / ${fmt(item.volume_m3)}`, when(item.available_at), when(item.deadline)]),
      "Demande commune aux trois scénarios, identifiants, masses et échéances inchangés",
    ));
  }
  function render() {
    const body = $("comparison").querySelector("tbody");
    body.replaceChildren();
    $("scenario-details").replaceChildren();
    $("scenario-choice").replaceChildren();
    comparison.evaluations.forEach(result => {
      const notComparable = result.comparison_reason || "Non comparable — scénario non admissible";
      const row = node("tr");
      const title = node("th", `${result.id} · ${result.label}`);
      title.scope = "row";
      row.append(title);
      row.append(node("td", labels[result.feasibility], result.feasibility));
      [
        `${result.on_time_count} / ${result.demand_count} (${fmt(result.service_percent)} %)`,
        `${result.served_count} / ${result.late_count} / ${result.unserved_count} / ${result.unknown_count}`,
        `${fmt(result.km)} / ${fmt(result.empty_km)}`,
        result.emissions_kgco2e === null ? `INCOMPLET · sous-total connu ${fmt(result.known_emissions_kgco2e)}` : fmt(result.emissions_kgco2e),
        result.comparison_eligible ? fmt(result.intensity_kgco2e_per_served) : notComparable,
        fmt(result.cost_eur),
        result.comparison_eligible
          ? `${fmt(result.emissions_saving_kgco2e)} / ${fmt(result.emissions_saving_percent)} %` : notComparable,
        result.comparison_eligible ? fmt(result.intensity_saving_kgco2e) : notComparable,
        result.comparison_eligible ? fmt(result.cost_saving_eur) : notComparable,
      ].forEach(text => row.append(node("td", text)));
      body.append(row);
      $("scenario-details").append(renderDetails(result));
      const option = node("option", `${result.id} · ${result.label}`);
      option.value = result.id;
      $("scenario-choice").append(option);
    });
    const horizon = comparison.study.scenarios[0].horizon;
    $("horizon").textContent = `Horizon commun : ${when(horizon.start)} → ${when(horizon.end)} (${horizon.timezone}) · 24 colis · 960 kg · 4,8 m³.`;
    $("revision").textContent = `Révision ${comparison.revision.slice(0, 12)}`;
    renderAssumptions(comparison.study);
    $("results").hidden = false;
    renderHistory();
    decisionAvailability();
  }
  function decisionAvailability() {
    const ready = localDecisionsEnabled && Boolean(comparison) && !dirty && !busy;
    ["scenario-choice", "outcome", "rationale"].forEach(id => { $(id).disabled = !ready; });
    const selected = comparison?.evaluations.find(item => item.id === $("scenario-choice").value);
    const canRetain = selected?.decision_eligible ?? false;
    $("outcome").querySelector('[value="retain"]').disabled = !canRetain;
    const invalid = $("outcome").value === "retain" && !canRetain;
    $("save-decision").disabled = !ready || invalid;
    $("decision-help").textContent = !ready
      ? "Recalculer les hypothèses courantes avant toute décision."
      : canRetain ? "Étude complète sur ce modèle ; décision simulée possible, sans recommandation automatique."
      : "Retenir est interdit : contrainte violée, service incomplet ou hypothèse non évaluable. Rejeter ou demander une révision reste possible.";
  }
  function readHistory() {
    const records = JSON.parse(localStorage.getItem(storageKey) || "[]");
    if (!Array.isArray(records) || records.some(record =>
      !record || typeof record.revision !== "string" || typeof record.scenario !== "string"
      || typeof record.rationale !== "string" || typeof record.at !== "string"
      || !Number.isFinite(Date.parse(record.at)) || !Object.hasOwn(outcomes, record.outcome)
      || !record.snapshot || typeof record.snapshot !== "object"
    )) throw new Error("Historique local illisible : conservé sans écrasement. Effacer explicitement cette clé dans les outils du navigateur si nécessaire.");
    return records;
  }
  function renderHistory() {
    const target = $("history");
    target.replaceChildren();
    if (!localDecisionsEnabled) return;
    try {
      const records = readHistory();
      message("storage-error", "");
      if (!records.length) target.append(node("li", "Aucune décision simulée dans ce navigateur."));
      records.slice().reverse().forEach(record => {
        const li = node("li");
        li.append(node("strong", `${outcomes[record.outcome]} · ${record.scenario} · ${when(record.at)}`));
        li.append(node("p", record.rationale));
        const revisionLabel = record.revision !== comparison?.revision
          ? "Autre révision — ne vaut pas décision courante"
          : dirty ? "Révision précédente — hypothèses modifiées, recalcul nécessaire" : "Révision courante";
        li.append(node("p", `${revisionLabel} · ${record.revision}`, "muted"));
        li.append(node("p", `Instantané : ${fmt(record.snapshot.emissions_kgco2e)} kgCO₂e · ${fmt(record.snapshot.cost_eur)} € · ${record.snapshot.on_time_count} à l'échéance. Acteur fictif : décideur de démonstration.`, "muted"));
        target.append(li);
      });
    } catch (error) {
      message("storage-error", `Historique indisponible : ${error.message}`);
    }
  }
  async function calculate(parameters) {
    if (busy) return;
    busy = true;
    dirty = true;
    $("calculate").disabled = true;
    $("parameters").querySelectorAll("input, select").forEach(control => { control.disabled = true; });
    decisionAvailability();
    message("error", "");
    $("decision-status").textContent = "";
    $("status").textContent = "Calcul des trois scénarios sur le même instantané…";
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch("/network-demo/comparison", parameters ? {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(parameters), signal: controller.signal,
      } : {signal: controller.signal});
      if (!response.ok) {
        const error = await response.json();
        const detail = Array.isArray(error.detail)
          ? error.detail.map(item => `${item.loc.join(".")} : ${item.msg}`).join(" ; ")
          : error.detail || `HTTP ${response.status}`;
        throw new Error(detail);
      }
      comparison = await response.json();
      dirty = false;
      render();
      $("status").textContent = "Trois scénarios recalculés. Aucun résultat n'est une recommandation automatique.";
    } catch (error) {
      dirty = true;
      message("error", `Calcul refusé ou indisponible : ${error.name === "AbortError" ? "délai de 15 secondes dépassé" : error.message}. Aucun repli implicite.`);
      $("status").textContent = "Aucun nouveau résultat valide. Les éventuels résultats précédents ne couvrent pas les hypothèses saisies.";
    } finally {
      clearTimeout(timer);
      busy = false;
      $("calculate").disabled = false;
      $("parameters").querySelectorAll("input, select").forEach(control => { control.disabled = false; });
      decisionAvailability();
    }
  }
  $("parameters").addEventListener("input", () => {
    dirty = true;
    $("decision-status").textContent = "";
    $("status").textContent = "Hypothèses modifiées : résultats précédents périmés, recalcul nécessaire.";
    renderHistory();
    decisionAvailability();
  });
  $("parameters").addEventListener("submit", event => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    values.consolidation_delay_hours = Number(values.consolidation_delay_hours);
    calculate(values);
  });
  $("scenario-choice").addEventListener("change", decisionAvailability);
  $("outcome").addEventListener("change", decisionAvailability);
  $("decision").addEventListener("submit", event => {
    event.preventDefault();
    if (!localDecisionsEnabled || !comparison || dirty || busy) return;
    $("decision-status").textContent = "";
    const selected = comparison.evaluations.find(item => item.id === $("scenario-choice").value);
    const outcome = $("outcome").value;
    const rationale = $("rationale").value.trim();
    if (!selected || (outcome === "retain" && !selected.decision_eligible) || rationale.length < 5) {
      $("decision-status").textContent = "Décision refusée : scénario non éligible ou justification trop courte.";
      return;
    }
    try {
      const records = readHistory();
      records.push({
        revision: comparison.revision, input_hash: comparison.input_hash,
        calculator_version: comparison.calculator_version,
        scenario: selected.id, outcome, rationale, at: new Date().toISOString(),
        actor: "Décideur fictif", snapshot: selected, factors: comparison.study.factors,
      });
      localStorage.setItem(storageKey, JSON.stringify(records));
      $("decision-status").textContent = "Décision simulée enregistrée dans ce navigateur pour cette révision uniquement.";
      $("rationale").value = "";
      renderHistory();
    } catch (error) {
      message("storage-error", `Enregistrement refusé : ${error.message}. Aucune décision annoncée comme sauvegardée.`);
    }
  });
  window.addEventListener("storage", event => {
    if (event.key === storageKey) renderHistory();
  });
  async function start() {
    try {
      const response = await fetch("/config");
      if (!response.ok) throw new Error(`Configuration HTTP ${response.status}`);
      const config = await response.json();
      localDecisionsEnabled = config.network_local_decisions === true;
      $("decision-panel").hidden = !localDecisionsEnabled;
      $("decision-notice").hidden = localDecisionsEnabled;
      await calculate();
    } catch (error) {
      message("error", `Simulation indisponible : ${error.message}. Aucun repli implicite.`);
      $("status").textContent = "Configuration non chargée ; aucun calcul ni enregistrement.";
    }
  }
  start();
})();
