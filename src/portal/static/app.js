"use strict";
let config, token, identity, selected, poll, authClient, account, map, mapReady = false;
let mapSource, markerLayer, routeLayer;
let sessionGeneration = 0, detailRequest = 0, switching = false;
let clientMap;
let selectedClaim, claimRequest = 0;
let selectedReceipt, receiptRequest = 0, receiptOffset = 0;
let selectedQuality, qualityRequest = 0, qualityOffset = 0;
let scanAttempt = 0, scanStream;
const scanFormats = ["qr_code", "code_128", "ean_13", "data_matrix"];
let sessionController = new AbortController();
const photoUrls = new Set();
const profiles = [
  ["client", "Client", "Suivre mon colis", "Client"],
  ["expediteur", "Expéditeur", "Suivre mes envois", "Sender"],
  ["atelier", "Atelier", "Contrôler et préparer", "Workshop"],
  ["chauffeur", "Chauffeur", "Charger et livrer", "Driver"],
  ["superviseur", "Superviseur", "Piloter les opérations", "Tour"],
  ["support", "Support", "Suivre les incidents", "Support"],
];
const pendingProposals = new Map();
const truckMarkers = new Map();
const libraries = new Map();
function loadLibrary(url) {
  if (!libraries.has(url)) libraries.set(url, new Promise((resolve, reject) => {
    const script = document.createElement("script"); script.src = url;
    script.onload = resolve;
    script.onerror = () => { libraries.delete(url); script.remove(); reject(new Error("Bibliothèque externe indisponible")); };
    document.head.append(script);
  }));
  return libraries.get(url);
}
const el = id => document.getElementById(id);
const node = (tag, text, className) => {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
};
const date = value => value ? new Date(value).toLocaleString("fr-FR") : "Non calculable";
const dueDate = value => value ? `${new Date(value).toLocaleDateString("fr-FR", { timeZone: "Europe/Paris", weekday: "long", day: "numeric", month: "long", year: "numeric" })} (présentation au plus tard ce jour)` : "Non calculable";
const message = text => {
  el("message").textContent = text;
  if (text) el("message").scrollIntoView({ block: "nearest", behavior: "smooth" });
};
function clearPhotoUrls() {
  photoUrls.forEach(url => URL.revokeObjectURL(url)); photoUrls.clear();
}
function setView(view) {
  el("workspace").dataset.view = view;
  for (const item of el("mobile-nav").querySelectorAll("button"))
    if (item.dataset.view === view) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
}
function updateWorkshopNavigation() {
  const allowed = identity?.roles.some(role => ["Workshop", "Driver", "Tour"].includes(role));
  const visible = Boolean(config.loading_workshop_url && allowed);
  el("loading-workshop").hidden = !visible;
  const link = el("loading-workshop-link");
  if (visible) {
    const destination = new URL(config.loading_workshop_url);
    destination.searchParams.set("from", "portal");
    link.href = destination.href;
  }
  else link.removeAttribute("href");
}
function resetSession() {
  sessionGeneration++; detailRequest++;
  claimRequest++; selectedClaim = undefined;
  receiptRequest++; selectedReceipt = undefined; receiptOffset = 0;
  qualityRequest++; selectedQuality = undefined; qualityOffset = 0;
  sessionController.abort(); sessionController = new AbortController();
  clearInterval(poll); clearPhotoUrls(); pendingProposals.clear();
  disposeClientMap();
  document.querySelectorAll("dialog[data-proof-dialog]").forEach(dialog => dialog.close());
  closeScanner(); el("scan-open").hidden = true;
  token = identity = selected = undefined;
  el("declaration").hidden = true; el("declaration").open = false;
  el("parcel-declaration").reset(); delete el("parcel-declaration").dataset.eventId;
  updateWorkshopNavigation();
  el("parcels").replaceChildren(); delete el("parcels").dataset.snapshot;
  el("detail").replaceChildren(node("h2", "Dossier du colis"), node("p", "Ouvrez un colis pour commencer."));
  delete el("detail").dataset.snapshot; delete el("detail").dataset.version;
  el("metrics").replaceChildren(); el("routes").replaceChildren(); el("network").replaceChildren();
  el("claims").hidden = true; el("claim-list").replaceChildren(); el("claim-detail").replaceChildren();
  el("receipts").hidden = true; el("receipts").open = false;
  el("receipt-list").replaceChildren(); el("receipt-detail").replaceChildren();
  delete el("receipt-list").dataset.snapshot; delete el("receipt-detail").dataset.snapshot;
  el("receipt-create").reset(); delete el("receipt-create").dataset.eventId;
  el("quality").hidden = true; el("quality").open = false;
  el("quality-list").replaceChildren(); el("quality-detail").replaceChildren();
  delete el("quality-list").dataset.snapshot; delete el("quality-detail").dataset.snapshot;
  delete el("quality-detail").dataset.version;
  el("quality-create").reset(); delete el("quality-create").dataset.eventId;
  el("quality-new").open = false;
  if (map) map.dispose();
  truckMarkers.clear();
  map = undefined; mapReady = false; el("map").replaceChildren();
  el("fleet").hidden = true; el("fleet-tab").hidden = true;
  el("workspace").hidden = true; el("login").hidden = false; el("logout").hidden = true;
  el("profile-switch").value = ""; setView("parcels");
  if (config.local) el("space").textContent = "Démo colis";
}
async function responseFor(service, path, body, method) {
  const generation = sessionGeneration, signal = sessionController.signal;
  if (authClient && account) {
    const result = await authClient.acquireTokenSilent({
      account, scopes: [`api://${config.audience}/access_as_user`],
    });
    token = result.accessToken;
  }
  const response = await fetch((config[service] || "") + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    signal,
  });
  if (generation !== sessionGeneration) throw new DOMException("Profil modifié", "AbortError");
  if (!response.ok) {
    if (response.status === 401 && config.auth_mode === "password" && token && path !== "/identity/login") {
      resetSession();
    }
    const payload = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }));
    const detail = payload.detail ?? payload.message ?? `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response;
}
async function request(...args) {
  const generation = sessionGeneration;
  const result = await (await responseFor(...args)).json();
  if (generation !== sessionGeneration) throw new DOMException("Profil modifié", "AbortError");
  return result;
}
async function switchProfile(name) {
  if (!name || switching) return;
  switching = true;
  const previous = token;
  resetSession(); message("");
  el("profile-switch").disabled = true; el("profiles").inert = true;
  try {
    const response = await fetch(`/demo/session/${encodeURIComponent(name)}`, {
      method: "POST", signal: sessionController.signal,
      headers: previous ? { Authorization: `Bearer ${previous}` } : {},
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || "Changement de profil impossible");
    }
    token = (await response.json()).access_token;
    await connected();
  } catch (error) {
    resetSession(); throw error;
  } finally {
    switching = false; el("profile-switch").disabled = false; el("profiles").inert = false;
  }
}
async function showProof(parcelId, proofId) {
  const response = await responseFor("operations", `/operations/parcels/${encodeURIComponent(parcelId)}/proofs/${encodeURIComponent(proofId)}`);
  const url = URL.createObjectURL(await response.blob());
  const dialog = node("dialog"), image = node("img");
  dialog.dataset.proofDialog = "true";
  image.src = url; image.alt = `Preuve enregistrée pour ${parcelId}`;
  image.style.cssText = "display:block;max-width:80vw;max-height:70vh";
  dialog.append(image, button("Fermer la preuve", () => dialog.close()));
  dialog.onclose = () => { URL.revokeObjectURL(url); dialog.remove(); };
  document.body.append(dialog); dialog.showModal();
}
async function act(action) {
  message("");
  try { await action(); } catch (error) { if (error.name !== "AbortError") message(error.message); }
}
function button(text, fn) {
  const result = node("button", text);
  result.type = "button";
  result.onclick = () => act(async () => {
    result.disabled = true;
    try { await fn(); } finally { result.disabled = false; }
  });
  return result;
}
async function connected() {
  identity = await request("tracking", "/tracking/whoami");
  updateWorkshopNavigation();
  el("login").hidden = true; el("workspace").hidden = false; el("logout").hidden = false;
  const profile = profiles.find(p => identity.roles.includes(p[3]));
  el("identity").textContent = profile ? `ESPACE ${profile[1].toUpperCase()}` : "MON ESPACE";
  if (config.local) el("space").textContent = profile?.[1] || "Démo colis";
  el("workspace-title").textContent = profile?.[2] || "Mes colis";
  el("profile-switch").value = profile?.[0] || "";
  el("fleet-tab").hidden = !identity.roles.some(r => ["Tour", "Support"].includes(r));
  el("claims").hidden = !identity.roles.some(r => ["Tour", "Support"].includes(r));
  el("receipts").hidden = !identity.roles.some(r => ["Tour", "Workshop"].includes(r));
  el("quality").hidden = !identity.roles.some(r => ["Tour", "Support"].includes(r));
  el("scan-open").hidden = !identity.roles.some(r => ["Workshop", "Driver", "Tour"].includes(r));
  el("declaration").hidden = !identity.roles.some(r => ["Workshop", "Tour"].includes(r));
  setView("parcels");
  if (poll) clearInterval(poll);
  await refresh();
  poll = setInterval(() => act(() => refresh(true)), 10000);
}
el("declaration").addEventListener("toggle", () => {
  if (!el("declaration").open || !identity) return;
  act(async () => {
    const options = await request("operations", "/operations/declaration-options");
    const form = el("parcel-declaration");
    for (const [name, values] of [
      ["warehouse", options.warehouses.map(value => [value, value])],
      ["tour", options.routes.map(value => [value.id, `${value.id} · ${value.truck}`])],
    ]) {
      const select = form.elements.namedItem(name);
      select.replaceChildren(...values.map(([value, label]) => {
        const option = node("option", label); option.value = value; return option;
      }));
    }
    if (!options.warehouses.length || !options.routes.length)
      throw new Error("Un atelier autorisé et une tournée existante sont nécessaires.");
  });
});
el("parcel-declaration").addEventListener("input", () => {
  delete el("parcel-declaration").dataset.eventId;
});
el("parcel-declaration").addEventListener("submit", event => {
  event.preventDefault();
  act(async () => {
    const form = event.target, submit = form.querySelector("button");
    if (submit.disabled) return;
    submit.disabled = true;
    try {
      form.dataset.eventId ||= crypto.randomUUID();
      const data = Object.fromEntries(new FormData(form));
      const result = await request("operations", "/operations/parcels", {
        ...data, event_id: form.dataset.eventId,
      });
      form.reset(); delete form.dataset.eventId;
      el("declaration").open = false;
      selected = result.id;
      await refresh(); setView("detail"); el("detail").focus();
      message(`Colis ${result.id} déclaré. Réceptionnez-le puis contrôlez-le avant la sortie vers sa tournée.`);
    } finally { submit.disabled = false; }
  });
});
async function refresh(preserveForm = false) {
  const parcels = await request("tracking", "/tracking/parcels");
  el("metrics").replaceChildren(...[
    [parcels.length, "colis visibles"], [parcels.filter(p => p.blocked).length, "remises bloquées"],
    [parcels.filter(p => p.exceptions.some(e => e.status !== "Résolu")).length, "dossiers avec action"],
  ].map(([value, label]) => {
    const box = node("div", undefined, "metric");
    box.append(node("strong", String(value)), node("span", label)); return box;
  }));
  const parcelList = el("parcels"), signature = JSON.stringify(parcels);
  if (parcelList.dataset.snapshot !== signature) {
    parcelList.dataset.snapshot = signature;
    parcelList.replaceChildren(...parcels.map(parcel => {
      const card = button("", async () => {
        await detail(parcel.id);
        if (selected === parcel.id) { setView("detail"); el("detail").focus({ preventScroll: true }); window.scrollTo({ top: 0 }); }
      });
      card.className = "parcel";
      card.dataset.parcel = parcel.id;
      const heading = node("div", undefined, "parcel-heading");
      heading.append(node("strong", parcel.id), node("span", parcel.stage, "parcel-stage"));
      card.append(heading,
        node("span", parcel.blocked ? "Remise interdite" : parcel.condition, `badge ${parcel.blocked ? "blocked" : ""}`),
        node("p", parcel.next_action));
      return card;
    }));
  }
  if (!parcels.length) parcelList.replaceChildren(node("p", identity.roles.includes("Driver")
    ? "Aucun colis attendu. Ils apparaîtront ici lorsque l'atelier validera une sortie sur votre tournée."
    : "Aucun colis dans votre périmètre.", "muted"));
  if (selected && !parcels.some(p => p.id === selected)) {
    selected = undefined; clearPhotoUrls(); disposeClientMap();
    el("detail").replaceChildren(node("h2", "Dossier indisponible"), node("p", "Ce colis ne fait plus partie de votre périmètre."));
  }
  if (selected) await detail(selected, preserveForm);
  if (identity.roles.some(r => ["Tour", "Support"].includes(r))) await refreshClaims(preserveForm);
  if (identity.roles.some(r => ["Tour", "Support"].includes(r))) await refreshQuality(preserveForm);
  if (identity.roles.some(r => ["Tour", "Support"].includes(r))) await fleet();
  if (identity.roles.some(r => ["Tour", "Workshop"].includes(r))) await refreshReceipts();
}
const qualityStates = {
  reported: "Signalé", investigating: "Cause à instruire", planned: "Action et critère décidés",
  executed: "Action effectuée — efficacité non démontrée", verification_failed: "Contrôle échoué — réévaluation requise",
  verified: "Efficacité déclarée réussie", closed: "Clos localement",
};
async function refreshQuality(preserveForm = false) {
  const generation = sessionGeneration;
  try {
    const result = await request("operations", `/operations/quality/cases?limit=20&offset=${qualityOffset}`);
    const list = el("quality-list"), snapshot = JSON.stringify(result);
    if (list.dataset.snapshot !== snapshot) {
      list.dataset.snapshot = snapshot;
      list.replaceChildren(...result.items.map(item => button(
        `${item.parcel_id} · ${qualityStates[item.status]} · ${item.owner} · ${item.next_action}`,
        async () => { await qualityDetail(item.id); el("quality-detail").focus(); },
      )));
      if (!result.items.length) list.append(node("p", "Aucun écart visible sur cette page. Zéro habilitation = aucune visibilité."));
    }
    el("quality-previous").disabled = qualityOffset === 0;
    el("quality-next").disabled = qualityOffset >= 10000 || result.items.length < 20;
    if (selectedQuality) await qualityDetail(selectedQuality, preserveForm);
  } catch (error) {
    if (generation === sessionGeneration) {
      qualityRequest++;
      el("quality-list").replaceChildren(); delete el("quality-list").dataset.snapshot;
      el("quality-detail").replaceChildren(); delete el("quality-detail").dataset.snapshot;
      delete el("quality-detail").dataset.version; selectedQuality = undefined;
    }
    throw error;
  }
}
async function qualityDetail(id, preserveForm = false) {
  const revision = ++qualityRequest, target = el("quality-detail");
  selectedQuality = id;
  let item;
  try { item = await request("operations", `/operations/quality/cases/${encodeURIComponent(id)}`); }
  catch (error) {
    if (revision === qualityRequest) {
      target.replaceChildren(); delete target.dataset.snapshot; selectedQuality = undefined;
      delete target.dataset.version;
    }
    throw error;
  }
  if (revision !== qualityRequest) return;
  const snapshot = JSON.stringify(item);
  if (target.dataset.snapshot === snapshot) return;
  if (preserveForm && target.dataset.version === String(item.version) && target.contains(document.activeElement)) return;
  target.dataset.snapshot = snapshot;
  target.dataset.version = item.version;
  target.replaceChildren(node("h3", `Écart ${item.id} · ${qualityStates[item.status]} · v${item.version}`),
    node("p", item.finding), node("p", `Périmètre : ${item.scope}`),
    node("p", `Propriétaire : ${item.owner} · échéance déclarée : ${date(item.due_at)}`),
    node("p", `Prochaine action : ${item.next_action}`), node("p", item.limits, "help"),
    node("p", "Séparation imposée en démo : le contrôleur doit être distinct de l'auteur de l'action. Clôture réservée à ce contrôleur."));
  const facts = node("dl", undefined, "quality-facts");
  for (const [label, value] of [
    ["Source serveur", `${item.source.kind} : ${item.source.id}${item.source.version ? ` · v${item.source.version}` : ""}`],
    ["Hypothèse de cause (à instruire)", item.cycle.hypothesis],
    ["Action corrective décidée", item.cycle.corrective_action],
    ["Critère d'efficacité prédéfini", item.cycle.criterion],
    ["Auteur de l'action effectuée", item.cycle.executed_by],
    ["Faits de traitement déclarés", item.cycle.execution_note],
    ["Contrôleur distinct", item.cycle.verified_by],
    ["Résultat du contrôle", ({ unknown: "Inconnu / non concluant", failed: "Échoué", passed: "Réussi — déclaration humaine sourcée" })[item.cycle.outcome]],
    ["Faits de contrôle déclarés", item.cycle.verification_note],
    ["Motif de réouverture / récurrence", item.cycle.reason],
  ]) if (value) facts.append(node("dt", label), node("dd", value));
  target.append(facts);
  const sourceDetails = node("details");
  sourceDetails.append(node("summary", "Références serveur et instantanés audités"),
    node("pre", JSON.stringify({ source: item.source, cycle: item.cycle }, null, 2)));
  target.append(sourceDetails);
  const form = node("form"); form.className = "quality-form";
  function field(title, name, multiline = false) {
    const label = node("label", title), input = node(multiline ? "textarea" : "input");
    input.name = name; input.required = true; input.maxLength = name === "next_action" ? 500 : 1000;
    label.append(input); form.append(label); return input;
  }
  const actionLabel = node("label", "Étape humaine"), action = node("select"); action.name = "action";
  for (const [value, title] of [
    ["investigate", "Instruire une hypothèse (pas une accusation)"], ["plan", "Définir action et critère AVANT exécution"],
    ["execute", "Enregistrer l'action effectuée"], ["verify", "Contrôler l'efficacité distinctement"],
    ["close", "Clôturer localement (contrôle réussi requis)"], ["reopen", "Rouvrir / récurrence / réévaluer"],
  ]) { const option = node("option", title); option.value = value; action.append(option); }
  action.value = { reported: "investigate", investigating: item.cycle.hypothesis ? "plan" : "investigate", planned: "execute", executed: "verify",
    verification_failed: "reopen", verified: "close", closed: "reopen" }[item.status];
  actionLabel.append(action); form.append(actionLabel);
  field("Faits / motif de cette décision", "note", true);
  field("Prochaine action explicite (y compris après clôture)", "next_action");
  const hypothesis = field("Hypothèse de cause à instruire", "hypothesis", true);
  const corrective = field("Action corrective décidée", "corrective_action", true);
  const criterion = field("Critère d'efficacité prédéfini et observable", "criterion", true);
  const evidenceLabel = node("label", "Événement / preuve serveur du même colis (support de la déclaration humaine)");
  const evidence = node("select"); evidence.name = "evidence"; evidence.required = true;
  const empty = node("option", "Choisir une référence serveur"); empty.value = ""; evidence.append(empty);
  for (const ref of item.available_evidence) {
    const option = node("option", `${ref.kind} · ${ref.id} · ${ref.action || ref.purpose}`);
    option.value = JSON.stringify({ kind: ref.kind, id: ref.id }); evidence.append(option);
  }
  evidenceLabel.append(evidence); form.append(evidenceLabel);
  const outcomeLabel = node("label", "Résultat du contrôle selon le critère prédéfini"), outcome = node("select");
  outcome.name = "outcome";
  for (const [value, title] of [["unknown", "Inconnu / non concluant"], ["failed", "Échoué"], ["passed", "Réussi (déclaration humaine sourcée)"]]) {
    const option = node("option", title); option.value = value; outcome.append(option);
  }
  outcomeLabel.append(outcome); form.append(outcomeLabel);
  function fieldsForAction() {
    for (const [input, enabled] of [[hypothesis, action.value === "investigate"],
      [corrective, action.value === "plan"], [criterion, action.value === "plan"],
      [evidence, ["execute", "verify"].includes(action.value)], [outcome, action.value === "verify"]]) {
      input.disabled = !enabled; input.closest("label").hidden = !enabled;
    }
  }
  action.onchange = fieldsForAction; fieldsForAction();
  const submit = node("button", "Enregistrer l'étape"); submit.type = "submit"; form.append(submit);
  form.oninput = () => { delete form.dataset.eventId; };
  form.onsubmit = event => {
    event.preventDefault();
    act(async () => {
      submit.disabled = true;
      try {
        form.dataset.eventId ||= crypto.randomUUID();
        const values = Object.fromEntries(new FormData(form));
        if (values.evidence) values.evidence = JSON.parse(values.evidence);
        await request("operations", `/operations/quality/cases/${encodeURIComponent(id)}/commands`, {
          ...values, event_id: form.dataset.eventId, expected_version: item.version,
        });
        await refreshQuality();
      } finally { submit.disabled = false; }
    });
  };
  target.append(form);
  const history = node("details"); history.append(node("summary", "Historique auditable (cycles antérieurs conservés)"));
  for (const entry of item.history) history.append(node("pre", JSON.stringify(entry, null, 2)));
  target.append(history);
}
el("quality-create").oninput = () => { delete el("quality-create").dataset.eventId; };
el("quality-create").onsubmit = event => {
  event.preventDefault(); const form = event.currentTarget;
  act(async () => {
    const submit = form.querySelector("button"); submit.disabled = true;
    try {
      form.dataset.eventId ||= crypto.randomUUID();
      const values = Object.fromEntries(new FormData(form));
      const result = await request("operations", "/operations/quality/cases", {
        ...values, due_at: new Date(values.due_at).toISOString(),
        source: { kind: "parcel", id: values.parcel_id }, expected_version: 0, event_id: form.dataset.eventId,
      });
      form.reset(); delete form.dataset.eventId;
      el("quality-new").open = false;
      selectedQuality = result.id; qualityOffset = 0; await refreshQuality();
      el("quality-detail").focus();
    } finally { submit.disabled = false; }
  });
};
el("quality-previous").onclick = () => act(async () => { qualityOffset = Math.max(0, qualityOffset - 20); await refreshQuality(); });
el("quality-next").onclick = () => act(async () => { qualityOffset = Math.min(10000, qualityOffset + 20); await refreshQuality(); });
async function refreshReceipts() {
  const result = await request("operations", `/operations/receipts/manifests?limit=20&offset=${receiptOffset}`);
  const list = el("receipt-list"), snapshot = JSON.stringify(result);
  if (list.dataset.snapshot !== snapshot) {
    list.dataset.snapshot = snapshot;
    list.replaceChildren(...result.items.map(item => button(
      `${item.warehouse} · ${date(item.window_start)} → ${date(item.window_end)} · ${item.status}`,
      async () => { await receiptDetail(item.id); el("receipt-detail").focus(); },
    )));
    if (!result.items.length) list.append(node("p", "Aucun manifeste entièrement visible sur cette page. Une habilitation dépôt explicite est requise.", "muted"));
  }
  el("receipt-previous").disabled = receiptOffset === 0;
  el("receipt-next").disabled = receiptOffset >= 10000;
  if (selectedReceipt) await receiptDetail(selectedReceipt);
}
async function receiptDetail(id) {
  const revision = ++receiptRequest;
  selectedReceipt = id;
  const target = el("receipt-detail");
  let item;
  try {
    item = await request("operations", `/operations/receipts/manifests/${encodeURIComponent(id)}`);
  } catch (error) {
    if (revision === receiptRequest) {
      selectedReceipt = undefined; target.replaceChildren(); delete target.dataset.snapshot;
    }
    throw error;
  }
  if (revision !== receiptRequest) return;
  const snapshot = JSON.stringify(item);
  if (target.dataset.snapshot === snapshot) return;
  target.dataset.snapshot = snapshot;
  const result = item.reconciliation;
  target.replaceChildren(node("h3", `Manifeste ${item.id}`),
    node("p", `${item.warehouse} · ${date(item.window_start)} → ${date(item.window_end)} · ${item.status}`),
    node("p", item.stale ? "INSTANTANÉ PÉRIMÉ — de nouvelles réceptions sont enregistrées."
      : item.closed_at ? "Instantané clôturé conservé séparément des gestes de réception."
      : "Rapprochement ouvert — résultats provisoires avant clôture de la fenêtre."),
    node("p", item.next_action, item.stale ? "alert" : "help"));
  for (const [key, title] of [
    ["expected_received", "Attendus reçus"],
    ["expected_absent", "Attendus absents — pas déclarés perdus"],
    ["unexpected_received", "Reçus inattendus — investigation humaine"],
  ]) {
    const section = node("section"), list = node("ul");
    section.append(node("h3", `${title} (${result[key].length})`));
    for (const reference of result[key]) list.append(node("li", reference));
    section.append(result[key].length ? list : node("p", "Aucun.")); target.append(section);
  }
  target.append(node("p", result.controls), node("p", result.measurements_status),
    node("p", "Poids mesuré : inconnu. Aucun blocage n'est levé.", "help"),
    node("p", item.limits, "help"));
  const evidence = node("details");
  evidence.append(node("summary", "Événements de réception sources"));
  for (const receipt of result.receipts) evidence.append(node("p",
    `${receipt.parcel_id} · ${receipt.event_id} · fait ${date(receipt.occurred_at)} · enregistré ${date(receipt.recorded_at)}`));
  target.append(evidence);
  if (!item.closed_at) {
    const eventId = crypto.randomUUID();
    const close = button("Clôturer l'instantané (aucun refus des réceptions ultérieures)", async () => {
      await request("operations", `/operations/receipts/manifests/${encodeURIComponent(id)}/close`,
        { event_id: eventId, expected_version: item.version });
      await refreshReceipts();
    });
    target.append(close);
  }
}
el("receipt-create").addEventListener("input", () => { delete el("receipt-create").dataset.eventId; });
el("receipt-create").addEventListener("submit", event => {
  event.preventDefault();
  const form = event.currentTarget;
  act(async () => {
    const submit = form.querySelector("button");
    submit.disabled = true;
    try {
      const data = new FormData(form);
      form.dataset.eventId ||= crypto.randomUUID();
      const result = await request("operations", "/operations/receipts/manifests", {
        event_id: form.dataset.eventId, expected_version: 0,
        warehouse: data.get("warehouse"),
        window_start: new Date(data.get("window_start")).toISOString(),
        window_end: new Date(data.get("window_end")).toISOString(),
        expected: data.get("expected").split(/\r?\n/).map(value => value.trim()).filter(Boolean),
      });
      delete form.dataset.eventId; receiptOffset = 0;
      selectedReceipt = result.id; await refreshReceipts();
    } finally { submit.disabled = false; }
  });
});
el("receipt-previous").onclick = () => act(async () => {
  receiptOffset = Math.max(0, receiptOffset - 20); await refreshReceipts();
});
el("receipt-next").onclick = () => act(async () => {
  receiptOffset = Math.min(10000, receiptOffset + 20); await refreshReceipts();
});
async function detail(id, preserveForm = false) {
  const revision = ++detailRequest;
  selected = id;
  const parcel = await request("tracking", `/tracking/parcels/${encodeURIComponent(id)}`);
  if (revision !== detailRequest) return;
  const target = el("detail");
  const snapshot = JSON.stringify(parcel);
  if (preserveForm && target.dataset.snapshot === snapshot) return;
  const previous = preserveForm ? target.querySelector(".action") : null;
  const previousVersion = target.dataset.version;
  if (preserveForm && previousVersion === String(parcel.version) && target.contains(document.activeElement)) return;
  if (!previous) clearPhotoUrls();
  target.dataset.version = String(parcel.version);
  target.dataset.snapshot = snapshot;
  for (const card of el("parcels").querySelectorAll("button")) {
    const active = card.dataset.parcel === id;
    card.classList.toggle("active", active); card.setAttribute("aria-pressed", String(active));
  }
  const back = button("Retour aux colis", () => { setView("parcels"); window.scrollTo({ top: 0 }); });
  back.className = "secondary back";
  target.replaceChildren(back);
  const heading = node("div", undefined, "heading detail-heading");
  heading.append(node("h2", id), node("span", parcel.stage, "badge"));
  target.append(heading);
  const journey = node("section", undefined, "journey");
  journey.append(node("h3", parcel.progress.status));
  const steps = node("ol", undefined, "progress-steps");
  steps.setAttribute("aria-label", "Toutes les étapes du colis");
  parcel.progress.steps.forEach((step, index) => {
    const item = node("li", undefined, `step ${step.state}`);
    if (step.state === "current") item.setAttribute("aria-current", "step");
    item.append(node("span", step.confirmed ? "✓" : String(index + 1), "step-number"),
      node("strong", step.label), node("span", step.detail, "step-detail"));
    steps.append(item);
  });
  journey.append(steps); target.append(journey);
  const keyFacts = node("div", undefined, "key-facts");
  for (const [label, value] of [[parcel.eta_status === "Estimation actualisée" ? "Arrivée estimée" : "Créneau de référence", date(parcel.eta)], ["État du colis", parcel.condition]]) {
    const fact = node("div"); fact.append(node("span", label), node("strong", value)); keyFacts.append(fact);
  }
  target.append(keyFacts);
  if (identity.roles.some(r => ["Client", "Sender"].includes(r))) {
    if (parcel.transport) await deliveryMap(target, parcel);
    else disposeClientMap();
    if (revision !== detailRequest) return;
    if (parcel.delay_claim.available || parcel.delay_claim.request) {
      const claim = node("section", undefined, "claim-card");
      claim.append(node("h3", "Votre demande pour retard"));
      if (parcel.delay_claim.request) {
        claim.append(node("p", `${parcel.delay_claim.request.id} · volet support : ${parcel.delay_claim.request.status}`),
          node("p", parcel.delay_claim.request.next_action, "help"));
        claim.append(node("p", `Indemnisation : ${parcel.delay_claim.request.financial_status} — décision financière humaine toujours attendue, aucun paiement.`, "alert"));
        claim.append(node("p", `Prochaine échéance d'instruction : ${date(parcel.delay_claim.request.due_at)}`));
        if (parcel.delay_claim.request.response) claim.append(node("p", parcel.delay_claim.request.response));
        if (parcel.delay_claim.request.can_confirm_resolution) {
          claim.append(node("p", "Cette confirmation concerne uniquement l'information et la livraison. Elle ne vaut ni décision d'indemnisation ni renonciation à un droit.", "help"),
            button("Confirmer la résolution du volet information / livraison — simulation", async () => {
              await request("operations", `/operations/parcels/${encodeURIComponent(id)}/delay-claim/confirmation`, {
                event_id: crypto.randomUUID(), expected_version: parcel.delay_claim.request.version,
                information_only: true,
              });
              await refresh();
            }));
        }
      } else {
        claim.append(node("p", parcel.delay_claim.basis, "help"),
          button("Demander une indemnisation", async () => {
            await request("operations", `/operations/parcels/${encodeURIComponent(id)}/delay-claim`, {});
            message("Demande transmise au support. Aucun remboursement n'est encore accordé.");
            await refresh();
          }));
      }
      claim.append(node("p", "Le support vérifie le contrat, les exclusions et le payeur du transport.", "help"));
      target.append(claim);
    }
  }
  if (parcel.blocked) target.append(node("p", "Remise interdite : traiter le blocage avant de poursuivre.", "alert"));
  else if (parcel.next_action !== "Poursuivre les opérations autorisées") target.append(node("p", parcel.next_action, "help"));
  const information = node("details"); information.append(node("summary", "Informations du colis"));
  const facts = node("dl", undefined, "facts");
  for (const [label, value] of [
    ["Étape", parcel.stage], ["Contrôle", parcel.condition],
    ["Créneau de référence", date(parcel.reference_eta)], ["Estimation", date(parcel.eta)],
    ["Échéance contractuelle", dueDate(parcel.contract_due)], ["Fiabilité", parcel.eta_status],
    ["Retard prévisionnel", parcel.delay_minutes === null ? "Non calculable" : `${parcel.delay_minutes} min`],
    ["Garde confirmée", parcel.holder || "Information restreinte"],
  ]) { const fact = node("div"); fact.append(node("dt", label), node("dd", value)); facts.append(fact); }
  information.append(facts);
  if (!identity.roles.some(role => ["Client", "Sender"].includes(role))) {
    for (const constraint of parcel.constraints) target.append(node("p", `${constraint.reference} · ${constraint.reason}`, "alert"));
  }
  for (const exception of parcel.exceptions) target.append(node("p", `${exception.kind} · ${exception.status} · ${exception.next_action}`, "alert"));
  const timeline = node("div", undefined, "timeline");
  for (const event of parcel.events) {
    const item = node("div", undefined, "event");
    item.append(node("strong", event.title), node("time", date(event.occurred_at)));
    if (event.data?.proof_id) item.append(button("Consulter la preuve", () => showProof(id, event.data.proof_id)));
    timeline.append(item);
  }
  if (previous) {
    if (previousVersion !== String(parcel.version) && !previous.dataset.stale) {
      previous.querySelectorAll("button").forEach(button => { button.disabled = true; });
      previous.append(node("p", "Dossier modifié. Actualisez avant de valider une opération.", "alert"));
      previous.dataset.stale = "true";
    }
    target.append(previous);
  } else if (identity.roles.some(r => ["Workshop", "Driver", "Tour"].includes(r))) actions(target, parcel);
  const history = node("details");
  history.open = !identity.roles.some(r => ["Workshop", "Driver", "Tour"].includes(r));
  history.append(node("summary", `Historique · ${parcel.events.length} événement(s)`), timeline);
  target.append(information, history);
  return parcel;
}
async function refreshClaims(preserveForm) {
  const cases = await request("operations", "/operations/claims");
  el("claim-list").replaceChildren(...cases.map(item => {
    const card = node("div", undefined, "claim-card");
    card.append(node("strong", `${item.parcel_id} · support : ${item.status}`),
      node("p", `Indemnisation : ${item.financial_status} — décision humaine non prise.`),
      node("p", `${item.assignee ? "Attribuée" : "Non attribuée"} · échéance ${date(item.due_at)}`),
      button("Instruire la réclamation", async () => {
        await claimDetail(item.id);
        el("claim-detail").focus({ preventScroll: true });
        el("claim-detail").scrollIntoView({ block: "start" });
      }));
    return card;
  }));
  if (!cases.length) el("claim-list").append(node("p", "Aucune réclamation dans votre périmètre explicitement habilité."));
  if (selectedClaim && !cases.some(item => item.id === selectedClaim)) {
    selectedClaim = undefined; claimRequest++;
    el("claim-detail").replaceChildren(node("p", "Réclamation indisponible dans votre périmètre."));
  }
  if (selectedClaim) {
    const panel = el("claim-detail").querySelector("[data-advisory-panel]");
    if (preserveForm && (el("claim-detail").contains(document.activeElement) || panel?.dataset.dirty)) {
      if (panel) {
        const latest = await request("operations", `/operations/claims/${encodeURIComponent(selectedClaim)}/advisories`);
        if (panel.isConnected && latest.snapshot.fingerprint !== panel.dataset.snapshot) {
          panel.querySelector("[data-freshness]").textContent = "Instantané périmé : actualisez le dossier puis recalculez. Les hypothèses ne sont pas validées.";
          panel.querySelector("[data-calculate]").disabled = true;
          panel.querySelector("form").inert = true;
          for (const result of panel.querySelectorAll("[data-result-snapshot]")) {
            if (result.dataset.resultSnapshot !== latest.snapshot.fingerprint) {
              const status = result.querySelector("[data-result-freshness]");
              status.textContent = "PÉRIMÉ — relire et recalculer, ne pas utiliser cet avis.";
              status.className = "alert";
            }
          }
        }
      }
    } else await claimDetail(selectedClaim);
  }
}
async function claimDetail(id) {
  const revision = ++claimRequest;
  selectedClaim = id;
  const [claim, advisory] = await Promise.all([
    request("operations", `/operations/claims/${encodeURIComponent(id)}`),
    request("operations", `/operations/claims/${encodeURIComponent(id)}/advisories`),
  ]);
  if (revision !== claimRequest) return;
  const target = el("claim-detail");
  target.replaceChildren(node("h3", `${claim.id} · support : ${claim.status} · v${claim.version}`),
    node("p", `Indemnisation : ${claim.financial_status} — décision financière humaine toujours attendue, aucun paiement.`, "alert"),
    node("p", `Responsable : ${claim.assignee || "à attribuer"} · échéance ${date(claim.due_at)}`),
    node("p", claim.next_action));
  const facts = node("details");
  facts.append(node("summary", "Faits réunis par le serveur — aucune pièce injectée"));
  for (const fact of claim.facts) facts.append(node("p", `${fact.reference} · ${JSON.stringify(fact)}`));
  target.append(facts);
  if (claim.draft && claim.draft.text !== claim.response)
    target.append(node("h4", "Proposition factuelle — non envoyée"), node("p", claim.draft.text));
  if (claim.response) target.append(node("h4", "Dernière réponse communiquée en simulation"), node("p", claim.response));
  const form = node("div", undefined, "claim-form");
  const label = node("label", "Note interne / motif obligatoire (jamais communiqué au client)");
  const note = node("textarea"); note.maxLength = 1000; note.rows = 3; label.append(note); form.append(label);
  const due = input(form, "Prochaine échéance — obligatoire pour attribution, enquête, transmission ou réouverture", "datetime-local");
  const actions = [];
  const mine = claim.assignee === identity.subject;
  if (!claim.assignee) actions.push(["assign", "M'attribuer et ouvrir l'enquête"]);
  if (mine && ["En enquête", "Décision requise", "Approuvé", "Réponse simulée", "Résolution confirmée"].includes(claim.status))
    actions.push(["investigate", "Consigner / reprendre l'enquête"], ["escalate", "Transmettre à décision humaine"]);
  if (mine && claim.status === "En enquête") actions.push(["prepare", "Préparer une réponse factuelle simulée"]);
  if (!mine && identity.roles.includes("Tour") && claim.status === "Décision requise") actions.push(["approve", "Approuver la réponse factuelle"]);
  if (mine && claim.status === "Approuvé") actions.push(["simulate", "Communiquer en simulation uniquement"]);
  if (mine && claim.status === "Résolution confirmée") actions.push(["close", "Clôturer le volet information / livraison — preuve obligatoire"]);
  if (mine && ["Volet factuel clos", "Transmis"].includes(claim.status)) actions.push(["reopen", "Rouvrir avec un nouvel élément"]);
  const controls = node("div", undefined, "claim-controls");
  for (const [action, title] of actions) {
    // Keep this key and payload for a network retry; changed input creates a new command.
    let pending;
    controls.append(button(title, async () => {
      if (!note.value.trim()) throw new Error("Un motif interne est obligatoire.");
      const needsDue = ["assign", "investigate", "escalate", "reopen"].includes(action);
      if (needsDue && !due.value) throw new Error("Renseignez une prochaine échéance.");
      const payload = {
        expected_version: claim.version, action, note: note.value,
        due_at: needsDue ? new Date(due.value).toISOString() : null,
      };
      const signature = JSON.stringify(payload);
      if (pending?.signature !== signature) pending = { signature, event_id: crypto.randomUUID() };
      controls.inert = true;
      try {
        await request("operations", `/operations/claims/${encodeURIComponent(id)}/commands`, {
          ...payload, event_id: pending.event_id,
        });
        await claimDetail(id); await refresh();
      } finally { controls.inert = false; }
    }));
  }
  form.append(controls); target.append(form);
  const history = node("details"); history.append(node("summary", `Historique durable · ${claim.history.length} action(s)`));
  for (const item of claim.history) history.append(node("p", `v${item.version} · ${date(item.recorded_at)} · ${item.actor} · ${item.action} · ${item.note}`));
  target.append(history);
  advisoryPanel(target, claim.id, advisory);
}
function advisoryPanel(target, caseId, context) {
  const panel = node("section", undefined, "claim-card advisory-panel");
  panel.dataset.advisoryPanel = "true"; panel.dataset.snapshot = context.snapshot.fingerprint;
  panel.append(node("h4", "Aide à l'instruction de l'indemnité de retard"),
    node("p", context.warning, "alert"),
    node("p", "Les champs ci-dessous complètent uniquement les faits absents, comme hypothèses privées simulées. Ils ne modifient ni le colis ni le dossier P15, et ne constituent jamais une facture ou une décision financière.", "help"));
  const freshness = node("p", `Instantané colis v${context.snapshot.parcel_version} / dossier v${context.snapshot.claim_version}, réuni le ${date(context.snapshot.captured_at)}.`);
  freshness.dataset.freshness = "true"; freshness.setAttribute("role", "status");
  panel.append(freshness, button("Actualiser les faits et effacer les hypothèses", () => claimDetail(caseId)));
  const dates = context.snapshot.dates;
  panel.append(node("p", `ETA de référence (estimation) : ${date(dates.reference_eta)}. Souhait : non disponible. Engagement accepté initial : non disponible. Date SLA enregistrée : ${date(dates.recorded_contract_due)}.`));
  const sources = node("details"); sources.append(node("summary", "Faits serveur et provenance"));
  for (const [name, value] of Object.entries(context.snapshot.values))
    sources.append(node("p", `${context.field_labels[name] || name} : ${value} — ${context.snapshot.provenance[name].reference}`));
  panel.append(sources);
  const form = node("form", undefined, "claim-form advisory-form");
  form.onsubmit = event => event.preventDefault();
  form.oninput = () => { panel.dataset.dirty = "true"; };
  form.onchange = () => { panel.dataset.dirty = "true"; };
  const fields = {}, known = context.snapshot.values;
  function choice(name, title, options) {
    if (name in known) return;
    const label = node("label", `${title} — simulation`), select = node("select");
    select.name = name;
    for (const [value, text] of [["", "Non renseigné / inconnu"], ...options]) {
      const option = node("option", text); option.value = value; select.append(option);
    }
    label.append(select); form.append(label); fields[name] = select; return select;
  }
  function field(name, title, type) {
    if (name in known) return;
    const result = input(form, `${title} — simulation`, type); result.name = name;
    fields[name] = result;
    if (type === "number") { result.min = "0"; result.step = "1"; }
    return result;
  }
  let deadlineFields;
  if (!("deadline" in known)) {
    const deadline = node("details");
    deadline.append(node("summary", "Date SLA absente : calculer avec les règles et le calendrier versionnés"),
      node("p", "Paramètres manquants simulés, sans suspension dans ce scénario. Aucun SLA n'est déduit de l'ETA ou du souhait client. Une suspension reste à instruire séparément.", "help"));
    deadlineFields = {};
    for (const [name, title, type] of [
      ["pickup_at", "Prise en charge effective (heure locale du navigateur)", "datetime-local"],
      ["length_cm", "Longueur mesurée (cm)", "number"], ["width_cm", "Largeur mesurée (cm)", "number"],
      ["height_cm", "Hauteur mesurée (cm)", "number"], ["distance_km", "Distance routière (km)", "number"],
      ["pickup_country", "Pays de prise en charge (code ISO)", "text"],
      ["delivery_country", "Pays de livraison (code ISO)", "text"],
    ]) {
      const control = input(deadline, `${title} — simulation`, type); control.name = `deadline_${name}`;
      if (type === "number") { control.min = name === "distance_km" ? "0" : "0.01"; control.step = "any"; }
      if (name.endsWith("_country")) { control.maxLength = 2; control.pattern = "[A-Za-z]{2}"; }
      deadlineFields[name] = control;
    }
    form.append(deadline);
  }
  field("first_presented_at", "Première présentation (heure locale du navigateur)", "datetime-local");
  choice("first_attempt_result", "Résultat de première présentation", [
    ["delivered", "Livré"], ["absent", "Absent"], ["refused", "Refus"],
    ["access_impossible", "Accès impossible"], ["wrong_address", "Adresse incorrecte"],
    ["damaged", "Colis endommagé"], ["other", "Autre"],
  ]);
  field("delivered_at", "Livraison effective (heure locale du navigateur)", "datetime-local");
  field("transport_price_cents", "Prix transport HT en centimes EUR (ex. 803 = 8,03 EUR, pas une facture)", "number");
  for (const [name, title] of [["sender_kind", "Expéditeur"], ["recipient_kind", "Destinataire"]])
    choice(name, title, [["individual", "Particulier"], ["business", "Entreprise"]]);
  choice("key_account", "Grand compte", [["false", "Non (hypothèse explicite)"], ["true", "Oui (hypothèse explicite)"]]);
  field("client_parcels_last_12_months", "Colis confiés sur les 12 mois avant prise en charge (0 doit être saisi explicitement)", "number");
  choice("payer", "Payeur du transport", [["sender", "Expéditeur"], ["recipient", "Destinataire"]]);
  const exclusions = choice("exclusions", "Exclusions (un incident seul ne suffit pas)", [
    ["none", "Aucune — hypothèse explicite, non validée"],
    ...Object.entries(context.exclusion_labels),
  ]);
  if (exclusions) form.append(node("p", "Un motif choisi reste simulé ; son lien avec le retard exige une instruction humaine. Plusieurs motifs : utiliser l'API d'avis ou instruire séparément, sans conclure automatiquement.", "help"));
  const output = node("div"); output.setAttribute("aria-live", "polite");
  let pending;
  const calculate = button("Calculer et conserver un avis simulé", async () => {
    if (!form.reportValidity()) return;
    const simulation = {};
    for (const [name, control] of Object.entries(fields)) {
      if (!control.value) continue;
      simulation[name] = ["transport_price_cents", "client_parcels_last_12_months"].includes(name)
        ? Number(control.value) : name === "key_account" ? control.value === "true"
        : name === "exclusions" ? control.value === "none" ? [] : [control.value]
        : ["first_presented_at", "delivered_at"].includes(name)
          ? new Date(control.value).toISOString() : control.value;
    }
    if (deadlineFields && Object.values(deadlineFields).some(control => control.value)) {
      const facts = {};
      for (const name of ["pickup_at", "pickup_country", "delivery_country", "distance_km"]) {
        const value = deadlineFields[name].value;
        if (value) facts[name] = name === "pickup_at" ? new Date(value).toISOString()
          : name === "distance_km" ? Number(value) : value.toUpperCase();
      }
      const dimensions = ["length_cm", "width_cm", "height_cm"];
      if (dimensions.some(name => deadlineFields[name].value)) {
        if (!dimensions.every(name => deadlineFields[name].value))
          throw new Error("Renseignez les trois dimensions simulées ou laissez-les toutes absentes.");
        facts.measured = Object.fromEntries(dimensions.map(name => [name, Number(deadlineFields[name].value)]));
      }
      simulation.deadline_inputs = facts;
    }
    const body = {
      expected_version: context.snapshot.claim_version,
      expected_snapshot: context.snapshot.fingerprint, simulated: true, simulation,
    };
    const signature = JSON.stringify(body);
    if (pending?.signature !== signature) pending = { signature, event_id: crypto.randomUUID() };
    const result = await request("operations", `/operations/claims/${encodeURIComponent(caseId)}/advisories`, {
      ...body, event_id: pending.event_id,
    });
    if (!panel.isConnected) return;
    output.replaceChildren(advisoryResult(result, context));
    context.history = [result, ...context.history.filter(item => item.id !== result.id)]
      .sort((left, right) => right.recorded_at.localeCompare(left.recorded_at) || right.id.localeCompare(left.id))
      .slice(0, context.history_limit);
    renderHistory();
    panel.dataset.dirty = "true";
    if (result.stale) {
      freshness.textContent = result.freshness; form.inert = true;
    }
  });
  calculate.dataset.calculate = "true"; form.append(calculate); panel.append(form, output);
  const policy = node("details"); policy.append(node("summary", `Politique ${context.policy.version} · calendrier et sources`));
  policy.append(node("p", context.policy.rounding), node("p", context.policy.price_basis));
  const policyText = node("pre", JSON.stringify(context.policy, null, 2)); policy.append(policyText); panel.append(policy);
  const history = node("details");
  history.dataset.advisoryHistory = "true";
  function renderHistory() {
    history.replaceChildren(node("summary", `Avis privés enregistrés — ${context.history.length} plus récents (maximum ${context.history_limit})`));
    for (const item of context.history) history.append(advisoryResult(item, context));
  }
  renderHistory();
  panel.append(history); target.append(panel);
}
function advisoryResult(item, context) {
  const box = node("article", undefined, "claim-card");
  box.dataset.advisoryId = item.id;
  box.dataset.resultSnapshot = item.snapshot.fingerprint;
  const record = item.indemnity, outcome = record?.outcome;
  const freshness = node("p", item.stale ? "PÉRIMÉ — relire et recalculer, ne pas utiliser cet avis."
    : "Instantané courant, hypothèses toujours non validées.", item.stale ? "alert" : "help");
  freshness.dataset.resultFreshness = "true"; freshness.setAttribute("role", "status");
  box.append(node("h5", `${item.status === "incomplete" ? "Incomplet / non calculable" : "Calcul consultatif uniquement"} — ${item.financial_decision}`),
    node("p", `${date(item.recorded_at)} · ${item.actor} · ${item.id}`),
    freshness);
  if (item.missing.length) box.append(node("p", "Champs manquants : " + item.missing.map(name => context.field_labels[name] || name).join(" ; ")));
  box.append(node("p", "Dossier financier incomplet — faits absents du serveur : "
    + item.authoritative_missing.map(name => context.field_labels[name] || name).join(" ; ")
    + ". Les hypothèses simulées ne valident pas ces faits, notamment le prix du transport.", "alert"));
  if (outcome) {
    const money = cents => cents == null ? "non calculable" : new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" }).format(cents / 100);
    box.append(node("p", `Scénario conditionnel simulé : prix hypothétique du transport HT ${money(item.inputs.transport_price_cents)} (aucune facture validée). Montant conditionnel HT : ${money(outcome.amount_cents)} · taux ${outcome.rate_percent ?? "inconnu"} % · profil hypothétique ${context.profile_labels[outcome.profile] || "non déterminé"} · plafond conditionnel ${money(outcome.cap_cents)}.`),
      node("p", "Ce calcul technique n'accorde ni ne refuse une indemnité et ne constitue jamais une instruction de versement. Dossier financier incomplet ; décision financière humaine toujours requise.", "alert"),
      node("p", record.contract_refs.join(" ; ")));
  }
  if (item.deadline) box.append(node("p", `Date SLA du scénario simulé : ${item.deadline.outcome.deadline || "non calculable"} — calcul technique selon les paramètres et le calendrier versionnés, sans validation contractuelle des hypothèses.`));
  box.append(node("p", `${item.policy.version} · ${item.policy.rounding}`));
  const details = node("details"); details.append(node("summary", "Détail explicable : entrées, provenance, payeur, exclusions, règles et hypothèses"));
  details.append(node("pre", JSON.stringify({
    inputs: item.inputs, provenance: item.provenance, simulation: item.simulation,
    snapshot: item.snapshot.fingerprint,
  }, null, 2)));
  const raw = node("details");
  raw.dataset.rawEngineOutput = "true";
  raw.append(node("summary", "Sortie brute moteur non autoritative — audit technique uniquement"),
    node("p", "Les libellés historiques du moteur peuvent évoquer un prix facturé, une indemnité due ou un versement. Ils décrivent uniquement les hypothèses transmises au calcul : ni facture réelle, ni droit acquis, ni décision ou ordre de paiement. Ne pas utiliser ce texte comme avis au client.", "alert"),
    node("pre", JSON.stringify({ deadline: item.deadline, indemnity: item.indemnity }, null, 2)));
  box.append(details, raw); return box;
}
function input(form, title, type = "text", value = "") {
  const label = node("label", title), field = node("input");
  field.type = type; field.value = value; label.append(field); form.append(label); return field;
}
function photoPicker(form, onChange = () => {}) {
  const generation = sessionGeneration;
  const section = node("section", undefined, "photo-picker");
  section.append(node("h3", "Photo du colis"), node("p", config.demo_photos.length
    ? "Choisissez une image synthétique ou importez un fichier."
    : "Importez une image PNG ou JPEG. La prise de vue directe n'est pas disponible.", "help"));
  section.append(node("p", "Photo jointe au contrôle ou à la preuve de remise, pas à la réception.", "help"));
  let selectedPhoto, previewUrl;
  const gallery = node("div", undefined, "photo-gallery");
  const selection = node("div", undefined, "photo-selection"); selection.hidden = true;
  selection.setAttribute("aria-live", "polite");
  const photo = input(section, "Importer une image · PNG/JPEG, 8 Mio maximum", "file");
  photo.accept = "image/png,image/jpeg";
  async function choose(file, label, synthetic, caseId) {
    if (generation !== sessionGeneration || !form.isConnected) return;
    if (file.size > 8 * 1024 * 1024) throw new Error("Image limitée à 8 Mio");
    if (!["image/png", "image/jpeg"].includes(file.type)) throw new Error("Image PNG ou JPEG requise");
    if (previewUrl) { URL.revokeObjectURL(previewUrl); photoUrls.delete(previewUrl); }
    selectedPhoto = { file, label, synthetic };
    previewUrl = URL.createObjectURL(file); photoUrls.add(previewUrl);
    const preview = node("img"); preview.src = previewUrl; preview.alt = label;
    const clear = button("Retirer", async () => {
      URL.revokeObjectURL(previewUrl); photoUrls.delete(previewUrl);
      selectedPhoto = undefined; previewUrl = undefined; photo.value = "";
      selection.hidden = true; gallery.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", "false"));
      await onChange(null);
    }); clear.className = "secondary";
    selection.replaceChildren(preview, node("p", synthetic ? `Simulation : ${label}` : label), clear);
    selection.hidden = false;
    gallery.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.case === caseId)));
    photo.value = "";
    await onChange(selectedPhoto);
  }
  for (const item of config.demo_photos) {
    const card = button("", async () => {
      const response = await fetch(item.url, { signal: sessionController.signal });
      if (!response.ok) throw new Error("Visuel de test indisponible");
      const file = new File([await response.blob()], `simulation-${item.id}.jpg`, { type: "image/jpeg" });
      await choose(file, item.label, true, item.id);
    });
    card.className = "photo-card"; card.dataset.case = item.id; card.setAttribute("aria-pressed", "false");
    const image = node("img"); image.src = item.url; image.alt = item.description; image.loading = "lazy";
    card.append(image, node("span", item.label)); gallery.append(card);
  }
  if (config.demo_photos.length) section.insertBefore(gallery, section.querySelector("label"));
  photo.onchange = () => act(() => { if (photo.files[0]) return choose(photo.files[0], photo.files[0].name, false); });
  section.append(selection); form.append(section);
  return () => selectedPhoto;
}
function actions(target, parcel) {
  const form = node("div", undefined, "action"); form.append(node("h3", "Prochaine action"));
  form.append(node("p", "Le contrôle porte sur l'état apparent. La décision reste humaine.", "help"));
  const fields = node("details"); fields.append(node("summary", "Destination et tournée"));
  const destination = input(fields, "Destination / camion", "text", parcel.blocked ? parcel.warehouse || "DEMO-TOURS" : "DEMO-T12");
  const tour = input(fields, "Tournée", "text", "DEMO-TOUR"); form.append(fields);
  if (parcel.events?.some(event => event.data?.parcel_id === parcel.id && event.data?.tour)) {
    let edited = false;
    fields.addEventListener("input", () => { edited = true; });
    request("operations", `/operations/parcels/${encodeURIComponent(parcel.id)}/planned-route`)
      .then(planned => {
        if (planned && form.isConnected && !edited) {
          destination.value = planned.truck; tour.value = planned.tour; fields.open = true;
          fields.append(node("p", "Tournée prévue : le chargement reste soumis au contrôle conforme et à la sortie validée.", "help"));
        }
      }).catch(error => { if (error.name !== "AbortError") message(error.message); });
  }
  const openTransfer = parcel.transfers?.some(t => !t.received);
  const inspection = identity.roles.some(r => ["Workshop", "Tour"].includes(r))
    && parcel.stage === "Préparation" && !parcel.truck && !openTransfer;
  const inspectionPanel = node("section", undefined, "inspection-panel");
  let assessment, assessmentSequence = 0, send, comment;
  const analysisStatus = node("p", "Choisissez une photo : l'IA analyse l'emballage avant votre envoi.", "analysis-status");
  analysisStatus.setAttribute("role", "status");
  const photo = photoPicker(inspection ? inspectionPanel : form, async selectedPhoto => {
    if (!inspection) return;
    const sequence = ++assessmentSequence;
    assessment = undefined; send.disabled = true; comment.textContent = ""; comment.hidden = true;
    if (!selectedPhoto) { analysisStatus.textContent = "Choisissez une photo à analyser."; return; }
    analysisStatus.textContent = "Analyse IA en cours… aucun contrôle n'est encore validé.";
    try {
      const upload = new FormData(); upload.append("file", selectedPhoto.file);
      const proof = await request("operations", `/operations/parcels/${encodeURIComponent(parcel.id)}/proofs?purpose=inspect`, upload);
      if (sequence !== assessmentSequence || !form.isConnected) return;
      const result = await request("operations", `/operations/parcels/${encodeURIComponent(parcel.id)}/proofs/${proof.id}/assessment`, {});
      if (sequence !== assessmentSequence || !form.isConnected) return;
      if (result?.model_version !== "microsoft-decision-1.1" || !Number.isFinite(result.confidence))
        throw new Error("Analyse Decision-1.1 requise ; choisissez à nouveau la photo.");
      assessment = result;
      analysisStatus.textContent = result.condition
        ? `État proposé : ${result.condition} · score du modèle ${Math.round(result.confidence * 100)} %. Vérifiez la photo avant d'envoyer.`
        : result.comment;
      comment.textContent = result.comment; comment.hidden = false;
      send.disabled = !result.condition || !!form.dataset.stale;
    } catch (error) {
      if (sequence === assessmentSequence && form.isConnected && error.name !== "AbortError")
        analysisStatus.textContent = `${error.message}. Choisissez une photo pour relancer l'analyse.`;
      throw error;
    }
  });
  if (inspection) {
    comment = node("p", undefined, "inspection-comment"); comment.hidden = true;
    inspectionPanel.append(analysisStatus, comment);
    send = button("Envoyer", async () => {
      if (!assessment?.condition) throw new Error("Une analyse exploitable est requise.");
      await command("inspect", assessment.condition);
    });
    send.className = "primary-action"; send.disabled = true; inspectionPanel.append(send);
    inspectionPanel.append(node("p", "En envoyant, vous confirmez humainement ce constat. L'IA ne valide aucune sortie.", "help"));
    if (parcel.condition === "Conforme") {
      const repeat = node("details", undefined, "inspection-repeat");
      repeat.append(node("summary", "Refaire un contrôle photo"), inspectionPanel); form.append(repeat);
    } else form.append(inspectionPanel);
  }
  async function command(action, condition = "Conforme") {
    const selectedPhoto = photo();
    let proof;
    if (action === "inspect") {
      if (!assessment?.condition) throw new Error("Analyse photo requise avant l'envoi.");
      proof = { id: assessment.proof_id };
    } else if (["deliver", "return", "fail"].includes(action)) {
      if (!selectedPhoto) throw new Error("Choisissez une image ou importez une preuve photo avant de valider.");
      const upload = new FormData(); upload.append("file", selectedPhoto.file);
      proof = await request("operations", `/operations/parcels/${parcel.id}/proofs?purpose=${action}`, upload);
    }
    await request("operations", `/operations/parcels/${parcel.id}/commands`, {
      event_id: crypto.randomUUID(), expected_version: parcel.version, action,
      occurred_at: new Date().toISOString(), destination: destination.value, truck: destination.value,
      tour: tour.value, condition, proof_id: proof?.id || null,
      ...(action === "inspect" ? { assessment_id: assessment.id } : {}),
      note: action === "inspect" ? assessment.comment : action === "fail" ? "Absent" : [
        condition === "Anomalie" ? "Emballage endommagé — contrôle atelier" : "",
        selectedPhoto?.synthetic ? `Visuel synthétique de démonstration : ${selectedPhoto.label}` : "",
      ].filter(Boolean).join(" · "),
    });
    message("Opération enregistrée."); await refresh();
  }
  const primary = parcel.can_receive ? "receive" : parcel.blocked ? null
    : parcel.stage === "Préparation" ? openTransfer ? "load" : parcel.condition === "Conforme" ? "release" : "inspect"
    : parcel.stage === "Acheminement" ? "deliver" : null;
  if (!inspection && ["receive", "release", "load"].includes(primary))
    form.querySelector(".photo-picker").hidden = true;
  const other = node("details"); other.append(node("summary", "Autres opérations"));
  const otherActions = node("div", undefined, "other-actions"); other.append(otherActions);
  function operation(title, action, condition = "Conforme") {
    const control = button(title, () => command(action, condition));
    if (action === "receive" && !parcel.can_receive) {
      control.disabled = true;
      control.title = "Réception indisponible : étape, remise attendue et atelier destinataire requis.";
    }
    if (action === primary && condition === "Conforme") {
      control.className = "primary-action";
      if (["receive", "release", "load"].includes(action)) form.insertBefore(control,
        form.querySelector(":scope > .photo-picker, :scope > .inspection-panel, :scope > .inspection-repeat"));
      else form.append(control);
    } else { control.className = "secondary"; otherActions.append(control); }
  }
  if (identity.roles.some(r => ["Workshop", "Tour"].includes(r))) {
    for (const [title, action] of [["Réceptionner", "receive"], ["Valider la sortie", "release"], ["Réceptionner le retour", "return"]])
      operation(title, action);
  }
  if (identity.roles.some(r => ["Driver", "Tour"].includes(r))) {
    operation("Confirmer le chargement", "load"); operation("Confirmer la livraison", "deliver"); operation("Tentative : absent", "fail");
  }
  form.append(other);
  if (identity.roles.includes("Tour")) {
    const supervisor = node("details"); supervisor.append(node("summary", "Supervision et exceptions"));
    const controls = node("div", undefined, "other-actions"); supervisor.append(controls); form.append(supervisor);
    controls.append(button("Simuler un rappel ciblé", async () => {
      await request("operations", "/operations/recalls", {
        reference: `DEMO-${crypto.randomUUID()}`, parcels: [parcel.id],
        reason: "Rappel fictif — ne pas remettre", source: "Exercice annoncé",
        owner: identity.subject, due_at: new Date(Date.now() + 3600000).toISOString(),
      }); await refresh();
    }), button("Approuver le retour", async () => {
      await request("operations", `/operations/parcels/${parcel.id}/return-instruction`, {
        destination: destination.value, reason: "Retour approuvé suite au blocage",
      }); await refresh();
    }));
  }
  target.append(form);
}
async function fleet() {
  el("fleet").hidden = false;
  const [routes, network] = await Promise.all([
    request("mobility", "/mobility/fleet"), request("tracking", "/tracking/network"),
  ]);
  drawNetwork(network);
  el("routes").replaceChildren(...routes.map(route => {
    const box = node("div", undefined, "route");
    box.append(node("strong", route.truck), node("span", `${route.tour} · ${route.status} · ${route.source}`));
    const progress = node("progress"); progress.max = 100; progress.value = route.progress_percent ?? 0;
    progress.setAttribute("aria-label", `Trajet simulé parcouru : ${route.progress_percent ?? "inconnu"} %`);
    box.append(node("h3", `${route.route_state} · ${route.progress_percent ?? "?"} % du trajet`), progress);
    const counters = node("div", undefined, "route-counts");
    for (const [key, title] of [
      ["remaining", "à livrer¹"], ["delivered", "livrés"], ["onboard", "à bord"],
      ["to_load", "à charger"], ["blocked", "remises interdites"], ["returns", "retours"],
      ["late", "au-delà du seuil de retard"], ["open_cases", "dossiers à traiter"],
    ]) {
      const counter = node("div"); counter.append(node("strong", String(route.counts[key])), node("span", title));
      if (route.counts[key] && ["blocked", "late", "open_cases"].includes(key)) counter.className = "attention";
      counters.append(counter);
    }
    box.append(counters, node("p", `GPS : ${date(route.position_at)} · Arrivée estimée : ${date(route.eta)}`, "help"),
      node("p", "¹ Colis en route ou à charger, hors blocages et retours. Fin du trajet ≠ livraison confirmée.", "help"));
    if (identity.roles.includes("Tour")) {
      const start = button(route.started ? "Tournée démarrée" : route.completed ? "Trajet terminé" : "Démarrer", async () => {
        await request("mobility", `/mobility/routes/${route.tour}/start`, {});
        await request("mobility", `/mobility/routes/${route.tour}/tick`, {}); await refresh();
      });
      start.disabled = route.started || route.completed;
      box.append(start, button("Bouchon simulé +22 min", async () => {
        await request("mobility", `/mobility/routes/${route.tour}/delay`, { incident_id: crypto.randomUUID(), seconds: 1320 });
        message("Bouchon injecté. Le prochain point GPS et le rapprochement actualiseront les alertes.");
      }), button("Proposer un autre trajet", async () => {
        const proposal = await request("mobility", `/mobility/routes/${route.tour}/proposals`, { reason: "Examiner une alternative au ralentissement" });
        pendingProposals.set(route.tour, proposal);
        await fleet();
      }), button("Rapprocher les retards", async () => {
        await request("operations", "/operations/reconcile", {}); await refresh();
      }));
      const proposal = pendingProposals.get(route.tour);
      if (proposal) box.append(button(`Approuver la proposition (${Math.round(proposal.duration_seconds / 60)} min, perturbation conservée)`, async () => {
        await request("mobility", `/mobility/proposals/${proposal.id}/approve`, {});
        pendingProposals.delete(route.tour); await refresh();
      }));
    } return box;
  }));
  const incidents = await request("tracking", "/tracking/incidents");
  if (incidents.length) {
    const inbox = node("section");
    inbox.append(node("h3", "Imprévus reçus — qualification humaine requise"));
    for (const incident of incidents) inbox.append(node("p", `${incident.id} · ${JSON.stringify(incident.payload)}`));
    el("routes").append(inbox);
  }
  if (!map && config.maps_enabled) {
    try {
      await ensureAtlas();
      const authorization = await request("mobility", "/mobility/maps-token");
      el("map-status").textContent = "Chargement du fond Azure Maps · positions simulées.";
      map = new atlas.Map("map", {
        center: routes[0]?.geometry[0] || [2.35, 48.85], zoom: 10, language: "fr-FR",
        style: "grayscale_light", showLogo: true,
        authOptions: { authType: "anonymous", clientId: authorization.client_id,
          getToken: (resolve, reject) => request("mobility", "/mobility/maps-token").then(r => resolve(r.token)).catch(reject) },
      });
      const currentMap = map;
      let tilesUnavailable = false;
      map.events.add("ready", () => {
        if (map !== currentMap) return;
        mapSource = new atlas.source.DataSource(); map.sources.add(mapSource);
        routeLayer = new atlas.layer.LineLayer(mapSource, undefined, {
          strokeColor: "#94a3b8", strokeWidth: 4, strokeDashArray: [2, 2],
          filter: ["==", ["get", "segment"], "remaining"],
        });
        markerLayer = new atlas.layer.LineLayer(mapSource, undefined, {
          strokeColor: "#007d70", strokeWidth: 6,
          filter: ["==", ["get", "segment"], "covered"],
        });
        map.layers.add([routeLayer, markerLayer]); mapReady = true; paint(routes);
        frameMap(map, routes.flatMap(route => route.geometry));
      });
      map.events.add("error", () => {
        if (map !== currentMap) return;
        tilesUnavailable = true;
        el("map-status").textContent = "Fond Azure Maps indisponible. Le tracé GPS simulé reste affiché sans fond cartographique.";
      });
      map.events.add("idle", () => {
        if (map === currentMap && !tilesUnavailable)
          el("map-status").textContent = "Fond Azure Maps · positions et perturbations simulées.";
      });
    } catch (error) { el("map-status").textContent = `Carte indisponible : ${error.message}`; }
  } else if (!config.maps_enabled) {
    el("map-status").textContent = "Mode local : tracé de test, sans appel ni fond Azure Maps. Le déploiement utilise Azure Maps.";
    drawFixture(routes);
  }
  if (mapReady) paint(routes);
}
function paint(routes) {
  const features = [];
  for (const route of routes) {
    for (const [segment, coordinates] of Object.entries(routeSegments(route))) {
      if (coordinates.length > 1)
        features.push(new atlas.data.Feature(new atlas.data.LineString(coordinates), { segment }));
    }
    if (route.position) {
      if (!truckMarkers.has(route.tour)) {
        const marker = new atlas.HtmlMarker({
          htmlContent: truckSymbol(route.truck), position: route.position, anchor: "center",
        });
        map.markers.add(marker); truckMarkers.set(route.tour, marker);
      } else truckMarkers.get(route.tour).setOptions({ position: route.position });
    } else if (truckMarkers.has(route.tour)) {
      map.markers.remove(truckMarkers.get(route.tour)); truckMarkers.delete(route.tour);
    }
  }
  mapSource.setShapes(features);
}
function routeSegments(route) {
  const points = route.geometry;
  if (points.length < 2) return { covered: [], remaining: points };
  const lengths = points.slice(1).map((b, i) => {
    const a = points[i];
    return Math.hypot((b[0] - a[0]) * Math.cos((a[1] + b[1]) * Math.PI / 360), b[1] - a[1]);
  });
  const fraction = Math.max(0, Math.min(1, (route.progress_percent ?? 0) / 100));
  if (!fraction) return { covered: [], remaining: points };
  if (fraction === 1) return { covered: points, remaining: [] };
  let distance = fraction * lengths.reduce((sum, length) => sum + length, 0);
  const covered = [points[0]];
  for (let i = 0; i < lengths.length; i++) {
    if (distance > lengths[i] || !lengths[i]) {
      covered.push(points[i + 1]); distance -= lengths[i]; continue;
    }
    const weight = distance / lengths[i], a = points[i], b = points[i + 1];
    const boundary = [a[0] + (b[0] - a[0]) * weight, a[1] + (b[1] - a[1]) * weight];
    return { covered: [...covered, boundary], remaining: [boundary, ...points.slice(i + 1)] };
  }
  return { covered: points, remaining: [] };
}
function truckSymbol(label) {
  const content = node("span", undefined, "truck-marker");
  content.setAttribute("role", "img"); content.setAttribute("aria-label", label);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
  for (const [tag, attributes] of [
    ["path", { d: "M3 16V6h11v10M14 10h4l3 4v3h-2M5 17H3m6 0h6" }],
    ["circle", { cx: 7, cy: 17, r: 2 }],
    ["circle", { cx: 17, cy: 17, r: 2 }],
  ]) {
    const part = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attributes)) part.setAttribute(key, value);
    svg.append(part);
  }
  content.append(svg); return content;
}
function frameMap(target, coordinates) {
  if (!coordinates.length) return;
  if (coordinates.length === 1) target.setCamera({ center: coordinates[0], zoom: 14 });
  else target.setCamera({ bounds: atlas.data.BoundingBox.fromPositions(coordinates), padding: 45, maxZoom: 15 });
}
async function ensureAtlas() {
  if (window.atlas) return;
  if (!el("atlas-style")) {
    const style = node("link"); style.id = "atlas-style"; style.rel = "stylesheet";
    style.href = "https://atlas.microsoft.com/sdk/javascript/mapcontrol/3/atlas.min.css";
    document.head.append(style);
  }
  await loadLibrary("https://atlas.microsoft.com/sdk/javascript/mapcontrol/3/atlas.min.js");
}
function disposeClientMap() {
  if (clientMap?.map) clientMap.map.dispose();
  clientMap = undefined;
}
function paintDelivery(state) {
  if (!state.ready) return;
  const telemetry = state.transport;
  state.source.setShapes(telemetry.trace.length > 1
    ? [new atlas.data.Feature(new atlas.data.LineString(telemetry.trace), { fresh: telemetry.fresh })] : []);
  if (telemetry.position) {
    if (!state.marker) {
      state.marker = new atlas.HtmlMarker({
        htmlContent: truckSymbol("Camion de votre livraison"), position: telemetry.position, anchor: "center",
      });
      state.map.markers.add(state.marker);
    } else state.marker.setOptions({ position: telemetry.position });
  } else if (state.marker) {
    state.map.markers.remove(state.marker); state.marker = undefined;
  }
  if (!state.framed && (telemetry.trace.length || telemetry.position)) {
    frameMap(state.map, telemetry.trace.length ? telemetry.trace : [telemetry.position]);
    state.framed = true;
  }
}
async function deliveryMap(target, parcel) {
  if (clientMap?.parcel !== parcel.id) {
    disposeClientMap();
    const panel = node("section", undefined, "delivery-map");
    const canvas = node("div", undefined, "map-canvas"), status = node("p", "", "map-status");
    const heading = node("div", undefined, "heading map-heading");
    const title = node("div"); title.append(node("p", "SUIVI DU CAMION", "eyebrow"), node("h3", "Votre livraison"));
    const badge = node("span", "", "badge");
    heading.append(title, badge);
    const metrics = node("div", undefined, "map-metrics");
    const legend = node("p", "Trace des positions GPS reçues", "map-legend");
    const controls = node("div", undefined, "map-controls");
    const recenter = button("Recentrer", () => {
      if (clientMap?.map) {
        clientMap.framed = false; paintDelivery(clientMap);
      }
    });
    recenter.className = "secondary";
    controls.append(legend, recenter);
    canvas.setAttribute("aria-label", "Position du camion et trace GPS de votre colis");
    panel.append(heading, metrics, canvas, controls, status);
    clientMap = { parcel: parcel.id, panel, canvas, status, badge, metrics, recenter };
  }
  const state = clientMap, generation = sessionGeneration;
  state.transport = parcel.transport; target.append(state.panel);
  const fresh = state.transport.fresh;
  state.badge.textContent = fresh ? state.transport.simulated ? "GPS simulé" : "GPS actualisé" : "GPS non actualisé";
  state.badge.className = `badge${fresh ? "" : " blocked"}`;
  const updatedEta = fresh && parcel.eta_status === "Estimation actualisée";
  const delay = fresh ? parcel.delay_minutes : null;
  state.metrics.replaceChildren(...[
    ["Arrivée estimée", updatedEta ? date(parcel.eta) : "En attente du GPS"],
    ["Retard estimé", delay == null ? "Non calculable" : delay > 0 ? `+${delay} min` : "Aucun retard estimé"],
    ["Dernière position", date(state.transport.position_at)],
  ].map(([label, value], i) => {
    const item = node("div", undefined, i === 1 && delay > 0 ? "map-metric attention" : "map-metric");
    item.append(node("span", label), node("strong", value)); return item;
  }));
  state.recenter.disabled = !state.transport.trace.length && !state.transport.position;
  state.status.textContent = parcel.transport.fresh
    ? `GPS ${parcel.transport.simulated ? "simulé" : "actualisé"} · ${date(parcel.transport.position_at)} · actualisation automatique.`
    : "Position courante indisponible. Aucun ancien point n'est présenté comme un camion en mouvement.";
  if (state.mapError) state.status.textContent += " Fond Azure Maps indisponible.";
  if (!config.maps_enabled) {
    state.status.textContent += " Tracé local sans fond cartographique.";
    drawFixture([{ geometry: parcel.transport.trace, position: parcel.transport.position }], state.canvas);
    return;
  }
  if (state.map) { paintDelivery(state); return; }
  try {
    await ensureAtlas();
    const path = `/mobility/parcels/${encodeURIComponent(parcel.id)}/maps-token`;
    const authorization = await request("mobility", path);
    if (state !== clientMap || generation !== sessionGeneration) return;
    state.map = new atlas.Map(state.canvas, {
      center: parcel.transport.position || parcel.transport.trace.at(-1) || [2.35, 48.85],
      zoom: 12, language: "fr-FR", style: "grayscale_light", showLogo: true,
      authOptions: { authType: "anonymous", clientId: authorization.client_id,
        getToken: (resolve, reject) => request("mobility", path).then(r => resolve(r.token)).catch(reject) },
    });
    state.map.events.add("ready", () => {
      if (state !== clientMap) return;
      state.source = new atlas.source.DataSource(); state.map.sources.add(state.source);
      state.map.layers.add(new atlas.layer.LineLayer(state.source, undefined, {
        strokeColor: ["case", ["get", "fresh"], "#007d70", "#64748b"], strokeWidth: 5,
      }));
      state.ready = true; paintDelivery(state);
    });
    state.map.events.add("error", () => {
      if (state === clientMap) {
        state.mapError = true;
        state.status.textContent = "Fond Azure Maps indisponible. Consultez l'heure et l'estimation affichées.";
      }
    });
  } catch (error) {
    if (state === clientMap && error.name !== "AbortError") {
      state.mapError = true;
      state.status.textContent = `Carte indisponible : ${error.message}`;
    }
  }
}
function contractAlerts(alerts) {
  const box = node("section");
  box.setAttribute("aria-label", "Alertes contractuelles");
  box.append(node("h3", "Alertes contractuelles — avis du moteur de règles, à valider"));
  const unpicked = alerts.unpicked.parcels;
  box.append(node("p", alerts.unpicked.explanation, unpicked.length ? "alert" : "help"));
  for (const item of unpicked) box.append(node("p", `Non enlevé · ${item.parcel_id} · ${item.warehouse ?? "dépôt inconnu"} — ${item.explanation}`, "alert"));
  if (alerts.unpicked.not_evaluated) box.append(node("p", `${alerts.unpicked.not_evaluated} colis sans événement enregistré : ancienneté non évaluable.`, "help"));
  if (!alerts.deadline_risks.length) box.append(node("p", "Aucun colis à risque de dépassement de sa date limite contractuelle.", "help"));
  for (const risk of alerts.deadline_risks) {
    const line = node("p", undefined, risk.status === "at_risk" ? "alert" : "help");
    line.append(node("strong", `${risk.parcel_id} · ${risk.status_label}`),
      document.createTextNode(` — ${risk.explanation} Décision proposée : ${risk.actions.join(" ")}`));
    box.append(line);
  }
  return box;
}
function custodyAlerts(custody) {
  const box = node("section");
  box.setAttribute("aria-label", "Ruptures de garde");
  box.append(node("h3", "Où est le colis ? Ruptures de garde — avis du moteur de règles, à vérifier"));
  box.append(node("p", custody.explanation, custody.parcels.length ? "alert" : "help"));
  if (custody.parcels.length) {
    const list = node("ul");
    for (const item of custody.parcels) {
      const entry = node("li", undefined, item.severity === "high" ? "alert" : "help");
      entry.append(node("strong", `Gravité ${item.severity_label} · ${item.pattern_label} · ${item.parcel_id}`),
        document.createTextNode(` — ${item.explanation} Dernier détenteur : ${item.holder ?? "inconnu"} ; lieu : ${item.place ?? "inconnu"} ; dernier événement : ${item.last_event ?? "non renseigné"}, ${date(item.last_event_at_utc)}. Actions proposées : ${item.actions.join(" ")}`));
      list.append(entry);
    }
    box.append(list);
  }
  if (custody.not_evaluated) box.append(node("p", `${custody.not_evaluated} colis en cours sans événement de garde enregistré : rupture non évaluable.`, "help"));
  return box;
}
function drawNetwork(data) {
  const root = el("network"); root.replaceChildren(node("h3", "Les flux, d'un coup d'œil"));
  const stages = node("div", undefined, "network-stages");
  for (const stage of data.stages) {
    const box = node("div"); box.append(node("strong", String(stage.count)), node("span", stage.label)); stages.append(box);
  }
  root.append(node("p", "Colis actuellement dans chaque étape", "help"), stages);
  if (data.returned || data.unreconciled) root.append(node("p", `${data.returned} retourné(s) · ${data.unreconciled} parcours à réconcilier`, "alert"));
  if (data.alerts) root.append(contractAlerts(data.alerts));
  if (data.alerts?.custody) root.append(custodyAlerts(data.alerts.custody));
  const viewport = node("div", undefined, "network-viewport");
  viewport.tabIndex = 0; viewport.setAttribute("aria-label", "Graphe des ateliers et camions, défilement horizontal possible");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const positions = new Map(), groups = ["workshop", "truck", "delivery"];
  const rows = Math.max(1, ...groups.map(kind => data.nodes.filter(item => item.kind === kind).length));
  svg.setAttribute("viewBox", `0 0 820 ${rows * 115 + 45}`);
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "Flux des remises et charge actuelle par atelier et camion");
  const shape = (tag, attributes, text) => {
    const item = document.createElementNS(svg.namespaceURI, tag);
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, value);
    if (text !== undefined) item.textContent = text;
    return item;
  };
  groups.forEach((kind, column) => {
    const items = data.nodes.filter(item => item.kind === kind);
    items.forEach((item, index) => positions.set(item.id, [145 + column * 265, 55 + index * 115]));
  });
  const names = new Map(data.nodes.map(item => [item.id, item.label]));
  const readable = node("details"); readable.append(node("summary", "Lire les flux en liste"));
  for (const link of data.links) {
    const [x1, y1] = positions.get(link.source), [x2, y2] = positions.get(link.target);
    const path = x1 === x2
      ? `M ${x1 - 100} ${y1} C ${x1 - 155} ${y1}, ${x2 - 155} ${y2}, ${x2 - 100} ${y2}`
      : `M ${x1 + 100} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2 - 100} ${y2}`;
    svg.append(shape("path", { d: path, fill: "none", stroke: link.awaiting ? "#ac6200" : "#388365",
      "stroke-width": 3, "stroke-dasharray": link.awaiting ? "7 5" : "none" }));
    readable.append(node("p", `${names.get(link.source)} → ${names.get(link.target)} : ${link.received} remise(s) réceptionnée(s), ${link.awaiting} en attente.`));
  }
  for (const item of data.nodes) {
    const [x, y] = positions.get(item.id);
    const group = shape("g", {});
    group.append(shape("rect", { x: x - 100, y: y - 32, width: 200, height: 94, rx: 14,
      fill: item.blocked ? "#fff0ed" : item.delayed ? "#fff6e5" : "#f2f8f4",
      stroke: item.blocked ? "#ac3425" : item.delayed ? "#ac6200" : "#aac9b5" }));
    group.append(shape("text", { x, y: y - 9, "text-anchor": "middle", "font-size": 14, "font-weight": 700 }, item.label));
    group.append(shape("text", { x, y: y + 13, "text-anchor": "middle", "font-size": 14 },
      `${item.parcels} ${item.kind === "truck" ? "à bord" : item.kind === "workshop" ? "sur place" : "livré(s)"} · ${item.awaiting} attendu(s)`));
    group.append(shape("text", { x, y: y + 38, "text-anchor": "middle", "font-size": 12 },
      `${item.blocked} bloqué(s) · ${item.delayed} en alerte retard`));
    svg.append(group);
    readable.append(node("p", `${item.label} : ${item.parcels} colis confirmés, ${item.awaiting} attendus, ${item.blocked} bloqués, ${item.delayed} en alerte retard.`));
  }
  viewport.append(svg); root.append(viewport,
    node("p", "Liens : remises enregistrées. Pointillé : réception attendue. Nœuds : présence confirmée, sans déduire une réception d'une sortie.", "help"), readable);
}
function drawFixture(routes, target = el("map")) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 600 300"); svg.style.cssText = "width:100%;height:100%";
  const points = routes.flatMap(r => [...r.geometry, ...(r.position ? [r.position] : [])]);
  if (!points.length) { target.replaceChildren(node("p", "En attente du premier point GPS.", "help")); return; }
  const minX = Math.min(...points.map(p => p[0])), maxX = Math.max(...points.map(p => p[0]));
  const minY = Math.min(...points.map(p => p[1])), maxY = Math.max(...points.map(p => p[1]));
  const xy = p => [30 + (p[0] - minX) / (maxX - minX || 1) * 540, 270 - (p[1] - minY) / (maxY - minY || 1) * 240];
  for (const route of routes) {
    const line = document.createElementNS(svg.namespaceURI, "polyline");
    line.setAttribute("points", route.geometry.map(p => xy(p).join(",")).join(" "));
    line.setAttribute("fill", "none"); line.setAttribute("stroke", "#00694f"); line.setAttribute("stroke-width", "4"); svg.append(line);
    if (route.position) { const circle = document.createElementNS(svg.namespaceURI, "circle");
      const [x,y] = xy(route.position); circle.setAttribute("cx", x); circle.setAttribute("cy", y);
      circle.setAttribute("r", "9"); circle.setAttribute("fill", "#b45100"); svg.append(circle); }
  }
  target.replaceChildren(svg);
}
function scanStatus(text) {
  if (el("scan-status").textContent !== text) el("scan-status").textContent = text;
}
function stopScanner() {
  scanAttempt++;
  if (scanStream) scanStream.getTracks().forEach(track => track.stop());
  scanStream = undefined;
  const video = el("scan-video");
  video.pause(); video.srcObject = null; video.hidden = true;
}
function closeScanner() {
  stopScanner();
  if (el("scan-dialog").open) el("scan-dialog").close();
}
function scanFallback(attempt, text) {
  if (attempt !== scanAttempt) return;
  scanStatus(`${text} Saisissez la référence imprimée sous le code.`);
  el("scan-input").focus();
}
async function openScannedParcel(id) {
  const previous = selected;
  let parcel;
  try { parcel = await detail(id); } catch (error) { if (selected === id) selected = previous; throw error; }
  if (!parcel || selected !== id) return;
  setView("detail");
  const target = el("detail");
  const primary = [...target.querySelectorAll(".action .primary-action")]
    .find(control => !control.disabled && !control.closest("details:not([open])"));
  const inspection = !parcel.blocked && target.querySelector(".action > .inspection-panel");
  const proposal = primary?.textContent || (inspection ? "contrôle photo de l'emballage" : "");
  const parts = [`Colis ${id} ouvert par scan.`];
  if (parcel.blocked) parts.push("Remise interdite : traiter le blocage avant de poursuivre.");
  if (proposal) parts.push(`Action proposée : ${proposal}. Vérifiez puis confirmez vous-même : rien n'a été enregistré.`);
  else if (!parcel.blocked) parts.push("Aucune opération proposée pour l'instant : consultez le dossier.");
  el("message").textContent = parts.join(" ");
  (primary || target).focus();
}
async function openScanner() {
  const dialog = el("scan-dialog");
  stopScanner();
  const attempt = scanAttempt;
  el("scan-manual").reset(); scanStatus("");
  if (!dialog.open) dialog.showModal();
  el("scan-title").focus();
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia)
    return scanFallback(attempt, "Caméra indisponible : elle exige une page HTTPS et un navigateur compatible.");
  let formats = [];
  try {
    if ("BarcodeDetector" in window)
      formats = (await BarcodeDetector.getSupportedFormats()).filter(format => scanFormats.includes(format));
  } catch { formats = []; }
  if (!formats.length)
    return scanFallback(attempt, "Lecture automatique non prise en charge par ce navigateur (Safari sur iPhone, Firefox ou ordinateur, par exemple).");
  if (attempt !== scanAttempt) return;
  scanStatus("Ouverture de la caméra arrière…");
  let stream, detector;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
  } catch (error) {
    return scanFallback(attempt, ["NotAllowedError", "SecurityError"].includes(error?.name)
      ? "Accès à la caméra refusé : autorisez-le dans le navigateur pour scanner."
      : ["NotFoundError", "OverconstrainedError"].includes(error?.name) ? "Aucune caméra utilisable détectée."
        : "Caméra indisponible, peut-être utilisée par une autre application.");
  }
  if (attempt !== scanAttempt) { stream.getTracks().forEach(track => track.stop()); return; }
  scanStream = stream;
  const video = el("scan-video");
  video.srcObject = stream; video.hidden = false;
  try { await video.play(); detector = new BarcodeDetector({ formats }); } catch {
    if (attempt !== scanAttempt) return;
    stopScanner(); return scanFallback(scanAttempt, "Aperçu de la caméra impossible.");
  }
  if (attempt !== scanAttempt) return;
  scanStatus("Caméra active : visez le code du colis.");
  while (attempt === scanAttempt) {
    let codes = [];
    try { codes = await detector.detect(video); } catch { codes = []; }
    if (attempt !== scanAttempt) return;
    const id = codes.map(code => parseParcelCode(code.rawValue)).find(Boolean);
    if (id) { closeScanner(); return openScannedParcel(id); }
    if (codes.length) scanStatus("Code lu, mais ce n'est pas une référence de colis acceptée. Visez l'étiquette du colis.");
    await new Promise(resolve => setTimeout(resolve, 200));
  }
}
async function boot() {
  config = await (await fetch("/config")).json();
  el("network-link").hidden = !config.network_demo;
  config.demo_photos ||= [];
  el("space").textContent = ({ tour: "Tour de contrôle", terrain: "Terrain", suivi: "Suivi de mes colis" })[config.space] || config.space;
  el("refresh").onclick = () => act(refresh);
  setView("parcels");
  for (const control of el("mobile-nav").querySelectorAll("button"))
    control.onclick = () => setView(control.dataset.view);
  el("scan-open").onclick = () => act(openScanner);
  el("scan-close").onclick = closeScanner;
  el("scan-dialog").addEventListener("close", () => {
    stopScanner();
    if (!el("scan-open").hidden) el("scan-open").focus();
  });
  el("scan-manual").onsubmit = event => {
    event.preventDefault();
    act(async () => {
      const id = parseParcelCode(el("scan-input").value);
      if (!id) {
        scanStatus("Référence non reconnue. Formats acceptés : DEMO-001, identifiant de suivi à 36 caractères ou lien de suivi.");
        el("scan-input").focus(); return;
      }
      closeScanner(); await openScannedParcel(id);
    });
  };
  document.addEventListener("visibilitychange", () => { if (document.hidden) closeScanner(); });
  el("logout").onclick = () => act(async () => {
    if (config.auth_mode === "password") await request("identity", "/identity/logout", {});
    if (authClient && account) await authClient.logoutPopup({ account });
    resetSession(); message("");
  });
  el("entra").onclick = () => act(async () => {
    if (!config.client_id || !config.audience) throw new Error("Connexion Entra non configurée ; aucun accès de secours ouvert.");
    if (!window.msal) await loadLibrary("https://alcdn.msauth.net/browser/3.28.1/js/msal-browser.min.js");
    authClient = new msal.PublicClientApplication({ auth: {
      clientId: config.client_id, authority: `https://login.microsoftonline.com/${config.tenant}`,
      redirectUri: `${location.origin}/`,
    }, cache: { cacheLocation: "sessionStorage" } });
    await authClient.initialize();
    const result = await authClient.loginPopup({ scopes: [`api://${config.audience}/access_as_user`] });
    account = result.account; token = result.accessToken; await connected();
  });
  if (config.auth_mode === "password") {
    el("entra").hidden = true; el("manual-login").hidden = false;
    el("manual-login").open = !config.profile_switcher;
    el("password-login").onsubmit = event => {
      event.preventDefault();
      act(async () => {
        const submit = el("password-login").querySelector("button");
        submit.disabled = true;
        try {
          const result = await request("identity", "/identity/login", {
            username: el("username").value, password: el("password").value,
          });
          token = result.access_token;
          el("password").value = "";
          await connected();
        } finally { submit.disabled = false; }
      });
    };
  }
  if (config.local && config.profile_switcher) {
    el("entra").hidden = true; el("profiles").hidden = false;
    el("demo-toolbar").hidden = false;
    for (const [name, title, description] of profiles) {
      const option = node("option", `${title} · ${description}`); option.value = name;
      el("profile-switch").append(option);
      const shortcut = button(title, () => switchProfile(name));
      shortcut.className = "login-profile"; shortcut.append(node("span", description));
      el("profiles").append(shortcut);
    }
    el("profile-switch").onchange = event => act(() => switchProfile(event.target.value));
  }
}
act(boot);
