/* R4T · source de données « locale » de la tour de contrôle.
 * Contrat commun (window.R4T_SOURCE), quatre opérations asynchrones :
 *   etat()                    -> {plans:{avant,si_oui,si_non}, croyances:[...], impact, comptes, as_of, mode}
 *   imprevu(texte)            -> {impact, plans?, latency_ms, mode}
 *   repondre(questionId, rep) -> {ok, mode}
 *   capacites()               -> {sujet, nom, roles:[...], actions:[...], simule}
 *   positions()               -> {mode, fetched_at, positions:[{truck, tour, lat, lon, occurred_at, eta, simulated, prev}]}
 * Servie par `python tools/demo_palantir.py --serve` (127.0.0.1), sinon instantané embarqué.
 * Aucune identité n'est inventée : hors Rayfin, le profil est marqué « identité simulée (mode local) ». */
(()=>{
  const cfg=window.R4T_CONFIG||{};
  const base=cfg.apiBase!=null?cfg.apiBase:(/^https?:$/.test(location.protocol)?'':null);
  const LIMITE_MS=cfg.timeoutMs||8000;
  const delai=(p,ms)=>Promise.race([p,new Promise((_,ko)=>setTimeout(()=>ko(new Error('délai dépassé')),ms))]);
  const api=(chemin,corps)=>delai(fetch(base+chemin,corps?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corps)}:{headers:{Accept:'application/json'}}).then(r=>{if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}),LIMITE_MS);
  const ROLES={
    'Tour de contrôle':['plan.valider','plan.refuser','question.repondre','question.poser','compte.proteger','enlevement.affecter','expediteurs.prevenir'],
    'Superviseur de dépôt':['enlevement.affecter','question.poser'],
    'Support':['compte.proteger','expediteurs.prevenir'],
    'Quai':['quai.repondre'],
    'Direction':[]
  };
  const profil=roles=>({sujet:'demo-local',nom:'Profil de démonstration',roles,actions:[...new Set(roles.flatMap(r=>ROLES[r]||[]))],simule:true,libelle:'identité simulée (mode local)'});
  const choisis=()=>{try{const r=JSON.parse(sessionStorage.getItem('r4t.roles.demo')||'null');if(Array.isArray(r)&&r.length)return r}catch(e){}return ['Tour de contrôle']};
  window.R4T_ROLES=ROLES;
  window.R4T_SOURCE_LOCALE={
    nom:'locale',
    etat(){if(base===null)return Promise.resolve({mode:'instantane'});return api('/api/etat').catch(e=>({mode:'instantane',erreur:String(e.message||e)}))},
    imprevu(texte){if(base===null)return Promise.reject(new Error('instantané : lecture en direct indisponible sans serveur local'));return api('/api/imprevu',{texte})},
    repondre(questionId,reponse){if(base===null)return Promise.resolve({ok:true,mode:'instantane'});return api('/api/reponse',{question_id:questionId,reponse}).catch(e=>({ok:false,erreur:String(e.message||e)}))},
    positions(){if(base===null)return Promise.resolve({mode:'instantane',positions:[]});return api('/api/positions').catch(e=>({mode:'instantane',positions:[],erreur:String(e.message||e)}))},
    capacites(){return Promise.resolve(profil(choisis()))},
    changerRoles(roles){sessionStorage.setItem('r4t.roles.demo',JSON.stringify(roles));return Promise.resolve(profil(roles))}
  };
  if(!window.R4T_SOURCE&&(cfg.source||'locale')==='locale')window.R4T_SOURCE=window.R4T_SOURCE_LOCALE;
})();
