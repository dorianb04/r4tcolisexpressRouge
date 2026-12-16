"use strict";
let config, token, identity, selected, poll, authClient, account, map, mapReady = false;
let mapSource, markerLayer, routeLayer;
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
const message = text => { el("message").textContent = text; };
async function responseFor(service, path, body, method) {
  if (authClient && account) {
    const result = await authClient.acquireTokenSilent({
      account, scopes: [`api://${config.audience}/access_as_user`],
    });
    token = result.accessToken;
  }
  const response = await fetch((config[service] || "") + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { Authorization: `Bearer ${token}`, ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    if (response.status === 401 && config.auth_mode === "password" && token && path !== "/identity/login") {
      token = undefined; clearInterval(poll); location.reload();
    }
    const payload = await response.json().catch(() => ({ detail: `HTTP ${response.status}` }));
    const detail = payload.detail ?? payload.message ?? `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return response;
}
async function request(...args) { return (await responseFor(...args)).json(); }
async function showProof(parcelId, proofId) {
  const response = await responseFor("operations", `/operations/parcels/${encodeURIComponent(parcelId)}/proofs/${encodeURIComponent(proofId)}`);
  const url = URL.createObjectURL(await response.blob());
  const dialog = node("dialog"), image = node("img");
  image.src = url; image.alt = `Preuve enregistrée pour ${parcelId}`;
  image.style.cssText = "display:block;max-width:80vw;max-height:70vh";
  dialog.append(image, button("Fermer la preuve", () => dialog.close()));
  dialog.onclose = () => { URL.revokeObjectURL(url); dialog.remove(); };
  document.body.append(dialog); dialog.showModal();
}
async function act(action) {
  message("");
  try { await action(); } catch (error) { message(error.message); }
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
  el("identity").textContent = `ESPACE ${config.space.toUpperCase()} · ${identity.roles.join(", ")}`;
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
      const card = button("", () => detail(parcel.id));
      card.className = "parcel";
      card.append(node("strong", parcel.id),
        node("span", parcel.stage), document.createTextNode(" · "),
        node("span", parcel.blocked ? "Remise interdite" : parcel.condition, `badge ${parcel.blocked ? "blocked" : ""}`),
        node("p", parcel.next_action));
      return card;
    }));
  }
  if (selected) await detail(selected, preserveForm);
  if (identity.roles.some(r => ["Tour", "Support"].includes(r))) await fleet();
}
async function detail(id, preserveForm = false) {
  const parcel = await request("tracking", `/tracking/parcels/${encodeURIComponent(id)}`);
  selected = id;
  const target = el("detail");
  const previous = preserveForm ? target.querySelector(".action") : null;
  const previousVersion = target.dataset.version;
  target.dataset.version = String(parcel.version);
  target.replaceChildren(node("h2", id));
  target.append(node("span", parcel.authorization, `badge ${parcel.blocked ? "blocked" : ""}`));
  const facts = node("dl", undefined, "facts");
  for (const [label, value] of [
    ["Étape", parcel.stage], ["Contrôle", parcel.condition],
    ["Créneau de référence", date(parcel.reference_eta)], ["Estimation", date(parcel.eta)],
    ["Échéance contractuelle", date(parcel.contract_due)], ["Fiabilité", parcel.eta_status],
    ["Retard prévisionnel", parcel.delay_minutes === null ? "Non calculable" : `${parcel.delay_minutes} min`],
    ["Garde confirmée", parcel.holder || "Information restreinte"],
  ]) { const fact = node("div"); fact.append(node("dt", label), node("dd", value)); facts.append(fact); }
  target.append(facts, node("p", parcel.next_action));
  for (const constraint of parcel.constraints) target.append(node("p", `${constraint.reference} · ${constraint.reason}`, "alert"));
  for (const exception of parcel.exceptions) target.append(node("p", `${exception.kind} · ${exception.status} · ${exception.next_action}`, "alert"));
  const timeline = node("div", undefined, "timeline");
  for (const event of parcel.events) {
    const item = node("div", undefined, "event");
    item.append(node("strong", event.title), node("time", date(event.occurred_at)));
    if (event.data?.proof_id) item.append(button("Consulter la preuve", () => showProof(id, event.data.proof_id)));
    timeline.append(item);
  }
  target.append(timeline);
  if (previous) {
    if (previousVersion !== String(parcel.version)) {
      previous.querySelectorAll("button").forEach(button => { button.disabled = true; });
      previous.append(node("p", "Dossier modifié. Actualisez avant de valider une opération.", "alert"));
    }
    target.append(previous);
  } else if (identity.roles.some(r => ["Workshop", "Driver", "Tour"].includes(r))) actions(target, parcel);
}
function input(form, title, type = "text", value = "") {
  const label = node("label", title), field = node("input");
  field.type = type; field.value = value; label.append(field); form.append(label); return field;
}
function actions(target, parcel) {
  const form = node("div", undefined, "action"); form.append(node("h3", "Opérations autorisées par le serveur"));
  form.append(node("p", "Le contrôle porte sur l'état apparent et les vérifications réellement effectuées, pas sur le contenu invisible."));
  const destination = input(form, "Destination / camion", "text", parcel.blocked ? parcel.warehouse || "DEMO-TOURS" : "DEMO-T12");
  const tour = input(form, "Tournée", "text", "DEMO-TOUR");
  const photo = input(form, "Preuve photo (requise pour remise, échec ou retour)", "file");
  photo.accept = "image/png,image/jpeg";
  photo.setAttribute("capture", "environment");
  async function command(action, condition = "Conforme") {
    let proof;
    if (["deliver", "return", "fail"].includes(action)) {
      if (!photo.files[0]) throw new Error("Sélectionnez une preuve photo");
      const upload = new FormData(); upload.append("file", photo.files[0]);
      proof = await request("operations", `/operations/parcels/${parcel.id}/proofs?purpose=${action}`, upload);
    }
    await request("operations", `/operations/parcels/${parcel.id}/commands`, {
      event_id: crypto.randomUUID(), expected_version: parcel.version, action,
      occurred_at: new Date().toISOString(), destination: destination.value, truck: destination.value,
      tour: tour.value, condition, proof_id: proof?.id || null,
      note: condition === "Anomalie" ? "Emballage endommagé — contrôle atelier" : action === "fail" ? "Absent" : "",
    });
    message("Opération enregistrée."); await refresh();
  }
  if (identity.roles.some(r => ["Workshop", "Tour"].includes(r))) {
    for (const [title, action] of [["Réceptionner", "receive"], ["Contrôle conforme", "inspect"], ["Valider la sortie", "release"], ["Réceptionner le retour", "return"]])
      form.append(button(title, () => command(action)));
    form.append(button("Signaler une anomalie", () => command("inspect", "Anomalie")));
  }
  if (identity.roles.some(r => ["Driver", "Tour"].includes(r))) {
    form.append(button("Confirmer le chargement", () => command("load")), button("Confirmer la livraison", () => command("deliver")), button("Tentative : absent", () => command("fail")));
  }
  if (identity.roles.includes("Tour")) {
    form.append(button("Simuler un rappel ciblé", async () => {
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
  el("space").textContent = ({ tour: "Tour de contrôle", terrain: "Terrain", suivi: "Suivi de mes colis" })[config.space] || config.space;
  el("refresh").onclick = () => act(refresh);
  el("logout").onclick = () => act(async () => {
    if (config.auth_mode === "password") await request("identity", "/identity/logout", {});
    clearInterval(poll); token = undefined;
    if (authClient && account) await authClient.logoutPopup({ account });
    location.reload();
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
    el("entra").hidden = true; el("password-login").hidden = false;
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
  } else if (config.local) {
    el("entra").hidden = true; el("profiles").hidden = false;
    for (const name of ["client", "expediteur", "atelier", "chauffeur", "superviseur", "support"])
      el("profiles").append(button(name, async () => {
        const response = await fetch(`/demo/session/${name}`, { method: "POST" });
        if (!response.ok) throw new Error("Connexion locale refusée");
        token = (await response.json()).access_token; await connected();
      }));
  }
}
act(boot);
