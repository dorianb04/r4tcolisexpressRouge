"use strict";
let config, token, identity, selected, poll, authClient, account, map, mapReady = false;
let mapSource, markerLayer, routeLayer;
let sessionGeneration = 0, detailRequest = 0, switching = false;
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
function resetSession() {
  sessionGeneration++; detailRequest++;
  sessionController.abort(); sessionController = new AbortController();
  clearInterval(poll); clearPhotoUrls(); pendingProposals.clear();
  document.querySelectorAll("dialog[data-proof-dialog]").forEach(dialog => dialog.close());
  token = identity = selected = undefined;
  el("parcels").replaceChildren(); delete el("parcels").dataset.snapshot;
  el("detail").replaceChildren(node("h2", "Dossier du colis"), node("p", "Ouvrez un colis pour commencer."));
  delete el("detail").dataset.snapshot; delete el("detail").dataset.version;
  el("metrics").replaceChildren(); el("routes").replaceChildren();
  if (map) map.dispose();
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
  el("login").hidden = true; el("workspace").hidden = false; el("logout").hidden = false;
  const profile = profiles.find(p => identity.roles.includes(p[3]));
  el("identity").textContent = profile ? `ESPACE ${profile[1].toUpperCase()}` : "MON ESPACE";
  if (config.local) el("space").textContent = profile?.[1] || "Démo colis";
  el("workspace-title").textContent = profile?.[2] || "Mes colis";
  el("profile-switch").value = profile?.[0] || "";
  el("fleet-tab").hidden = !identity.roles.some(r => ["Tour", "Support"].includes(r));
  setView("parcels");
  if (poll) clearInterval(poll);
  await refresh();
  poll = setInterval(() => act(() => refresh(true)), 10000);
}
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
      card.append(node("strong", parcel.id),
        node("span", parcel.stage), document.createTextNode(" · "),
        node("span", parcel.blocked ? "Remise interdite" : parcel.condition, `badge ${parcel.blocked ? "blocked" : ""}`),
        node("p", parcel.next_action));
      return card;
    }));
  }
  if (!parcels.length) parcelList.replaceChildren(node("p", identity.roles.includes("Driver")
    ? "Aucun colis attendu. Ils apparaîtront ici lorsque l'atelier validera une sortie sur votre tournée."
    : "Aucun colis dans votre périmètre.", "muted"));
  if (selected && !parcels.some(p => p.id === selected)) {
    selected = undefined; clearPhotoUrls();
    el("detail").replaceChildren(node("h2", "Dossier indisponible"), node("p", "Ce colis ne fait plus partie de votre périmètre."));
  }
  if (selected) await detail(selected, preserveForm);
  if (identity.roles.some(r => ["Tour", "Support"].includes(r))) await fleet();
}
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
  const keyFacts = node("div", undefined, "key-facts");
  for (const [label, value] of [[parcel.eta_status === "Estimation actualisée" ? "Arrivée estimée" : "Créneau de référence", date(parcel.eta)], ["État du colis", parcel.condition]]) {
    const fact = node("div"); fact.append(node("span", label), node("strong", value)); keyFacts.append(fact);
  }
  target.append(keyFacts);
  if (parcel.blocked) target.append(node("p", "Remise interdite : traiter le blocage avant de poursuivre.", "alert"));
  else if (parcel.next_action !== "Poursuivre les opérations autorisées") target.append(node("p", parcel.next_action, "help"));
  const information = node("details"); information.append(node("summary", "Informations du colis"));
  const facts = node("dl", undefined, "facts");
  for (const [label, value] of [
    ["Étape", parcel.stage], ["Contrôle", parcel.condition],
    ["Créneau de référence", date(parcel.reference_eta)], ["Estimation", date(parcel.eta)],
    ["Échéance contractuelle", date(parcel.contract_due)], ["Fiabilité", parcel.eta_status],
    ["Retard prévisionnel", parcel.delay_minutes === null ? "Non calculable" : `${parcel.delay_minutes} min`],
    ["Garde confirmée", parcel.holder || "Information restreinte"],
  ]) { const fact = node("div"); fact.append(node("dt", label), node("dd", value)); facts.append(fact); }
  information.append(facts);
  for (const constraint of parcel.constraints) target.append(node("p", `${constraint.reference} · ${constraint.reason}`, "alert"));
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
}
function input(form, title, type = "text", value = "") {
  const label = node("label", title), field = node("input");
  field.type = type; field.value = value; label.append(field); form.append(label); return field;
}
function photoPicker(form) {
  const section = node("section", undefined, "photo-picker");
  section.append(node("h3", "Photo du colis"), node("p", config.demo_photos.length
    ? "Choisissez une image synthétique ou importez un fichier. Aucun diagnostic IA automatique."
    : "Importez une image PNG ou JPEG. La prise de vue directe n'est pas disponible.", "help"));
  section.append(node("p", "Photo jointe au contrôle ou à la preuve de remise, pas à la réception.", "help"));
  let selectedPhoto, previewUrl;
  const gallery = node("div", undefined, "photo-gallery");
  const selection = node("div", undefined, "photo-selection"); selection.hidden = true;
  selection.setAttribute("aria-live", "polite");
  const photo = input(section, "Importer une image · PNG/JPEG, 8 Mio maximum", "file");
  photo.accept = "image/png,image/jpeg";
  function choose(file, label, synthetic, caseId) {
    if (file.size > 8 * 1024 * 1024) throw new Error("Image limitée à 8 Mio");
    if (!["image/png", "image/jpeg"].includes(file.type)) throw new Error("Image PNG ou JPEG requise");
    if (previewUrl) { URL.revokeObjectURL(previewUrl); photoUrls.delete(previewUrl); }
    selectedPhoto = { file, label, synthetic };
    previewUrl = URL.createObjectURL(file); photoUrls.add(previewUrl);
    const preview = node("img"); preview.src = previewUrl; preview.alt = label;
    const clear = button("Retirer", () => {
      URL.revokeObjectURL(previewUrl); photoUrls.delete(previewUrl);
      selectedPhoto = undefined; previewUrl = undefined; photo.value = "";
      selection.hidden = true; gallery.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", "false"));
    }); clear.className = "secondary";
    selection.replaceChildren(preview, node("p", synthetic ? `Simulation : ${label}` : label), clear);
    selection.hidden = false;
    gallery.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.case === caseId)));
    photo.value = "";
  }
  for (const item of config.demo_photos) {
    const card = button("", async () => {
      const response = await fetch(item.url, { signal: sessionController.signal });
      if (!response.ok) throw new Error("Visuel de test indisponible");
      const file = new File([await response.blob()], `simulation-${item.id}.jpg`, { type: "image/jpeg" });
      choose(file, item.label, true, item.id);
    });
    card.className = "photo-card"; card.dataset.case = item.id; card.setAttribute("aria-pressed", "false");
    const image = node("img"); image.src = item.url; image.alt = item.description; image.loading = "lazy";
    card.append(image, node("span", item.label)); gallery.append(card);
  }
  if (config.demo_photos.length) section.insertBefore(gallery, section.querySelector("label"));
  photo.onchange = () => act(() => { if (photo.files[0]) choose(photo.files[0], photo.files[0].name, false); });
  section.append(selection); form.append(section);
  return () => selectedPhoto;
}
function actions(target, parcel) {
  const form = node("div", undefined, "action"); form.append(node("h3", "Prochaine action"));
  form.append(node("p", "Le contrôle porte sur l'état apparent. La décision reste humaine.", "help"));
  const fields = node("details"); fields.append(node("summary", "Destination et tournée"));
  const destination = input(fields, "Destination / camion", "text", parcel.blocked ? parcel.warehouse || "DEMO-TOURS" : "DEMO-T12");
  const tour = input(fields, "Tournée", "text", "DEMO-TOUR"); form.append(fields);
  const photo = photoPicker(form);
  async function command(action, condition = "Conforme") {
    const selectedPhoto = photo();
    let proof;
    if (["deliver", "return", "fail"].includes(action) || (action === "inspect" && selectedPhoto)) {
      if (!selectedPhoto) throw new Error("Choisissez une image ou importez une preuve photo avant de valider.");
      const upload = new FormData(); upload.append("file", selectedPhoto.file);
      proof = await request("operations", `/operations/parcels/${parcel.id}/proofs?purpose=${action}`, upload);
    }
    await request("operations", `/operations/parcels/${parcel.id}/commands`, {
      event_id: crypto.randomUUID(), expected_version: parcel.version, action,
      occurred_at: new Date().toISOString(), destination: destination.value, truck: destination.value,
      tour: tour.value, condition, proof_id: proof?.id || null,
      note: action === "fail" ? "Absent" : [
        condition === "Anomalie" ? "Emballage endommagé — contrôle atelier" : "",
        selectedPhoto?.synthetic ? `Visuel synthétique de démonstration : ${selectedPhoto.label}` : "",
      ].filter(Boolean).join(" · "),
    });
    message("Opération enregistrée."); await refresh();
  }
  const openTransfer = parcel.transfers?.some(t => !t.received);
  const primary = parcel.blocked ? null : parcel.stage === "Prise en charge" ? "receive"
    : parcel.stage === "Préparation" ? openTransfer ? "load" : parcel.condition === "Conforme" ? "release" : "inspect"
    : parcel.stage === "Acheminement" ? "deliver" : null;
  const other = node("details"); other.append(node("summary", "Autres opérations"));
  const otherActions = node("div", undefined, "other-actions"); other.append(otherActions);
  function operation(title, action, condition = "Conforme") {
    const control = button(title, () => command(action, condition));
    if (action === primary && condition === "Conforme") {
      control.className = "primary-action";
      if (["receive", "release", "load"].includes(action)) form.insertBefore(control, form.querySelector(".photo-picker"));
      else form.append(control);
    } else { control.className = "secondary"; otherActions.append(control); }
  }
  if (identity.roles.some(r => ["Workshop", "Tour"].includes(r))) {
    for (const [title, action] of [["Réceptionner", "receive"], ["Contrôle conforme", "inspect"], ["Valider la sortie", "release"], ["Réceptionner le retour", "return"]])
      operation(title, action);
    operation("Signaler une anomalie", "inspect", "Anomalie");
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
  const routes = await request("mobility", "/mobility/fleet");
  el("routes").replaceChildren(...routes.map(route => {
    const box = node("div", undefined, "route");
    box.append(node("strong", route.truck), node("span", `${route.tour} · ${route.status} · ${route.source}`));
    if (identity.roles.includes("Tour")) {
      box.append(button("Démarrer", async () => {
        await request("mobility", `/mobility/routes/${route.tour}/start`, {});
        await request("mobility", `/mobility/routes/${route.tour}/tick`, {}); await refresh();
      }), button("Bouchon simulé +22 min", async () => {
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
  if (!map && !config.local) {
    try {
      if (!window.atlas) {
        if (!el("atlas-style")) {
          const style = node("link"); style.id = "atlas-style"; style.rel = "stylesheet";
          style.href = "https://atlas.microsoft.com/sdk/javascript/mapcontrol/3/atlas.min.css";
          document.head.append(style);
        }
        await loadLibrary("https://atlas.microsoft.com/sdk/javascript/mapcontrol/3/atlas.min.js");
      }
      const authorization = await request("mobility", "/mobility/maps-token");
      map = new atlas.Map("map", {
        center: routes[0]?.geometry[0] || [2.35, 48.85], zoom: 10, language: "fr-FR",
        authOptions: { authType: "anonymous", clientId: authorization.client_id,
          getToken: (resolve, reject) => request("mobility", "/mobility/maps-token").then(r => resolve(r.token)).catch(reject) },
      });
      map.events.add("ready", () => {
        mapSource = new atlas.source.DataSource(); map.sources.add(mapSource);
        routeLayer = new atlas.layer.LineLayer(mapSource, undefined, { strokeColor: "#00694f", strokeWidth: 4, filter: ["==", ["geometry-type"], "LineString"] });
        markerLayer = new atlas.layer.BubbleLayer(mapSource, undefined, { color: "#b45100", radius: 9, filter: ["==", ["geometry-type"], "Point"] });
        map.layers.add([routeLayer, markerLayer]); mapReady = true; paint(routes);
      });
      el("map-status").textContent = "Fond Azure Maps · positions et perturbations simulées.";
    } catch (error) { el("map-status").textContent = `Carte indisponible : ${error.message}`; }
  } else if (config.local) {
    el("map-status").textContent = "Mode local : tracé de test, sans appel ni fond Azure Maps. Le déploiement utilise Azure Maps.";
    drawFixture(routes);
  }
  if (mapReady) paint(routes);
}
function paint(routes) {
  const features = [];
  for (const route of routes) {
    features.push(new atlas.data.Feature(new atlas.data.LineString(route.geometry)));
    if (route.position) features.push(new atlas.data.Feature(new atlas.data.Point(route.position)));
  }
  mapSource.setShapes(features);
}
function drawFixture(routes) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 600 300"); svg.style.cssText = "width:100%;height:100%";
  const points = routes.flatMap(r => r.geometry); if (!points.length) return;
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
  el("map").replaceChildren(svg);
}
async function boot() {
  config = await (await fetch("/config")).json();
  config.demo_photos ||= [];
  el("space").textContent = ({ tour: "Tour de contrôle", terrain: "Terrain", suivi: "Suivi de mes colis" })[config.space] || config.space;
  el("refresh").onclick = () => act(refresh);
  setView("parcels");
  for (const control of el("mobile-nav").querySelectorAll("button"))
    control.onclick = () => setView(control.dataset.view);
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
