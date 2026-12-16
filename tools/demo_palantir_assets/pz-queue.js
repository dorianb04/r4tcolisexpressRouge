/* ===== Palantir des colis · la file des décisions que la machine ne prend pas seule ===== */
const ROI=RC.roi||{},LBY=Object.fromEntries((ROI.lignes||[]).map(l=>[l.id,l]));
const ZA=ACC.zara||{},VB=ACC.vertbaudet||{},CACE=(RC.cac||{}).entreprise||500;
const T_INC=Date.UTC(2026,11,17,7,40);
const W=[PL3.avant,PL3.oui,PL3.non].map(p=>p&&p.what_if).find(w=>w&&w.variable)||{};
const CLM=(IMP.corridors||[]).find(c=>/Lyon>Marseille/.test(c.corridor))||{};
const SRCX=window.R4T_SOURCE;
const BC=('BroadcastChannel' in window)?new BroadcastChannel('r4t-tour'):null;
const Q={fired:false,ans:null,done:{},by:{},active:null,pinned:null,open:{},collapsed:false,quai:null,view:(CAP.roles||[]).length===1&&CAP.roles[0]==='Quai'?'quai':'tour',journal:false};
const hmS=ms=>new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',hour:'2-digit',minute:'2-digit'}).format(ms);
const now=()=>R.sim?R.sim.t:Date.now();
const planOf=()=>Q.ans==='oui'?(PL3.oui||PL3.avant):Q.ans==='non'?(PL3.non||PL3.avant):PL3.avant;
const accOf=(p,k)=>((p||{}).accounts||{})[k]||{};
const nicediff=s=>String(s||'').replace(/(\w+)\|([^|→.]+)\|([^|→.]+)/g,'$1 $2 › $3').replace(/(\w+)\|([^|→.]+)/g,'$1 $2');
const VAL={
  zara:{label:'Zara protégé',eur:(ZA.ca_an||0)/12+CACE,src:'CA mensuel + coût d\'acquisition évité · ROI §1, §4, §8'},
  vertbaudet:{label:'Vertbaudet protégé',eur:(VB.ca_an||0)/12+CACE,src:'CA mensuel + coût d\'acquisition évité · ROI §1, §4, §8'},
  sla:{label:'Dépassements de SLA évités',eur:(LBY.sla||{}).eur||744,src:(LBY.sla||{}).source||'tableau de bord SLA'},
  perdus:{label:'Garde : colis perdus évités',eur:(LBY.perdus||{}).eur||4306,src:(LBY.perdus||{}).source||'ROI §5'}
};
const GAINS={plan:['zara','sla'],vb:['vertbaudet'],q710:['perdus']};
const gained=()=>Object.entries(GAINS).filter(([d])=>Q.done[d]&&Q.done[d]!=='refuse'&&Q.done[d]!=='non'&&Q.done[d]!=='autre').flatMap(([,v])=>v);
const protege=()=>gained().reduce((a,k)=>a+VAL[k].eur,0);
const zaraIds=p=>new Set(((p||{}).parcels||[]).filter(x=>String(x.account_id)===String(ZA.sender_id)).map(x=>String(x.parcel_id)));
const vansWith=(p,ids)=>((p||{}).missions||[]).filter(m=>(m.stops||[]).some(s=>[...(s.parcels_in||[]),...(s.parcels_out||[])].some(x=>ids.has(String(x))))).map(m=>m.vehicle_id);
const flagged=()=>((PL3.avant||{}).flagged||((PL3.avant||{}).parcels||[]).filter(x=>x.status==='flagged'));
const LL=k=>PLACES[k]||DEP.LYO;
/* ---------- les décisions ---------- */
function decisions(){
  const d=[],dec=RC.decision||{},inc=IMP.incident||{},sev=inc.severity_levels||{},plan=planOf(),k=(plan||{}).kpis||{},z=accOf(plan,'zara'),v=accOf(PL3.avant,'vertbaudet'),zf=z.fifo||{},vf=v.fifo||{};
  const lat=(P.live&&P.live.latency_ms)||dec.latence_ms;
  if(Q.fired)d.push({id:'a7',urg:30,stake:W.stake_eur||0,ic:'alert',title:'Neige sur Lyon : une seule question avant de replanifier',
    q:'L\'A7 vers Marseille est-elle perturbée ?',qlong:W.question,
    happened:`${hm(IMP.received_at)} · texte brut lu par <b>Decision-1.1 en ${fmt(lat,0)} ms</b> : neige bloquante (${pr(sev.bloquante)}), ${(IMP.corridors||[]).length} couloirs évalués ; Lyon›Marseille incertain (<b>${pr(CLM.p_affected)}</b>).`,
    propose:'Répondre à cette seule question : je replanifie toute la flotte avec la réponse.',
    refuse:`Sans réponse, je garde l'hypothèse prudente : jusqu'à <b>${eur(W.stake_eur,0)}</b> d'écart sur le plan · Zara : ${z.held_for_reopening||accOf(PL3.oui,'zara').held_for_reopening||4} colis vers Lyon.`,
    acts:[{a:'oui',l:'Oui',cls:'ok',cap:'question.repondre'},{a:'non',l:'Non',cls:'no',cap:'question.repondre'}],links:[['raw','Texte brut'],['read','Lecture du modèle']],
    spec:()=>({snow:true,corr:true,pulse:true,unc:{name:'Lyon>Marseille',p:CLM.p_affected},fly:'rhone'}),ll:DEP.LYO});
  if(Q.ans)d.push({id:'plan',urg:20,stake:k.account_value_protected_eur||0,ic:'route',title:'Valider le nouveau plan ?',
    happened:`Le <b>solveur</b> a recalculé le plan avec votre réponse « ${Q.ans} » : ${fmt(k.parcels_planned)} colis planifiés, <b>${fmt(k.held_for_reopening)} retenus</b> jusqu'à la réouverture, ${fmt(k.relays)} relais, ${(plan.diff||[]).length} camionnettes changent.`,
    propose:`Zara : <b>${fmt(z.parcels_planned)} colis sur ${fmt(z.parcels_active)}</b> planifiés, contre ${fmt(zf.parcels_planned)} en premier arrivé premier servi ; ses ${fmt(z.held_for_reopening)} colis vers Lyon retenus, avis proposé au support.`,
    refuse:`Le plan de 7 h 30 reste appliqué malgré la fermeture de Lyon : <b>${eur(k.account_value_protected_eur,0)}</b> de valeur des comptes perdue (Zara ${eur(z.value_protected_eur,0)}, Vertbaudet ${eur(accOf(plan,'vertbaudet').value_protected_eur,0)}).`,
    acts:[{a:'valider',l:'Valider',cls:'pri',cap:'plan.valider'},{a:'refuse',l:'Refuser',cls:'no',cap:'plan.refuser'}],links:[['diff',`Voir l'écart (${(plan.diff||[]).length})`]],
    spec:()=>({plan,draw:true,relays:true,focus:vansWith(plan,zaraIds(plan)),focusCol:'#d7f36a',held:{ll:DEP.TRS,count:z.held_for_reopening||0,label:`${fmt(z.held_for_reopening||0)} colis Zara en attente`},fly:'france'}),ll:DEP.TRS});
  d.push({id:'vb',urg:1,stake:(VB.ca_an||0)+CACE,ic:'truck',title:`Vertbaudet : ${fmt(VB.attente_enlevement)} colis attendent leur enlèvement depuis plus de 24 h`,
    happened:'<b>Règle</b> FR-004 (non enlevé depuis plus de 24 h) · menace d\'annulation au support sur le colis 1475.',
    propose:`Je propose <b>VAN-PAR-01</b> en priorité : Saint-Mandé en tête de tournée, ${fmt(v.parcels_planned)} colis enlevés sur ${fmt(v.parcels_active)} contre ${fmt(vf.parcels_planned)} en premier arrivé premier servi.`,
    refuse:`Premier arrivé, premier servi : ${fmt(vf.parcels_planned)} enlevés sur ${fmt(v.parcels_active)}, et Vertbaudet reste à risque : <b>${eur(VB.ca_an,0)}</b> par an + ${eur(CACE,0)} d'acquisition.`,
    acts:[{a:'valider',l:'Valider',cls:'pri',cap:'enlevement.affecter'},{a:'autre',l:'Autre choix',cls:'',cap:'enlevement.affecter'}],links:[],
    spec:()=>({plan:PL3.avant,draw:true,focus:['VAN-PAR-01'],focusCol:'#7dd3fc',badges:[{ll:LL('saint-mande'),html:`${ic('box',12)} ${fmt(VB.attente_enlevement)} colis`,text:`${fmt(VB.attente_enlevement)} colis`,cls:'vb'}],fly:'paris'}),ll:LL('saint-mande')});
  const fl=flagged(),pen=fl.reduce((a,x)=>a+(x.expected_penalty_eur||0),0),nf=(PL3.avant&&PL3.avant.kpis||{}).flagged_too_big||fl.length;
  d.push({id:'big',urg:1,stake:pen,ic:'box',title:`${fmt(nf)} colis ne peuvent pas voyager (plus de 3,65 m³) : que fait-on ?`,
    happened:'<b>Règle</b> AC-022 : volume supérieur à celui d\'un Renault Master ; le solveur ne les affecte jamais.',
    propose:`Prévenir les expéditeurs (message simulé) et leur proposer un transporteur adapté.`,
    refuse:`Ils restent au dépôt sans solution : <b>${eur(pen,0)}</b> de pénalités espérées, expéditeurs sans nouvelles.`,
    acts:[{a:'prevenir',l:'Prévenir les expéditeurs',cls:'pri',cap:'expediteurs.prevenir'}],links:[['list','Voir la liste']],spec:()=>({fly:'france'}),ll:null});
  return d.map(x=>({...x,score:x.stake*x.urg,state:Q.done[x.id]||null})).sort((a,b)=>(!!a.state-!!b.state)||(b.score-a.score));
}
/* ---------- rendu ---------- */
const by=k=>{const b=Q.by[k];return b?`par <b>${esc(b.nom)}</b> (${esc(b.role)}) à ${hmS(b.at)}${b.simule?' · identité simulée':''}`:''};
const DONE_TXT={oui:'Réponse « oui »',non:'Réponse « non »',valider:'Validé',refuse:'Refusé',autre:'Renvoyé au superviseur de dépôt',prevenir:'Expéditeurs prévenus'};
function card(x){
  if(x.state)return `<div class="pz-dc done" data-id="${x.id}"><span class="ck ${x.state==='refuse'?'ko':''}">${ic(x.state==='refuse'?'x':'check',13,3)}</span><span><b>${DONE_TXT[x.state]||'Fait'}</b> · ${esc(x.title)}<small>${by(x.id)}</small></span></div>`;
  const plan=planOf(),open=Q.open[x.id]||'';
  const extra=open==='raw'?`<div class="pz-raw">${esc(IMP.text||'')}</div>`:open==='read'?readMini():open==='diff'?`<div class="pz-dif">${(plan.diff||[]).map(dd=>`<div><b>${esc(dd.vehicle_id)}</b><span>${esc(nicediff(dd.change))}</span></div>`).join('')||'<span class="mut">Aucun écart.</span>'}</div>`:open==='list'?`<div class="pz-dif">${flagged().slice(0,12).map(p=>`<div><b>n° ${esc(p.parcel_id)}</b><span>${esc(String(p.reason||'').split(':')[0])} · ${eur(p.expected_penalty_eur,0)}</span></div>`).join('')}<span class="mut xs">${flagged().length>12?`et ${flagged().length-12} autres`:''}</span></div>`:'';
  return `<article class="pz-dc ${Q.active===x.id?'on':''}" data-id="${x.id}" tabindex="0" aria-label="${esc(x.title)}">
   <header><span class="ic">${ic(x.ic,16)}</span><h3>${esc(x.title)}</h3><span class="st">${eur(x.stake,0)}</span></header>
   ${x.q?`<p class="qq">« ${esc(x.q)} »</p>`:''}
   <dl><dt>Ce qui s'est passé</dt><dd>${x.happened}</dd><dt>Ce que je propose</dt><dd>${x.propose}</dd><dt>Si vous refusez</dt><dd class="rf">${x.refuse}</dd></dl>
   ${extra}
   <footer>${x.acts.map(a=>`<button class="pz-btn ${a.cls}" data-act="${x.id}:${a.a}" ${gate(a.cap)}>${a.cls==='ok'?ic('check',15):a.cls==='no'?ic('x',15):''}${esc(a.l)}</button>`).join('')}<span class="sp"></span>${x.links.map(([k,l])=>`<a href="#" class="pz-lk ${open===k?'on':''}" data-open="${x.id}:${k}">${esc(l)}</a>`).join('')}</footer></article>`;
}
function readMini(){
  const cs=(IMP.corridors||[]).slice().sort((a,b)=>b.p_affected-a.p_affected).slice(0,7);
  return `<div class="pz-read">${cs.map(c=>`<div><span>${esc(c.corridor.replace('>',' › '))}</span><i><b style="width:${c.p_affected*100}%;background:${heatCol(c.p_affected)}"></b></i><em>${pr(c.p_affected)}</em>${route(c.route)}</div>`).join('')}<small>${(RC.decision||{}).questions||''} questions en une requête · ${(RC.decision||{}).jetons||''} jetons · ${badge('impact')}</small></div>`;
}
function info710(){
  if(Q.quaiDone)return '';
  const s=Q.quai==='oui'?SIL[SIL.length-1]:SIL[Math.max(0,SIL.length-2)]||{},k=known(s),q=SB.question_asked||{};
  return `<div class="pz-info ${Q.quai==='oui'?'ok':''}" data-id="q710" tabindex="0"><span class="dot"></span><div><b>${Q.quai==='oui'?'Colis 710 retrouvé':'En cours chez le quai'}</b> · Colis ${esc(SB.parcel_id||'710')} de Zara : ${Q.quai==='oui'?`« ${esc((SB.answer||{}).text||'oui')} », certitude <b>${pc(k.p||0,1)}</b> <small>${by('q710')}</small>`:`question posée au quai de Lyon (« est-il sur l'étagère B ? ») · certitude ${pc(k.p||0,1)}`}</div></div>`;
}
function quaiView(){
  const q=SB.question_asked||{},s=SIL[Math.max(0,SIL.length-2)]||{};
  return Q.quai?`<div class="pz-dc done"><span class="ck">${ic('check',13,3)}</span><span><b>Réponse envoyée : « ${Q.quai==='oui'?esc((SB.answer||{}).text||'oui'):'non'} »</b><small>${by('q710')}</small></span></div><p class="mut sm" style="margin:10px 4px">Aucune autre question pour votre quai.</p>`
  :`<article class="pz-dc on" data-id="q710"><header><span class="ic">${ic('q',16)}</span><h3>Une question du système</h3><span class="st">${eur(q.stake_eur,0)}</span></header>
   <p class="qq">« ${esc(q.question||'')} »</p><dl><dt>Pourquoi</dt><dd>Le chauffeur a déclaré la remise, mais la réception n'est pas confirmée depuis ${fmt(s.silence_h||0,0)} h. Sans réponse, le colis risque d'être déclaré perdu.</dd></dl>
   <footer><button class="pz-btn ok big" data-act="q710:oui" ${gate('quai.repondre')}>${ic('check',16)}Oui</button><button class="pz-btn no big" data-act="q710:non" ${gate('quai.repondre')}>${ic('x',16)}Non</button></footer></article>`;
}
function render(){
  const ds=decisions(),open=ds.filter(x=>!x.state),n=open.length,quai=Q.view==='quai';
  const auto=journalAuto();
  $('#pz-band').innerHTML=`<span class="lg">R4T</span>${quai?`<b>Quai de Lyon Saint-Priest</b><span class="sep"></span><span>${Q.quai?'aucune question en attente':'1 question en attente'}</span>`:`<b class="${n?'':'ok'}">${n?`Tout est sous contrôle sauf ${n} décision${n>1?'s':''}`:'Tout est sous contrôle'}</b><span class="sep"></span><span class="vp" data-pop="1">Valeur protégée aujourd'hui <b>${eur(protege(),0)}</b></span><span class="sep"></span><a href="#" id="pz-jl">${auto.length} décisions prises seules · journal</a>`}<span class="sp"></span><span class="fab snap">instantané</span><span class="clk">${new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(now())}</span>${idChip()}`;
  const list=$('#pz-q');
  list.innerHTML=quai?quaiView():(open.length?'':`<div class="pz-calm">${ic('shield',26)}<b>Rien à décider pour l'instant.</b><span>La machine gère le reste ; tout est au journal.</span></div>`)+ds.map(card).join('')+info710();
  $('#pz-qh b').textContent=quai?'Question du système':n?`${n} décision${n>1?'s':''} à prendre`:'Aucune décision en attente';
  $('#pz-tab').innerHTML=`${ic('prev',14)}<b>${quai?(Q.quai?0:1):n}</b>`;
  bind();try{band2()}catch(e){}
}
function idChip(){
  const sim=CAP.simule;
  return `<span class="pz-id" title="${esc(sim?(CAP.libelle||'identité simulée (mode local)'):'connexion Fabric (Entra)')}">${ic('user',13)}<span><b>${esc(CAP.nom||'Non connecté')}</b><small>${esc((CAP.roles||[]).join(' · ')||'aucun rôle')}${sim?' · simulée':''}</small></span>${sim&&SRCX&&SRCX.changerRoles?`<span class="seg"><button data-view="tour" aria-pressed="${Q.view==='tour'}">Tour</button><button data-view="quai" aria-pressed="${Q.view==='quai'}">Quai</button></span>`:''}</span>`;
}
function bind(){
  $$('#pz-q [data-act]').forEach(b=>b.onclick=e=>{e.stopPropagation();decide(...b.dataset.act.split(':'))});
  $$('#pz-q [data-open]').forEach(a=>a.onclick=e=>{e.preventDefault();e.stopPropagation();const[id,k]=a.dataset.open.split(':');Q.open[id]=Q.open[id]===k?'':k;render()});
  $$('#pz-q [data-id]').forEach(c=>{c.onmouseenter=()=>hover(c.dataset.id);c.onclick=()=>{Q.pinned=Q.pinned===c.dataset.id?null:c.dataset.id;activate(Q.pinned||c.dataset.id)};c.onfocus=()=>hover(c.dataset.id)});
  $('#pz-q').onmouseleave=()=>{clearTimeout(Q.ht);Q.ht=setTimeout(()=>activate(Q.pinned),400)};
  const jl=$('#pz-jl');jl&&(jl.onclick=e=>{e.preventDefault();journal(!Q.journal)});
  $$('#pz-band [data-view]').forEach(b=>b.onclick=()=>setView(b.dataset.view));
}
function hover(id){clearTimeout(Q.ht);Q.ht=setTimeout(()=>activate(id),160)}
function activate(id){
  if(Q.active===id&&id)return;Q.active=id;$$('#pz-q .pz-dc[data-id]').forEach(c=>c.classList.toggle('on',c.dataset.id===id));
  MAPX.set(specFor(id));
}
function specFor(id){
  const base={relays:true,snow:Q.fired};
  if(Q.view==='quai'||id==='q710')return {...base,halo:{ll:LL('saint-priest'),ok:Q.quai==='oui',label:Q.quai==='oui'?'colis 710 · étagère B':'colis 710 · réception non confirmée'},fly:'lyonq'};
  const x=decisions().find(d=>d.id===id);
  if(x&&!x.state)return {...base,...x.spec()};
  return {...base,plan:Q.done.plan==='valider'?planOf():null,fly:null};
}
/* ---------- décider ---------- */
function decide(id,a){
  const x=decisions().find(d=>d.id===id)||{},act=(x.acts||[]).find(y=>y.a===a)||{},cap=id==='q710'?'quai.repondre':act.cap;
  if(cap&&!can(cap)){R.toast&&R.toast(`Réservé au rôle ${esc(ROLE_OF[cap]||'…')}`,'warn');return}
  Q.by[id]={nom:CAP.nom||'—',role:roleFor(cap),at:now(),simule:!!CAP.simule};
  const actor=who(cap);
  if(id==='q710'){Q.quai=a;Q.done.q710=a;try{SRCX&&SRCX.repondre&&SRCX.repondre('quai:'+(SB.parcel_id||710),a)}catch(e){}BC&&BC.postMessage({t:'quai',a,by:Q.by.q710});R.log&&R.log('Réponse',`Quai de Lyon : « ${a==='oui'?(SB.answer||{}).text||'oui':'non'} » (colis ${SB.parcel_id})`,710,actor);if(a==='oui'){PZFX.ripple(LL('saint-priest'));gainToast('q710')}after();if(a==='oui')setTimeout(()=>{Q.quaiDone=true;render()},5000);return}
  Q.done[id]=a;try{SRCX&&SRCX.repondre&&SRCX.repondre(id==='a7'?(W.variable||'what_if'):id,a)}catch(e){}
  if(id==='a7'){Q.ans=a;R.log&&R.log('Décision',`Question A7 : « ${a} » · le solveur bascule sur le plan « si ${a} »`,'a7',actor);R.toast&&R.toast(`<b>Réponse « ${a} »</b> · nouveau plan calculé par le solveur`)}
  else if(id==='plan'){if(a==='valider'){const inc=R.incSel;try{if(inc&&inc.status==='proposal'&&R.validateInc)R.validateInc(inc)}catch(e){}R.log&&R.log('Décision',`Plan de flotte validé · ${(planOf().diff||[]).length} écarts appliqués, ${fmt((planOf().kpis||{}).proactive_notices||0)} avis envoyés`,'plan',actor);gainToast('plan')}else{const inc=R.incSel;try{if(inc&&inc.status==='proposal'&&R.refuseInc)R.refuseInc(inc)}catch(e){}R.log&&R.log('Décision','Plan de flotte refusé · le solveur propose une autre version','plan',actor)}}
  else if(id==='vb'){R.log&&R.log('Décision',a==='valider'?'VAN-PAR-01 affecté en priorité à l\'enlèvement Vertbaudet (Saint-Mandé)':'Enlèvement Vertbaudet renvoyé au superviseur du dépôt de Paris','vb',actor);if(a==='valider')gainToast('vb')}
  else if(id==='big'){R.log&&R.log('Décision',`${fmt(flagged().length)} expéditeurs de colis hors gabarit prévenus (message simulé)`,'big',actor);R.toast&&R.toast(`${fmt(flagged().length)} expéditeurs prévenus (canal simulé)`)}
  if(x.ll)PZFX.ripple(x.ll,a==='refuse'?'ko':'ok');
  after();
}
function gainToast(d){const ks=GAINS[d]||[];const e=ks.reduce((s,k)=>s+VAL[k].eur,0);if(e)R.toast&&R.toast(`<b>+${eur(e,0)} de valeur protégée</b> · ${ks.map(k=>esc(VAL[k].label)).join(' · ')}`)}
function after(){Q.active=null;Q.pinned=null;render();const nx=decisions().find(x=>!x.state);setTimeout(()=>activate(nx?nx.id:null),900)}
function setView(v){
  const roles=v==='quai'?['Quai']:['Tour de contrôle'];
  (SRCX&&SRCX.changerRoles?SRCX.changerRoles(roles):Promise.resolve(null)).then(c=>{if(c)Object.assign(CAP,c);Q.view=v;Q.active=null;render();activate(v==='quai'?'q710':(decisions().find(x=>!x.state)||{}).id||null)});
}
if(BC)BC.onmessage=e=>{const m=e.data||{};if(m.t==='quai'&&!Q.quai){Q.quai=m.a;Q.done.q710=m.a;Q.by.q710=m.by;render();if(m.a==='oui'){PZFX.ripple(LL('saint-priest'));setTimeout(()=>{Q.quaiDone=true;render()},5000)}}};
/* ---------- journal : ce que la machine a décidé seule ---------- */
function journalAuto(){
  const k=(PL3.avant||{}).kpis||{},st=(P.sla||{}).sla_status||{},nd=Object.values(st).reduce((a,b)=>a+b,0),cs=IMP.corridors||[],vs=IMP.vehicles||[];
  const autoC=[...cs,...vs].filter(x=>x.route==='automatic').length;
  const j=[[ '07:30','Solveur',`${fmt(k.parcels_planned)} colis planifiés, ${fmt(k.relays)} relais, ${fmt(k.flagged_too_big)} hors gabarit signalés (plan de 7 h 30)`],['07:30','Règle DEC-001',`${fmt(nd)} dates limites contractuelles calculées`],['07:30','Croyance','questions de garde posées seules : colis 360 (quai d\'Issy), colis 710 (quai de Lyon)']];
  if(Q.fired){j.push([hm(IMP.received_at),'Decision-1.1',`imprévu qualifié « météo » (${pr((((IMP.incident||{}).type||{}).p||{}).weather)}) et ${autoC} variables routées automatiquement`]);j.push([hm(IMP.received_at),'Règle','imprévu reçu une seule fois (déduplication)'])}
  if(Q.done.plan==='valider')j.push([hmS(Q.by.plan.at),'Notifications',`${fmt((planOf().kpis||{}).proactive_notices||0)} avis envoyés aux destinataires touchés (canal simulé)`]);
  return j;
}
function journal(open){
  Q.journal=open;const el=$('#pz-jr');el.classList.toggle('on',open);if(!open)return;
  const inf=ROI.infra||{},pv=protege(),hum=Object.entries(Q.by).map(([k,b])=>[hmS(b.at),`${b.nom} (${b.role})`,`${DONE_TXT[Q.done[k]]||'Fait'} · ${({a7:'question A7',plan:'nouveau plan',vb:'enlèvement Vertbaudet',big:'colis hors gabarit',q710:'colis 710'})[k]||k}`]);
  el.innerHTML=`<header><b>Journal</b><button class="ib" id="pz-jx" aria-label="Fermer">${ic('x',14)}</button></header>
  <h4>Décisions humaines</h4>${hum.map(r=>`<div class="r"><time>${r[0]}</time><span><b>${esc(r[1])}</b>${esc(r[2])}${CAP.simule?' · identité simulée':''}</span></div>`).join('')||'<p class="mut sm">Aucune pour l\'instant.</p>'}
  <h4>Prises seules par la machine</h4>${journalAuto().map(r=>`<div class="r"><time>${r[0]}</time><span><b>${esc(r[1])}</b>${esc(r[2])}</span></div>`).join('')}
  <h4>Valeur protégée</h4>${gained().map(k=>`<div class="r"><time>+${eur(VAL[k].eur,0)}</time><span><b>${esc(VAL[k].label)}</b>${esc(VAL[k].src)}</span></div>`).join('')||'<p class="mut sm">Rien encore.</p>'}
  <p class="roi">Solde ROI du premier mois : ${eur(pv,0)} − ${eur(inf.s1_min,2)} d'infrastructure = <b>${eur(pv-(inf.s1_min||0),0)}</b> <small>(ROI §7 et §8 ; hypothèses, pas des gains constatés)</small></p>`;
  $('#pz-jx').onclick=()=>journal(false);
}
/* ---------- coquille ---------- */
document.body.classList.add('pz-tower');window.PZ_NOFLY=true;window.PZ_QUIET=true;
document.body.insertAdjacentHTML('beforeend',`<div id="pz-band" class="pz-glass" role="status"></div>
<aside id="pz-qp" class="pz-glass" aria-label="Décisions à prendre"><div id="pz-qh"><b></b><button class="ib" id="pz-qc" aria-label="Replier">${ic('next',14)}</button></div><div id="pz-q"></div>
<footer class="pz-ft">${FICTIF}<span class="pz-badge ${P.mode&&P.mode.mode==='direct'?'real':'sim'}" title="${esc((P.mode||{}).erreur||'')}">${P.mode&&P.mode.mode==='direct'?'direct':'instantané'+(P.mode&&P.mode.as_of?' du '+hm(P.mode.as_of):'')} · simulé marqué</span></footer></aside>
<button id="pz-tab" class="pz-glass" aria-label="Déplier les décisions"></button>
<aside id="pz-jr" class="pz-glass" aria-label="Journal"></aside>
<div id="pz-mapnote" class="pz-glass"><i class="sim"></i>camionnettes animées : <b>simulé</b> (FR-028)<span class="sep"></span><i class="live"></i>positions Fabric : <b>dbo.r4t_position</b></div>`);
$('#pz-qc').onclick=()=>{Q.collapsed=true;document.body.classList.add('pz-qcol')};
$('#pz-tab').onclick=()=>{Q.collapsed=false;document.body.classList.remove('pz-qcol')};
document.addEventListener('mousemove',e=>{const t=e.target.closest&&e.target.closest('[data-pop]');const p=$('#pz-pop')||(document.body.insertAdjacentHTML('beforeend','<div id="pz-pop" role="tooltip"></div>'),$('#pz-pop'));if(!t){p.classList.remove('on');return}
  p.innerHTML=`<b>Valeur protégée aujourd'hui · base premier mois</b>${gained().map(k=>`<div class="r"><span>${esc(VAL[k].label)}<small>${esc(VAL[k].src)}</small></span><b>${eur(VAL[k].eur,0)}</b></div>`).join('')||'<div class="r"><span class="mut">Rien encore : prenez les décisions de la file.</span></div>'}<small class="ft">Montants en jeu si les départs et les pertes sont évités (docs/ROI.md).</small>`;
  const r=t.getBoundingClientRect();p.style.left=r.left+'px';p.style.top=(r.bottom+8)+'px';p.classList.add('on')});
/* l'imprévu arrive à 07:40 sur l'horloge de simulation */
const INC_TPL={id:'pz-neige',name:'Blizzard secteur Lyon',text:IMP.text||'',type:'Météo → route fermée',grav:'Bloquante',zone:'LYO',conf:.99,hub:2};
if(R.TPL&&!R.TPL.some(t=>t.id===INC_TPL.id))R.TPL.unshift(INC_TPL);
function fire(){if(Q.fired)return;Q.fired=true;try{R.ingest&&R.ingest(INC_TPL)}catch(e){}render();activate('a7')}
setInterval(()=>{if(!Q.fired&&now()>=T_INC)fire();const c=$('#pz-band .clk');c&&(c.textContent=new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).format(now()))},500);
R.go&&R.go('map');MAPX.init();
const QP=new URLSearchParams(location.search);
(QP.get('etat')||'').split(',').filter(Boolean).forEach(s=>{if(s==='fire')fire();else{const[id,a]=s.split(':');if(id==='vue')Q.deepView=a;else if(id==='q710'){Q.quai=a;Q.done.q710=a;Q.by.q710={nom:CAP.nom,role:'Quai',at:now(),simule:CAP.simule}}else{Q.done[id]=a;if(id==='a7')Q.ans=a;Q.by[id]={nom:CAP.nom,role:roleFor('plan.valider'),at:now(),simule:CAP.simule}}}});
render();
{const w=setInterval(()=>{if(MAPX.mode){clearInterval(w);if(Q.deepView){setView(Q.deepView);return}const nx=QP.get('actif')||(Q.view==='quai'?'q710':(decisions().find(x=>!x.state)||{}).id);activate(nx||null);if(QP.has('journal'))journal(true)}},300)}
window.PZ.q=Q;window.PZ.fire=fire;window.PZ.decide=decide;

