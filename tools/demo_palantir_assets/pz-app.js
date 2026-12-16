/* ===== Palantir des colis · fonctionnalités intégrées à la tour de contrôle ===== */
const ROI=RC.roi||{},LINES=ROI.lignes||[],LBY=Object.fromEntries(LINES.map(l=>[l.id,l]));
const ZA=ACC.zara||{},VB=ACC.vertbaudet||{},CACE=(RC.cac||{}).entreprise||500,SUPP=RC.support||{};
const T_INC=Date.UTC(2026,11,17,7,40);
const ST={prot:{},wi:null,val:false,ref:false,q360:null,a710:null,fired:false,fifo:false,face:false,raw:false,by:{},live:null};
const hmS=ms=>new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',hour:'2-digit',minute:'2-digit'}).format(ms);
const byLine=k=>{const b=ST.by[k];return b?`<div class="pz-by">${ic('user',12)} fait par <b>${esc(b.nom)}</b> (${esc(b.role)}) à ${hmS(b.at)}${b.simule?' · <span class="pz-badge sim">identité simulée</span>':''}</div>`:''};
const stamp=(k,cap)=>{ST.by[k]={nom:CAP.nom||'—',role:roleFor(cap),at:R.sim?R.sim.t:Date.now(),simule:!!CAP.simule}};
const SRCX=window.R4T_SOURCE;const tell=(q,r)=>{try{SRCX&&SRCX.repondre&&SRCX.repondre(q,r)}catch(e){}};
const PLAN=()=>ST.wi==='oui'?(PL3.oui||PL3.avant):ST.wi==='non'?(PL3.non||PL3.avant):PL3.avant;
const W=[PL3.avant,PL3.oui,PL3.non].map(p=>p&&p.what_if).find(w=>w&&w.variable)||{};
const nicediff=s=>String(s||'').replace(/(\w+)\|([^|→.]+)\|([^|→.]+)/g,'$1 $2 › $3').replace(/(\w+)\|([^|→.]+)/g,'$1 $2');
const QS=IMP.questions_for_humans||[];
const QLM=W.question?{question:W.question,to_role:W.to_role,variable:W.variable,reason:(QS.find(x=>x.variable===W.variable)||{}).reason}:(QS.find(x=>/Lyon>Marseille/.test(x.variable||''))||QS[0]||{});
const CLM=(IMP.corridors||[]).find(c=>/Lyon>Marseille/.test(c.corridor))||{};
/* ---------- valeur protégée : lignes sourcées (docs/ROI.md) ---------- */
const VAL={
  vertbaudet:{label:'Vertbaudet protégé',eur:(VB.ca_an||0)/12+CACE,detail:`${eur((VB.ca_an||0)/12)} de chiffre d'affaires mensuel (${eur(VB.ca_an)} par an) + ${eur(CACE,0)} de coût d'acquisition évité`,source:'ROI §1, §4 et §8'},
  zara:{label:'Zara protégé',eur:(ZA.ca_an||0)/12+CACE,detail:`${eur((ZA.ca_an||0)/12)} de chiffre d'affaires mensuel (${eur(ZA.ca_an)} par an) + ${eur(CACE,0)} de coût d'acquisition évité`,source:'ROI §1, §4 et §8'},
  sla:{label:(LBY.sla||{}).label||'Exposition aux dépassements de SLA',eur:(LBY.sla||{}).eur||744,detail:(LBY.sla||{}).detail||'',source:(LBY.sla||{}).source||''},
  perdus:{label:'Garde : colis perdus évités',eur:(LBY.perdus||{}).eur||4306,detail:(LBY.perdus||{}).detail||'',source:(LBY.perdus||{}).source||''}
};
const arrived=()=>['vertbaudet','zara','perdus'].concat(ST.fired?['sla']:[]);
const isProt=k=>k==='vertbaudet'||k==='zara'?!!ST.prot[k]:k==='sla'?ST.val:k==='perdus'?ST.a710==='oui':false;
const enJeu=()=>arrived().reduce((a,k)=>a+VAL[k].eur,0),protege=()=>arrived().filter(isProt).reduce((a,k)=>a+VAL[k].eur,0);
const atRisk=()=>['zara','vertbaudet'].filter(k=>!ST.prot[k]).length;
function gain(k,cap){const v=VAL[k];R.toast&&R.toast(`<b>+${eur(v.eur,0)} de valeur protégée</b> · ${esc(v.label)}`);R.log&&R.log('Valeur',`${v.label} : +${eur(v.eur)} (${v.source})`,k,who(cap));refresh()}
function refresh(){R.renderKpis&&R.renderKpis();if(R.PAGE&&R.RENDER&&R.RENDER[R.PAGE]&&['todo','tours','sla'].includes(R.PAGE))R.RENDER[R.PAGE]();mapSync();const v=R.DR&&R.DR.stack[R.DR.stack.length-1];if(v&&(v.t==='account'||v.t==='parcel'))R.renderDrawer()}
/* ---------- indicateurs de l'en-tête de carte ---------- */
window.PZ_KPIS=()=>`<div class="kpi warn pz-k" data-pzk="jeu"><small>Valeur en jeu aujourd'hui</small><b class="tab">${eur(enJeu(),0)}</b></div><div class="kpi ok pz-k" data-pzk="prot"><small>Valeur protégée</small><b class="tab">${eur(protege(),0)}</b></div><div class="kpi ${atRisk()?'bad':'ok'} pz-k" data-pzk="risk"><small>Comptes à risque</small><b class="tab">${atRisk()}</b></div>`;
document.body.insertAdjacentHTML('beforeend','<div id="pz-pop" role="tooltip"></div>');
const POP=$('#pz-pop');
function popHtml(k){
  if(k==='risk')return `<b>Comptes à risque</b>${['zara','vertbaudet'].map(a=>`<div class="r"><span>${esc(ACC[a].nom)}<small>${a==='zara'?'menace d\'annulation · colis 360':'41 colis en attente d\'enlèvement'}</small></span><b class="${ST.prot[a]?'ok':'bad'}">${ST.prot[a]?'protégé':'à risque'}</b></div>`).join('')}<small class="ft">Cliquer pour ouvrir la fiche du compte</small>`;
  const ks=k==='prot'?arrived().filter(isProt):arrived();
  return `<b>${k==='prot'?'Valeur protégée':'Valeur en jeu aujourd\'hui'} · base premier mois</b>${ks.map(x=>`<div class="r"><span>${esc(VAL[x].label)}<small>${esc(VAL[x].detail)} · ${esc(VAL[x].source)}</small></span><b>${eur(VAL[x].eur,0)}</b></div>`).join('')||'<div class="r"><span class="mut">Aucune action encore : ouvrez « À traiter ».</span></div>'}<small class="ft">${FICTIF} Montants en jeu si les départs et les pertes sont évités (hypothèses de docs/ROI.md).</small>`;
}
document.addEventListener('mousemove',e=>{const t=e.target.closest&&e.target.closest('[data-pzk]');if(!t){POP.classList.remove('on');return}if(POP.dataset.k!==t.dataset.pzk||!POP.classList.contains('on')){POP.innerHTML=popHtml(t.dataset.pzk);POP.dataset.k=t.dataset.pzk}const r=t.getBoundingClientRect();POP.style.left=Math.min(r.left,innerWidth-440)+'px';POP.style.top=(r.bottom+8)+'px';POP.classList.add('on')});
document.addEventListener('click',e=>{const t=e.target.closest&&e.target.closest('[data-pzk]');if(!t)return;e.stopPropagation();if(t.dataset.pzk==='risk')R.openDrawer({t:'account',id:['zara','vertbaudet'].find(a=>!ST.prot[a])||'zara'});else R.go('sla')},true);
/* ---------- « À traiter » trié par valeur en jeu ---------- */
const ZST=ZB.stake||{},SST=SB.stake||{};
function items(){
  const plan=PLAN()||{},vbW=(R.PL||[]).filter(p=>p.snd===VB.sender_id&&p.st===0).length;
  const it=[
    {id:'zara',ic:'user',title:`Zara : menace d'annulation sur le colis ${ZA.colis_phare||360}`,sub:`grand compte · Tours · ${ZA.en_transit} colis en transit · ${ZA.presentations_ratees_pct} % de présentations ratées`,stake:ZST.stake_eur||((ZA.ca_an||0)+CACE),detail:`pénalité ${eur(ZST.penalty_eur||0,0)} + rétention du compte ${eur(ZST.retention_eur||0,0)}`,act:'Protéger le compte',open:()=>R.openDrawer({t:'account',id:'zara'}),done:!!ST.prot.zara},
    {id:'vertbaudet',ic:'truck',title:`Vertbaudet : ${vbW||VB.attente_enlevement} colis en attente d'enlèvement depuis plus de 24 h`,sub:'grand compte · Saint-Mandé · interface de prise en charge',stake:(VB.ca_an||0)+CACE,detail:`rétention du compte : ${eur(VB.ca_an,0)} par an + ${eur(CACE,0)}`,act:'Affecter l\'enlèvement',open:()=>R.openDrawer({t:'account',id:'vertbaudet'}),done:!!ST.prot.vertbaudet},
    {id:'710',ic:'q',title:`Colis ${SB.parcel_id||710} sans nouvelles : réception non confirmée à Lyon`,sub:`Zara · ${esc(SB.route||'')} · passation ouverte depuis 5 h`,stake:SST.stake_eur||0,detail:`pénalité ${eur(SST.penalty_eur||0,0)} + rétention du compte ${eur(SST.retention_eur||0,0)}`,act:'Poser la question',open:()=>R.openDrawer({t:'parcel',id:+(SB.parcel_id||710)}),done:ST.a710==='oui'}
  ];
  if(ST.fired)it.push({id:'q',ic:'alert',title:`Imprévu neige : ${esc(QLM.question||'question à la tour')}`,sub:`Decision-1.1 · p(touché) ${pr(CLM.p_affected)} · confiance sous 0,85 : l'humain décide`,stake:W.stake_eur||0,detail:'écart entre le plan « oui » et le plan « non » (valeur de l\'information)',act:'Répondre',open:()=>R.go('inc'),done:!!ST.wi});
  if(ST.wi)it.push({id:'plan',ic:'route',title:`Plan de flotte à valider : ${(plan.diff||[]).length} camionnettes changent`,sub:'relais à Bourges et à Lyon · capacité réservée aux comptes à risque',stake:VAL.sla.eur,detail:'exposition aux dépassements de SLA',act:'Valider le plan',open:()=>R.go('tours'),done:ST.val});
  return it.sort((a,b)=>(a.done-b.done)||(b.stake-a.stake));
}
function todoBlock(){
  const it=items();
  return `<div class="card pz-vq"><div class="pz-vqh"><div><h3 style="margin:0">Par valeur en jeu</h3><span class="mut sm">pénalité contractuelle + valeur de rétention du compte à risque · le plus cher d'abord</span></div><div class="pz-chips">${badge('croyance_zara')}${FICTIF}</div></div>
  ${it.map(x=>`<div class="pz-vr ${x.done?'done':''}" data-pzo="${x.id}" tabindex="0" role="button"><span class="ic">${ic(x.done?'check':x.ic,18)}</span><div class="tx"><b>${x.title}</b><span>${x.sub}</span></div><div class="vl"><b>${eur(x.stake,0)}</b><span>${esc(x.detail)}</span></div><span class="chip ${x.done?'ok':'warn'}">${x.done?'traité':'à traiter'}</span><button class="btn ${x.done?'':'pri'} sm">${x.done?'Voir':esc(x.act)}</button></div>`).join('')}</div>`;
}
function bindTodo(root){const it=items();$$('[data-pzo]',root).forEach(r=>{const x=it.find(i=>i.id===r.dataset.pzo);r.onclick=()=>x&&x.open();r.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();x&&x.open()}}})}
/* ---------- fiche du compte ---------- */
const ACCT={zara:{acc:ZA,stake:ZST.stake_eur||((ZA.ca_an||0)+CACE),colis:ZA.colis_phare||'360'},vertbaudet:{acc:VB,stake:(VB.ca_an||0)+CACE,colis:'1475'}};
function accountBody(id){
  const A=ACCT[id],a=A.acc,ps=(R.PL||[]).filter(p=>p.snd===a.sender_id),act=ps.filter(p=>p.st<=2),cl=(R.CLAIMS||[]).filter(c=>{const p=R.PM&&R.PM.get(c.pid);return p&&p.snd===a.sender_id});
  const plan=PLAN()||{},m=id==='vertbaudet'?(plan.missions||[]).find(x=>(x.stops||[]).some(s=>/mand/i.test(s.place||''))):null,pr0=!!ST.prot[id];
  const kpi=(l,v,c='')=>`<div class="pz-kpi"><small>${l}</small><b ${c?`style="color:${c}"`:''}>${v}</b></div>`;
  const list=(id==='vertbaudet'?act.filter(p=>p.st===0):act.filter(p=>p.st===1)).slice(0,10);
  return `<div style="display:flex;gap:6px;flex-wrap:wrap"><span class="chip info">${esc(a.classe)}</span><span class="chip ${pr0?'ok':'bad'}">${pr0?'compte protégé':'compte à risque'}</span><span class="chip">${esc(a.ville)} ${esc(a.cp)}</span>${FICTIF}</div>
  <div class="pz-kpis" style="grid-template-columns:repeat(2,minmax(0,1fr));margin-top:12px">${kpi("Chiffre d'affaires annuel",eur(a.ca_an,0),'var(--lime)')}${kpi('Colis actifs',fmt(act.length)+' / '+fmt(ps.length))}${kpi('Présentations ratées',a.presentations_ratees!=null?`${a.presentations_ratees} / ${a.colis_periode} · ${a.presentations_ratees_pct} %`:'—',a.presentations_ratees?'#fcd34d':'')}${kpi('Réclamations',fmt(cl.length)+' · 1 menace')}</div>
  <div class="pz-stake"><span>Valeur en jeu<small style="display:block;color:var(--mut);font-size:11px;margin-top:2px">pénalité contractuelle + rétention (chiffre d'affaires annuel + ${eur(CACE,0)} de coût d'acquisition)</small></span><b>${eur(A.stake,0)}</b></div>
  <div class="quote" style="margin-top:10px">« ${esc(SUPP.citation||'')} » <span class="mut xs">· réclamation sur le colis n° ${esc(A.colis)} · ${esc(SUPP.source||'')}</span></div>
  ${m?`<h3 style="margin-top:14px">Enlèvement proposé par le solveur</h3>${missionsList({missions:[m]},1)}`:''}
  <div style="margin:14px 0">${pr0?`<span class="pz-stamp ok">${ic('shield',15)} Compte protégé · priorité relevée dans le plan</span>${byLine('protect:'+id)}`:`<button class="btn pri" data-pzact="protect:${id}" ${gate(id==='vertbaudet'?'enlevement.affecter':'compte.proteger')} style="padding:9px 16px;font-size:14px">${ic('shield',15)} ${id==='vertbaudet'?'Affecter l\'enlèvement et protéger le compte':'Protéger le compte'}</button><div class="mut xs" style="margin-top:6px">Monte la priorité de ses colis dans le plan : enlèvement en tête de tournée, capacité réservée, remise négociée.</div>`}</div>
  <h3>${id==='vertbaudet'?'Colis en attente d\'enlèvement':'Colis en transit'} (${list.length})</h3><div class="plist">${list.map(p=>`<button class="pi" data-p="${p.id}"><b>N° ${p.id}</b><span class="sm">${esc(p.city)} · ${p.gros?'gros':'petit'}</span><span class="chip ${p.st===0?'warn':'info'}">${p.st===0?'Enregistré':'En transit'}</span></button>`).join('')}</div>`;
}
window.PZ_DRAWER={account:v=>({title:`${ic('user')} Compte ${esc((ACCT[v.id]||{}).acc.nom||v.id)}`,body:accountBody(v.id)})};
window.PZ_SND=(sid,name)=>{const id=sid===ZA.sender_id?'zara':sid===VB.sender_id?'vertbaudet':null;return id?`<a href="#" data-pzacc="${id}" style="color:var(--lime)">${esc(name)}</a> <span class="chip ${ST.prot[id]?'ok':'bad'}">${ST.prot[id]?'protégé':'à risque'}</span>`:esc(name)};
/* ---------- fiche du colis : croyance ---------- */
const nowSnap=snaps=>{let i=0;snaps.forEach((s,j)=>{if(ts(s.as_of)<=R.sim.t)i=j});return i};
window.PZ_PARCEL=p=>{
  const id=String(p.id);let meta,snaps,i,q,ans=null,extra='';
  if(id===String(ZB.parcel_id)){meta=ZB;snaps=BEL;i=nowSnap(BEL);q=ZB.question_to_ask;
    extra=ST.q360?`<div class="pz-q"><div class="to">${ic('q',14)} Question envoyée · ${esc(q.to_role)} ${esc(q.target_id||'')}</div><div class="qq">« ${esc(q.question)} »</div><span class="pz-stamp" style="color:#fde68a;border:2px solid rgba(251,191,36,.6);background:rgba(251,191,36,.08)">${ic('lock',14)} En attente de la réponse du quai · envoyée à ${hmS(ST.q360)}</span>${byLine('q360')}</div>`:qCard(q,'q360','Poser la question au quai')}
  else if(id===String(SB.parcel_id)){meta=SB;snaps=SIL;i=ST.a710==='oui'?SIL.length-1:Math.max(0,SIL.length-2);q=SB.question_asked;ans=ST.a710==='oui'?(SB.answer||{}).text:null;
    extra=ST.a710==='non'?`<div class="outcome warn">Réponse « non » : recherche lancée et dossier de perte ouvert, sans décision automatique (FR-021). L'humain décide.</div>${byLine('a710')}`:ans?question(q,ans)+byLine('a710'):qCard(q,'a710')}
  else return '';
  const s=snaps[i]||{};
  return `<div class="pz-drw"><h3 style="margin-top:16px;display:flex;align-items:center;gap:8px">${ic('eye',15)} Croyance du colis ${badge(id===String(ZB.parcel_id)?'croyance_zara':'croyance_silence')}</h3>
  <div class="pz-snap">${snapTag(s)}<b>${esc(s.label||'')}</b><span class="mut sm">${F.full.format(ts(s.as_of))}</span></div>
  <div style="margin-top:10px">${beliefBars(s)}</div>${meters(s)}
  <h4 style="margin-top:14px">Chaîne de garde</h4>${chain(snaps,i,id===String(ZB.parcel_id)?(C360.destination||''):'Saint-Priest')}
  <h4 style="margin-top:10px">Probabilité d'être à l'heure</h4>${curve(snaps,i)}
  ${stakeBox(meta)}${extra}</div>`;
};
function qCard(q,key,send){
  q=q||{};
  return `<div class="pz-q"><div class="to">${ic('q',14)} Question à valeur · à : ${esc(q.to_role||'')} ${esc(q.target_id||'')}</div><div class="qq">« ${esc(q.question||'')} »</div>
  <div class="pz-chips" style="margin-bottom:10px">${q.expected_entropy_reduction_bits!=null?`<span class="pz-badge ai">gain attendu ${fmt(q.expected_entropy_reduction_bits,2)} bit</span>`:''}${q.stake_eur!=null?`<span class="pz-badge sim">enjeu ${eur(q.stake_eur,0)}</span>`:''}</div>
  <div class="act">${send?`<button class="pz-btn pri" data-pzact="${key}:send" ${gate('question.poser')}>${ic('mail',15)} ${esc(send)}</button>`:`<button class="pz-btn ok" data-pzact="${key}:oui" ${gate('quai.repondre')}>${ic('check',16)} Oui</button><button class="pz-btn no" data-pzact="${key}:non" ${gate('quai.repondre')}>${ic('x',16)} Non</button><span class="mut sm">réponse du quai</span>`}</div></div>`;
}
window.PZ_DRAWER_BIND=(v,dr)=>{
  const wide=v.t==='account'||(v.t==='parcel'&&[String(ZB.parcel_id),String(SB.parcel_id)].includes(String(v.id)));dr.classList.toggle('pz-wide',wide);
  $$('[data-pzacc]',dr).forEach(a=>a.onclick=e=>{e.preventDefault();R.openDrawer({t:'account',id:a.dataset.pzacc})});
  $$('[data-pzact]',dr).forEach(b=>b.onclick=()=>act(b.dataset.pzact));
  countUp(dr);
};
const CAPOF={protect:x=>x==='vertbaudet'?'enlevement.affecter':'compte.proteger',q360:()=>'question.poser',a710:()=>'quai.repondre',wi:()=>'question.repondre',val:()=>'plan.valider',ref:()=>'plan.refuser'};
function act(a){
  const[k,x]=a.split(':');const cap=CAPOF[k]?CAPOF[k](x):null;
  if(cap&&!can(cap)){R.toast&&R.toast(`Réservé au rôle ${esc(ROLE_OF[cap]||'…')} · ${esc(CAP.nom||'')} : ${esc((CAP.roles||[]).join(', ')||'aucun rôle')}`,'warn');return}
  if(cap)stamp(k==='protect'?'protect:'+x:k,cap);
  if(k==='protect'){if(ST.prot[x])return;ST.prot[x]=true;tell('compte:'+x,'proteger');R.log&&R.log('Décision',`Compte ${ACC[x].nom} protégé : priorité de ses colis relevée dans le plan`,x,who(cap));gain(x,cap)}
  else if(k==='q360'){ST.q360=R.sim.t;tell('quai:360','question_envoyee');R.log&&R.log('Question',`Question envoyée au quai : ${(ZB.question_to_ask||{}).question}`,360,who(cap));R.toast&&R.toast('Question envoyée au quai d\'Issy (entrepôt 6)');refresh()}
  else if(k==='a710'){ST.a710=x;tell('quai:'+(SB.parcel_id||710),x);R.log&&R.log('Réponse',`Quai de Lyon : « ${x==='oui'?((SB.answer||{}).text||'oui'):'non'} » (colis ${SB.parcel_id})`,710,who(cap));if(x==='oui')gain('perdus',cap);else refresh()}
  else if(k==='wi'){if(ST.wi)return;ST.wi=x;tell(QLM.variable||'what_if',x);R.log&&R.log('Décision',`What-if « ${QLM.variable||''} » : réponse « ${x} », plan ${x==='oui'?'si oui':'si non'} retenu`,'q',who(cap));R.toast&&R.toast(`<b>Réponse « ${x} »</b> · le solveur bascule sur le plan « si ${x} »`);refresh();R.renderInc&&0}
  else if(k==='val'){validatePlan(cap)}
  else if(k==='ref'){ST.ref=true;tell('plan','refuser');R.log&&R.log('Décision','Plan de flotte refusé','plan',who(cap));const inc=R.incSel;try{if(inc&&inc.status==='proposal'&&R.refuseInc)R.refuseInc(inc)}catch(e){}R.toast&&R.toast('Plan refusé : le solveur propose une autre version','warn');refresh()}
  else if(k==='fifo'){ST.fifo=x==='1';refresh()}
  else if(k==='face'){ST.face=!ST.face;R.RENDER&&R.go('inc')}
}
function validatePlan(cap){if(ST.val)return;ST.val=true;tell('plan','valider');const inc=R.incSel;try{if(inc&&inc.status==='proposal'&&R.validateInc)R.validateInc(inc)}catch(e){}R.log&&R.log('Décision',`Plan de flotte validé : ${((PLAN()||{}).diff||[]).length} écarts`,'plan',who(cap));gain('sla',cap)}
