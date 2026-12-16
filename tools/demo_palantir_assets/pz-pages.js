/* ===== Palantir des colis · pages de la tour : À traiter, Imprévus, Tournées, SLA ===== */
const INC_TPL={id:'pz-neige',name:'Blizzard secteur Lyon (texte brut, lu par Decision-1.1)',text:IMP.text||'Neige et verglas sur le Lyonnais.',type:'Météo → route fermée',grav:'Bloquante',zone:'LYO',conf:Math.max(...Object.values(((IMP.incident||{}).type||{}).p||{x:.9})),hub:2};
if(R.TPL&&!R.TPL.some(t=>t.id===INC_TPL.id))R.TPL.unshift(INC_TPL);
const myInc=()=>(R.INCS||[]).find(i=>i.tpl&&i.tpl.id===INC_TPL.id);
function fireIncident(){if(ST.fired)return;ST.fired=true;if(!myInc()&&R.ingest)R.ingest(INC_TPL).catch(()=>{});R.toast&&R.toast(`<b>07:40 · imprévu reçu</b> · ${esc(INC_TPL.name)} : ouvrez « Imprévus »`,'bad');refresh()}
/* ---------- Imprévus : lecture Decision-1.1 ---------- */
function decisionCard(){
  const d=RC.decision||{},live=P.live&&P.live.impact,lat=live&&live.latency_ms!=null?live.latency_ms:d.latence_ms;
  const qa=ST.wi?`<div class="pz-q"><div class="to">${ic('check',14)} Réponse enregistrée · ${esc(QLM.to_role||'Tour de contrôle')}</div><div class="qq">« ${esc(QLM.question||'')} »</div><span class="pz-stamp ok">${ic('check',15,3)} ${ST.wi==='oui'?'Oui':'Non'} · plan « si ${ST.wi} » retenu</span>${byLine('wi')} <a href="#tours" class="btn sm" style="margin-left:8px" data-pzgo="tours">Voir le plan et l'écart à valider</a></div>`
    :`<div class="pz-q"><div class="to">${ic('q',14)} Question à la tour · variable la plus incertaine</div><div class="qq">« ${esc(QLM.question||'')} »</div><div class="mut sm" style="margin:-4px 0 10px">${esc(QLM.reason||'')} · p(touché) ${pr(CLM.p_affected)} · ${route(CLM.route)}</div>
    <div class="pz-wi" style="margin:0 0 10px"><div class="o"><small>Si oui</small><b>${eur((W.if_true||{}).expected_penalty_eur)}</b><span class="mut sm">pénalités espérées · ${fmt((W.if_true||{}).km,0)} km</span></div><div class="o"><small>Si non</small><b>${eur((W.if_false||{}).expected_penalty_eur)}</b><span class="mut sm">pénalités espérées · ${fmt((W.if_false||{}).km,0)} km</span></div></div>
    <div class="act"><button class="pz-btn ok" data-pzact="wi:oui" ${gate('question.repondre')}>${ic('check',16)} Oui</button><button class="pz-btn no" data-pzact="wi:non" ${gate('question.repondre')}>${ic('x',16)} Non</button><span class="pz-stake" style="margin:0;flex:1"><span>Enjeu de la réponse</span><b>${eur(W.stake_eur,0)}</b></span></div><div class="pz-src">${badge('plan_avant')}</div></div>`;
  return `<div class="pz-dec"><div class="pz-model" style="margin:0 0 12px"><span class="orb"></span><div style="flex:1"><b>Lecture Microsoft-Decision-1.1</b><div class="mut sm">${d.questions||''} questions en une requête · ${d.jetons||''} jetons générés · le solveur consomme la matrice telle quelle</div></div><div style="text-align:right"><b class="pz-big ai" style="font-size:30px;margin:0">${fmt(lat,0)} ms</b><span class="mut xs">${live?'latence mesurée à l\'instant':'connexion ouverte · ≈ '+(d.latence_neuve_s||1)+' s à froid'}</span></div>${badge('impact')}</div>
  ${qa}
  <details class="pz-raw" ${ST.raw?'open':''}><summary>Texte brut reçu à ${hm(IMP.received_at)} · empreinte ${shortHash(IMP.source_sha256)}</summary><div class="pz-msg" style="min-height:0;margin-top:8px">${esc(IMP.text||'')}</div></details>
  ${heatPanel()}
  <p style="margin:10px 0 0"><a href="#" class="pz-link" data-pzact="face:1">${ST.face?'Masquer':'Ce qu\'aurait vu un if/else'} ${ic(ST.face?'prev':'next',12)}</a></p>${ST.face?facePanel():''}</div>`;
}
/* ---------- Tournées : plan du solveur et écart à valider ---------- */
function accChip(m){const t=(m.stops||[]).map(s=>s.place||'').join(' ');const v=/mand/i.test(t),z=['VAN-TRS-02','VAN-ISY-01','VAN-TRS-01'].includes(m.vehicle_id);return (v?'<span class="chip bad">Vertbaudet</span> ':'')+(z?'<span class="chip bad">Zara</span>':'')}
function toursBlock(){
  const plan=PLAN();if(!plan)return '';const k=plan.kpis||{},b=k.baseline_fifo,inc=R.incSel,canVal=!!ST.wi;
  const kp=ST.fifo&&b?b:k;
  return `<div class="card pz-plan" style="margin-top:14px"><div class="pz-vqh"><div><h3 style="margin:0">Plan du solveur de flotte ${ST.wi?`· réponse « ${ST.wi} »`:'· proposé'}</h3><span class="mut sm">objectif strict : garde › pénalités espérées › km › CO₂ · relais de camionnette en camionnette à Bourges et Lyon</span></div>
   <div class="seg" role="group" aria-label="Allocation"><button data-pzact="fifo:1" aria-pressed="${ST.fifo}">Premier arrivé, premier servi</button><button data-pzact="fifo:0" aria-pressed="${!ST.fifo}">Par valeur</button></div></div>
   ${b?'':`<p class="mut sm">Comparaison indisponible : le plan ne fournit pas kpis.baseline_fifo.</p>`}
   ${kpiGrid(kp,ST.fifo?null:b)}
   <div class="pz-grid pz-g2" style="margin-top:12px;align-items:start"><div><h4>Missions modifiées</h4>${missionsList(plan,8).replace(/<div class="pz-mi chg"><b>(VAN-[A-Z]+-\d+)<\/b>/g,(m0,v)=>{const mm=(plan.missions||[]).find(x=>x.vehicle_id===v)||{};return `<div class="pz-mi chg"><b>${v}<br>${accChip(mm)}</b>`})}</div>
   <div><h4>Valeur du m³ par corridor</h4>${m3Bars(plan)}</div></div>
   <h4 style="margin-top:14px">Écart à valider · ${(plan.diff||[]).length} camionnettes</h4><div class="pz-diff">${(plan.diff||[]).map(d=>`<div class="d"><b>${esc(d.vehicle_id)}</b><span>${esc(nicediff(d.change))}</span></div>`).join('')||'<p class="mut sm">Aucun écart avec le plan en cours.</p>'}</div>
   <div style="display:flex;gap:10px;align-items:center;margin-top:12px;flex-wrap:wrap">${ST.val?`<span class="pz-stamp ok">${ic('shield',15)} Plan validé</span>${byLine('val')}`:ST.ref?`<span class="pz-stamp bad">Plan refusé</span>${byLine('ref')}`:`<button class="btn pri" data-pzact="val:1" ${canVal?gate('plan.valider'):'disabled'}>${ic('check',14)} Valider</button><button class="btn dng" data-pzact="ref:1" ${canVal?gate('plan.refuser'):'disabled'}>Refuser</button><span class="mut sm">${canVal?'il valide un écart, pas chaque affectation':'répondez d\'abord à la question de l\'imprévu'}</span>`}${inc&&inc.status==='proposal'?'<span class="chip warn">replanification de la tour en attente</span>':''}</div>
   <div class="pz-src">${badge(ST.wi==='oui'?'plan_oui':ST.wi==='non'?'plan_non':'plan_avant')}<span>FleetPlan v1 · ${esc(plan.inputs_sha256||'')}</span></div></div>`;
}
/* ---------- SLA et indemnités : pilotage du ROI ---------- */
function roiBlock(){
  const inf=ROI.infra||{},pru=ROI.prudent||{},pe=LBY.perdus||{},prot=protege(),rep=LBY.rep||{};
  const s1=prot-inf.s1_min,s1b=prot-inf.s1_max,s2=prot-inf.s2;
  const c=(h,v,p,cls='')=>`<div class="pz-card ${cls}" style="padding:14px 16px"><h4>${h}</h4><span class="pz-big ${cls==='glow'?'lime':cls==='bad'?'bad':''}" style="font-size:34px">${v}</span><p>${p}</p></div>`;
  return `<div class="card" style="margin-top:14px"><div class="pz-vqh"><div><h3 style="margin:0">Pilotage du ROI · premier mois</h3><span class="mut sm">valeur protégée par vos actions, moins le coût de l'infrastructure · chaque ligne est sourcée dans docs/ROI.md</span></div>${FICTIF}</div>
  <div class="pz-grid pz-g4" style="margin-top:10px">${c('Colis perdus remboursés',eur(4606,0),`dont <b>${eur(pe.eur,0)}</b> du 1er au 14/12 ; 203 des 283 perdus sont des grands comptes`,'bad')}${c('Exposition SLA',eur(VAL.sla.eur,0),esc(VAL.sla.detail))}${c('Représentations',fmt(rep.count||840),'passages « En livraison → En transit » (ROI §6)')}${c('Infrastructure',`${eur(inf.s1_min,0)} – ${eur(inf.s1_max,0)}`,`par mois (scénario 1) · <b>${eur(inf.s2,2)}</b> optimisé (ROI §7)`)}</div>
  <div class="pz-grid" style="grid-template-columns:1.4fr 1fr;gap:12px;margin-top:12px"><div class="pz-card"><h4>Valeur protégée par vos actions</h4>${arrived().map(k=>`<div class="pz-wf"><span class="l">${esc(VAL[k].label)}<small>${esc(VAL[k].source)}</small></span><div class="t"><i style="left:0;width:${isProt(k)?VAL[k].eur/Math.max(1,enJeu())*100:0}%"></i></div><b class="pz-num" style="color:${isProt(k)?'var(--lime)':'var(--mut)'}">${isProt(k)?'+':''}${eur(VAL[k].eur,0)}</b></div>`).join('')}<div class="pz-wf tot"><span class="l">Valeur protégée</span><div class="t"><i style="left:0;width:${prot/Math.max(1,enJeu())*100}%"></i></div><b class="pz-num">${eur(prot,0)}</b></div></div>
  <div style="display:grid;gap:12px;align-content:start">${c('Solde du premier mois',eur(s1,0),`à ${eur(s1b,0)} selon l'activité (scénario 1) ; ${eur(s2,0)} optimisé`,s1>0?'glow':'bad')}${c('Borne prudente du dossier',eur(pru.solde_min,2),`${eur(pru.total,0)} de dépenses évitées − ${eur(inf.s1_min,2)} (${esc(pru.source||'')})`)}</div></div>
  <p class="mut xs" style="margin-top:8px">Montants en jeu si les départs et les pertes sont évités : hypothèses à confirmer, pas des gains constatés. Hors coûts de développement et consommations non chiffrées.</p></div>`;
}
/* ---------- branchement sur les pages du template ---------- */
window.PZ_PAGE=k=>{
  const pg=$('#p-'+k);if(!pg)return;
  if(k==='todo'){const h=$('p',pg);h&&h.insertAdjacentHTML('afterend',todoBlock());bindTodo(pg)}
  else if(k==='tours'){const h=$('p',pg);h?h.insertAdjacentHTML('afterend',toursBlock()):pg.insertAdjacentHTML('beforeend',toursBlock())}
  else if(k==='sla'){pg.insertAdjacentHTML('beforeend',roiBlock())}
  else if(k==='inc'){const tl=$('.tools',pg);tl&&tl.insertAdjacentHTML('afterend',liveBox());const inc=R.incSel;if(inc&&inc.tpl&&inc.tpl.id===INC_TPL.id){const col=$$('.split>.card',pg)[1];col&&col.insertAdjacentHTML('afterbegin',decisionCard());const rw=$('.pz-raw',pg);rw&&rw.addEventListener('toggle',()=>{ST.raw=rw.open})}const lb=$('#pz-live-go',pg);lb&&(lb.onclick=()=>readLive($('#pz-live-t',pg).value))}
  $$('[data-pzact]',pg).forEach(b=>b.onclick=e=>{e.preventDefault();act(b.dataset.pzact)});
  $$('[data-pzgo]',pg).forEach(b=>b.onclick=e=>{e.preventDefault();R.go(b.dataset.pzgo)});
  countUp(pg);
};
/* ---------- carte : comptes à risque, corridors, plan ---------- */
let mapKey='';
function mapSync(){
  const pins=[{ll:PLACES['saint-mande']||DEP.PAR,label:`Vertbaudet · ${ST.prot.vertbaudet?'protégé':'à risque'}`,cls:ST.prot.vertbaudet?'ok':'bad',dx:1},{ll:DEP.TRS,label:`Zara · ${ST.prot.zara?'protégé':'à risque'}`,cls:ST.prot.zara?'ok':'bad',dx:-1}];
  const spec={snow:ST.fired,corr:ST.fired,relays:true,plan:PLAN(),pins};
  const key=JSON.stringify([ST.fired,ST.wi,ST.prot,MAPX.mode]);if(key===mapKey)return;mapKey=key;MAPX.set(spec);
}
/* ---------- horloge : l'imprévu arrive à 07:40 ---------- */
setInterval(()=>{if(!ST.fired&&(myInc()||(R.sim&&R.sim.t>=T_INC)))fireIncident();if(MAPX.mode&&!mapKey.includes(MAPX.mode))mapSync()},400);
const foot=$('.side .foot');foot&&foot.insertAdjacentHTML('beforeend',`<div style="margin-top:8px">${FICTIF}</div><div class="mut" style="margin-top:4px;font-size:10.5px">Zara, Vertbaudet et les colis viennent du jeu synthétique fourni. Le simulé est marqué comme tel. Tour de contrôle : template d'un collègue de l'équipe.</div>`);
MAPX.init();mapSync();
if(R.PAGE&&R.RENDER&&R.RENDER[R.PAGE])R.RENDER[R.PAGE]();
/* lien direct pour répéter la démo : ?etat=fire,protect:zara,wi:oui&ouvrir=account:zara */
const QP=new URLSearchParams(location.search);
(QP.get('etat')||'').split(',').filter(Boolean).forEach(a=>{if(a==='fire')fireIncident();else act(a)});
{const op=QP.get('ouvrir');if(op){const[t,id]=op.split(':');setTimeout(()=>R.openDrawer({t,id:t==='parcel'?+id:id}),600)}}
/* ---------- en-tête : source, identité, actualiser ---------- */
function header(){
  const M=P.mode||{},sp=$('.top .sp');if(!sp)return;let h=$('#pz-head');if(!h){sp.insertAdjacentHTML('afterend','<div id="pz-head" class="pz-head"></div>');h=$('#pz-head')}
  const live=M.mode==='direct',asof=M.as_of?new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit'}).format(new Date(M.as_of)):'';
  const opts=[['Tour de contrôle','Quai'],['Tour de contrôle'],['Superviseur de dépôt'],['Support'],['Quai'],['Direction']];
  h.innerHTML=`<span class="pz-mode ${live?'live':'snap'}" title="${esc(M.erreur||('source : '+M.source))}">${live?'<i></i>direct':'instantané'+(asof?' du '+asof:'')}</span><button class="ib" id="pz-refresh" aria-label="Actualiser" title="Actualiser (relire la source)">${ic('route',15)}</button>
  <div class="pz-user" title="${esc(CAP.simule?(CAP.libelle||'identité simulée (mode local)'):'connexion Fabric (Entra)')}">${ic('user',15)}<div><b>${esc(CAP.nom||'Non connecté')}</b><small>${esc((CAP.roles||[]).join(' · ')||'aucun rôle')}${CAP.simule?' · <span class="pz-sim">identité simulée (mode local)</span>':''}</small></div>${CAP.simule&&SRCX&&SRCX.changerRoles?`<select id="pz-roles" aria-label="Rôles du profil de démonstration">${opts.map(o=>`<option value="${esc(o.join('|'))}" ${o.join('|')===(CAP.roles||[]).join('|')?'selected':''}>${esc(o.map(x=>x.split(' ')[0]).join(' + '))}</option>`).join('')}</select>`:''}</div>`;
  $('#pz-refresh').onclick=()=>location.reload();
  const sel=$('#pz-roles');sel&&(sel.onchange=()=>SRCX.changerRoles(sel.value.split('|')).then(c=>{Object.assign(CAP,c);header();refresh();R.toast&&R.toast(`Profil de démonstration : ${esc(c.roles.join(' + '))} (identité simulée)`)}));
}
/* ---------- imprévu en texte libre : lecture en direct par la source ---------- */
function liveBox(){
  const lv=ST.live;
  return `<div class="card pz-livebox"><div class="pz-vqh" style="margin:0 0 8px"><div><h3 style="margin:0">Lire un texte d'imprévu avec Decision-1.1</h3><span class="mut sm">${P.mode&&P.mode.mode==='direct'?'lecture en direct par le serveur (r4t_ai.impact)':'mode instantané : la matrice enregistrée sera utilisée'}</span></div>${lv?`<span class="chip ${lv.ok?'ok':'warn'}">${lv.ok?`lu en direct en ${fmt(lv.ms,0)} ms`:esc(lv.err||'repli sur la matrice enregistrée')}</span>`:''}</div>
  <div style="display:flex;gap:8px;align-items:flex-start"><textarea id="pz-live-t" rows="2" style="flex:1" aria-label="Texte de l'imprévu">${esc(IMP.text||'')}</textarea><button class="btn pri" id="pz-live-go">${ic('brain',14)} Lire</button></div></div>`;
}
function readLive(text){
  const t0=performance.now();R.toast&&R.toast('Lecture du texte par Decision-1.1…');
  const done=(ok,res,err)=>{ST.live={ok,ms:ok?(res.latency_ms!=null?res.latency_ms:performance.now()-t0):null,err};if(ok&&res.impact){Object.keys(IMP).forEach(k=>delete IMP[k]);Object.assign(IMP,res.impact);if(res.plans){const p=res.plans;if(p.avant)PL3.avant=p.avant;if(p.si_oui)PL3.oui=p.si_oui;if(p.si_non)PL3.non=p.si_non}}INC_TPL.text=text||INC_TPL.text;fireIncident();R.go('inc')};
  if(!SRCX||!SRCX.imprevu){done(false,null,'aucune source');return}
  SRCX.imprevu(text).then(r=>done(!!(r&&r.impact&&r.impact.incident),r,r&&r.erreur),e=>done(false,null,'repli : '+(e.message||e)));
}
window.PZ_TODO_COUNT=()=>items().filter(x=>!x.done).length;
{const b=$('[data-b="todo"]');if(b){b.title='Exceptions prioritaires (valeur en jeu)';b.parentElement.title='À traiter : exceptions prioritaires, triées par valeur en jeu'}}
/* libellés de la carte : Issy masqué au faible zoom (Azure Maps) */
{const lz=()=>{const M=R.MAP&&R.MAP();if(!M)return;const z=M.getCamera().zoom;document.body.classList.toggle('pz-lowzoom',z<7.5)};const w=setInterval(()=>{const M=R.MAP&&R.MAP();if(M&&R.MAPOK){clearInterval(w);M.events.add('zoomend',lz);lz()}},500)}
header();
window.PZ.state=ST;window.PZ.act=act;window.PZ.fire=fireIncident;