/* ---------- positions réelles (dbo.r4t_position) : interrogées toutes les 10 s ---------- */
const LIVE={pos:{},fetched:null,mode:'instantane',err:null,mk:{},anim:{}};
const STALE_MS=2*60e3,OLD_MS=5*60e3;
const utc=s=>s?new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s)?s:s+'Z'):null;
function pollPositions(){
  if(!SRCX||!SRCX.positions)return;
  SRCX.positions().then(r=>{LIVE.mode=r&&r.mode||'instantane';LIVE.err=r&&r.erreur||null;if(r&&r.fetched_at)LIVE.fetched=utc(r.fetched_at);(r&&r.positions||[]).forEach(p=>{const o=LIVE.pos[p.truck];const nw={...p,at:utc(p.occurred_at)};if(!o||+o.at!==+nw.at){LIVE.anim[p.truck]={from:o?o.shown||[o.lon,o.lat]:(p.prev?[p.prev.lon,p.prev.lat]:[p.lon,p.lat]),to:[p.lon,p.lat],t0:performance.now()}}LIVE.pos[p.truck]=Object.assign(nw,{shown:o&&o.shown})});band2()},()=>{LIVE.mode='instantane';band2()});
}
function band2(){
  const el=$('#pz-band .fab');if(!el)return;
  if(LIVE.mode!=='direct'||!LIVE.fetched){el.className='fab snap';el.textContent=P.mode&&P.mode.mode==='direct'?'données Fabric : en attente':'instantané';el.title=LIVE.err||'';return}
  const age=Date.now()-LIVE.fetched;el.className='fab'+(age>OLD_MS?' old':'');el.textContent='données Fabric à '+new Intl.DateTimeFormat('fr-FR',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(LIVE.fetched);el.title='dernière lecture de dbo.r4t_position';
}
const liveLbl=p=>{const age=Date.now()-(+p.at||0);return age>STALE_MS?`${esc(p.truck)} · position indisponible depuis ${Math.round(age/60e3)} min`:`${esc(p.truck)}${p.simulated?' · simulé':''}`};
function liveFrame(now){
  Object.values(LIVE.pos).forEach(p=>{const a=LIVE.anim[p.truck];let ll=[p.lon,p.lat];if(a){const u=Math.min(1,(now-a.t0)/9000),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;ll=[lerp(a.from[0],a.to[0],e),lerp(a.from[1],a.to[1],e)]}p.shown=ll;
    const stale=Date.now()-(+p.at||0)>STALE_MS;
    if(MAPX.mode==='azure'){const M=AZ.map();if(!M)return;let m=LIVE.mk[p.truck];if(!m){const el=document.createElement('div');el.className='pz-live';el.innerHTML='<i></i><b></b>';m=new atlas.HtmlMarker({position:ll,htmlContent:el,anchor:'center'});M.markers.add(m);LIVE.mk[p.truck]=m}m.setOptions({position:ll});const el=m.getElement();el.classList.toggle('stale',stale);const b=el.querySelector('b');const t=liveLbl(p);if(b.textContent!==t)b.textContent=t.replace(/&amp;/g,'&')}
    else if(MAPX.mode==='svg'&&SV.svg){let g=$('#sv-live',SV.svg);if(!g){g=document.createElementNS(SV.svg.namespaceURI,'g');g.id='sv-live';SV.svg.appendChild(g)}let n=g.querySelector(`[data-t="${p.truck}"]`);if(!n){n=document.createElementNS(SV.svg.namespaceURI,'g');n.setAttribute('data-t',p.truck);n.innerHTML='<g style="transform:scale(var(--u))"><circle r="9" class="pz-livec"/><circle r="4" class="pz-lived"/><text y="-14" text-anchor="middle" class="pz-livet"></text></g>';g.appendChild(n)}const[x,y]=pt(ll);n.setAttribute('transform',`translate(${x.toFixed(1)} ${y.toFixed(1)})`);n.classList.toggle('stale',stale);const tx=n.querySelector('text');const t=liveLbl(p).replace(/&amp;/g,'&');if(tx.textContent!==t)tx.textContent=t}
  });
  requestAnimationFrame(liveFrame);
}
pollPositions();setInterval(pollPositions,10000);requestAnimationFrame(liveFrame);setInterval(band2,1000);
