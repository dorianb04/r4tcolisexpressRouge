/* ===== Palantir des colis · imprévu, matrice d'impact, plan du solveur, what-if ===== */
const IMP=P.impact||{};const PL3=P.plans||{};
function incidentPanel(){
  return `<div class="pz-chips" style="margin-bottom:10px"><span class="chip bad">${ic('alert',12)} Imprévu reçu</span><span class="chip">${esc(IMP.incident_id||'')}</span><span class="chip">${IMP.received_at?F.full.format(ts(IMP.received_at)):''}</span><span class="chip">empreinte ${shortHash(IMP.source_sha256)}</span></div>
  <div class="pz-msg" id="pz-type"><span class="cur"></span></div>
  <div class="pz-model" id="pz-orb" style="opacity:.35"><span class="orb"></span><div style="flex:1"><b>Microsoft-Decision-1.1</b> lit ce texte <b>une seule fois</b><div class="mut sm">${(RC.decision||{}).questions||''} questions en une requête · ${(RC.decision||{}).latence_ms||''} ms sur connexion ouverte · ${(RC.decision||{}).jetons||''} jetons générés</div></div><div style="text-align:right"><b class="pz-big ai" style="font-size:34px;margin:0" id="pz-nv">…</b><span class="mut xs">variables calibrées</span></div></div>
  <div class="pz-src">${badge('impact')}<span>${esc(IMP.model_version||'')} · ${esc(IMP.policy_version||'')}</span></div>`;
}
function typewrite(text){
  const el=$('#pz-type');if(!el)return;const hl=t=>esc(t).replace(/(BLIZZARD|verglas|neige|interdits[^;]*|route fermée[^.]*|n'est PAS fermée|bloqué|pas confirmé|\?\?)/gi,'<mark>$1</mark>');
  if(RM){el.innerHTML=hl(text);return done()}
  let i=0;const tick=()=>{i=Math.min(text.length,i+3);el.innerHTML=hl(text.slice(0,i))+'<span class="cur"></span>';if(i<text.length)later(tick,16);else done()};tick();
  function done(){later(()=>{const o=$('#pz-orb');if(!o)return;o.style.transition='opacity .6s';o.style.opacity=1;const nv=$('#pz-nv');nv.dataset.to=IMP.variables||0;countUp(o)},400)}
}
function heatPanel(){
  const TYL={weather:'météo',road:'route',vehicle:'véhicule',warehouse:'entrepôt',other:'autre',meteo:'météo',accident:'accident',greve:'grève',autre:'autre',moins_2h:'< 2 h','2h_6h':'2 h à 6 h',plus_6h:'> 6 h',inconnue:'inconnue'};const tr=o=>Object.fromEntries(Object.entries(o||{}).map(([k,v])=>[TYL[k]||k,v]));
  const cs=IMP.corridors||[],vs=IMP.vehicles||[],inc=IMP.incident||{},ty=tr((inc.type||{}).p),sev=inc.severity_levels||{},du=tr((inc.duration||{}).p);
  const cell=(p,hue,i)=>`<td class="cell" style="background:hsla(${hue},85%,55%,${(.1+.85*p).toFixed(2)});animation-delay:${i*14}ms">${fmt(p*100,0)}</td>`;
  let k=0;
  const rows=cs.map(c=>`<tr><td class="nm">${esc(c.corridor.replace('>',' → '))}</td><td class="pa"><div style="display:flex;align-items:center;gap:6px"><div class="bar" style="flex:1"><i style="width:${c.p_affected*100}%;background:${heatCol(c.p_affected)}"></i></div><b class="pz-num" style="width:34px;text-align:right">${pr(c.p_affected)}</b></div></td>${LEVELS.map(([l,,h])=>cell((c.delay_levels||{})[l]||0,h,k++)).join('')}<td class="pz-num" style="color:#c9dbd8">${fmt(c.expected_delay_min)} min</td><td>${route(c.route)}</td></tr>`).join('');
  const counts={};[...cs,...vs].forEach(x=>{counts[x.route]=(counts[x.route]||0)+1});
  const bar=(o,col)=>Object.entries(o).sort((a,b)=>b[1]-a[1]).map(([n,p])=>`<div style="display:grid;grid-template-columns:110px 1fr 40px;gap:8px;align-items:center;font-size:12px;margin:3px 0"><span>${esc(n)}</span><div class="bar"><i style="width:${p*100}%;background:${col}"></i></div><b class="pz-num">${pr(p)}</b></div>`).join('');
  return `<div class="pz-grid pz-g3" style="gap:14px"><div><h4 class="mut xs" style="margin:0 0 4px;letter-spacing:.08em;text-transform:uppercase">Type d'imprévu</h4>${bar(ty,'var(--pz-ai)')}</div><div><h4 class="mut xs" style="margin:0 0 4px;letter-spacing:.08em;text-transform:uppercase">Gravité · score ${pr(inc.severity_score)}</h4>${bar(sev,'var(--warn)')}</div>${Object.keys(du).length?`<div><h4 class="mut xs" style="margin:0 0 4px;letter-spacing:.08em;text-transform:uppercase">Durée</h4>${bar(du,'var(--info)')}</div>`:''}</div>
  ${sec(`Matrice d'impact · ${cs.length} corridors × niveaux de retard (%)`)}
  <table class="pz-heat"><thead><tr><th>Corridor</th><th>P(touché)</th>${LEVELS.map(l=>`<th>${l[1]}</th>`).join('')}<th>Retard espéré</th><th>Routage</th></tr></thead><tbody>${rows}</tbody></table>
  ${sec(`${vs.length} camionnettes · probabilité d'indisponibilité`)}<div class="pz-vans">${vs.map((v,i)=>`<div style="background:${heatCol(v.p_unavailable,.25+.7*v.p_unavailable)};animation-delay:${400+i*25}ms" title="${esc(v.vehicle_id)} · touchée ${pr(v.p_affected)}">${esc(v.vehicle_id.replace('VAN-',''))}<b>${fmt(v.p_unavailable*100,0)}</b></div>`).join('')}</div>
  <div class="pz-legend"><span>Routage par confiance :</span>${Object.entries(counts).map(([r,n])=>`${route(r)} <b>${n}</b>`).join(' ')}<span>seuils 0,85 / 0,60</span></div>
  <div class="pz-honest">${ic('shield',13)} Le modèle se trompe parfois : ses erreurs réelles tombent toutes sous le seuil de confiance, c'est alors l'humain qui décide.</div>
  <div class="pz-src">${badge('impact')}<span>ImpactMatrix v1 · ${fmt(IMP.variables)} variables · le solveur la consomme telle quelle</span></div>`;
}
function facePanel(){
  const rows=RC.face_a_face||[],d=RC.decision||{};
  return `<div class="pz-kpis" style="grid-template-columns:repeat(4,minmax(0,1fr))"><div class="pz-kpi"><small>Questions par requête</small><b>${num(d.questions||0)}</b></div><div class="pz-kpi"><small>Latence (connexion ouverte)</small><b>${num(d.latence_ms||0,0,' ms')}</b></div><div class="pz-kpi"><small>Connexion neuve</small><b>≈ ${d.latence_neuve_s||1} s</b></div><div class="pz-kpi"><small>Jetons générés</small><b>${num(d.jetons||0)}</b></div></div>
  ${sec('Quatre textes réels · un if/else par mots-clés contre Decision-1.1')}
  <div class="pz-face">${rows.map((r,i)=>`<div class="fr" style="animation-delay:${i*.12}s"><div class="cs"><b>${esc(r.cas)}</b><span>${esc(r.extrait)}</span></div><div class="ie">${ic('x',14,3)}<span><small>if / else</small>${esc(r.if_else)}</span></div><div class="md">${ic('check',14,3)}<span><small>Decision-1.1</small>${esc(r.modele)}</span></div><p>${esc(r.pourquoi)}</p></div>`).join('')}</div>
  <div class="pz-honest">${ic('shield',13)} Le modèle se trompe parfois, mais c'est alors l'humain qui décide : chaque réponse sous 0,85 de confiance lui est renvoyée.</div>
  <div class="pz-src">${badge('impact')}<span>${esc(RC.face_source||'')}</span></div>`;
}
function zaraExposure(){
  const tr=(R.PL||[]).filter(p=>p.snd===(ACC.zara||{}).sender_id&&p.st===1);if(!tr.length)return '';
  const cp=n=>{const c=(IMP.corridors||[]).find(x=>x.corridor===n);return c?c.p_affected:null};
  const grp=[['vers Lyon',/priest|venissieux|lyon/,'Tours>Lyon'],['vers l\'Île-de-France',/plessis|meudon|issy|paris/,'Tours>Issy-les-Moulineaux'],['autour de Tours',/joue|riche|tours/,'Tours>Tours']].map(([l,re,c])=>({l,n:tr.filter(p=>re.test(norm(p.city))).length,p:cp(c)})).filter(g=>g.n);
  return `${sec('Et pour Zara ?')}<div class="pz-grid pz-g3">${grp.map(g=>`<div class="pz-card ${g.p>.5?'bad':''}" style="padding:12px 14px"><h4>${g.n} colis ${esc(g.l)}</h4><span class="pz-big ${g.p>.5?'bad':'lime'}" style="font-size:34px">${g.p==null?'—':g.p<.01?'≈ 0':pr(g.p)}</span><p>probabilité d'être touché</p></div>`).join('')}</div>`;
}
function corrPanel(){
  const cs=corridorPairs();
  return `<p class="pz-lead" style="font-size:15px">Les corridors s'allument selon leur probabilité d'être touchés. Les relais de <b>Bourges</b> et de <b>Lyon</b> permettent de passer un colis de camionnette en camionnette, sans quai.</p>
  <div class="pz-legend" style="margin:8px 0 12px"><span>P(touché)</span><span class="sc" style="background:linear-gradient(90deg,${heatCol(0)},${heatCol(.5)},${heatCol(1)})"></span><span>0 → 1</span></div>
  <div class="pz-mis">${cs.map(c=>`<div class="pz-mi" style="grid-template-columns:1fr 160px 60px 120px"><b>${esc(c.label)}</b><div class="bar"><i style="width:${c.p*100}%;background:${heatCol(c.p)}"></i></div><span class="pz-num">${pr(c.p)}</span>${route(c.route)}</div>`).join('')}</div>
  ${zaraExposure()}
  <div class="pz-src">${badge('impact')}<span>probabilité maximale des deux sens · tracé schématique entre dépôts</span></div>`;
}
const KPI_DEF=[['account_value_protected_eur','Valeur des comptes protégée',0,' €'],['expected_value_lost_eur','Valeur perdue espérée',0,' €'],['parcels_planned','Colis planifiés',0,''],['parcels_deferred','Différés',0,''],['held_for_reopening','Retenus (réouverture)',0,''],['flagged_too_big','Hors gabarit (signalés)',0,''],['relays','Relais',0,''],['km','Kilomètres',0,' km'],['co2_kg','CO₂',0,' kg'],['fill_rate_m3','Remplissage m³',0,' %']];
function kpiGrid(k,base){
  return `<div class="pz-kpis" id="pz-kpis">${KPI_DEF.map(([key,l,d,u])=>{let v=(k||{})[key];if(v==null)return '';const pct=key==='fill_rate_m3';if(pct)v=v*100;let b=(base||{})[key];if(b!=null&&pct)b=b*100;const dl=b!=null&&Math.abs(v-b)>1e-9?v-b:null;const bad=['parcels_deferred','expected_penalty_eur','expected_value_lost_eur','held_for_reopening','km','co2_kg'].includes(key);
    return `<div class="pz-kpi" data-k="${key}"><small>${l}</small><b>${num(v,d,u,b!=null?b:0)}</b>${dl!=null?`<span class="dl ${(dl>0)===bad?'up':'dn'}">${dl>0?'+':''}${fmt(dl,d)}${u}</span>`:'<span class="dl" style="opacity:.0">·</span>'}</div>`}).join('')}</div>`;
}
function missionsList(plan,n=8){
  return `<div class="pz-mis">${((plan&&plan.missions)||[]).slice(0,n).map(m=>{const[kl,kc]=kind(m.kind);const stops=(m.stops||[]).map(s=>{const nm=String(s.place||'').split('|').pop();return s.kind==='relay_meet'?`<b>relais ${esc(nm)}${s.relay_with?' ↔ '+esc(s.relay_with):''}</b>`:esc(nm)}).join(' → ');
    return `<div class="pz-mi ${m.changed_from_previous?'chg':''}"><b>${esc(m.vehicle_id)}</b><span class="k" style="color:${kc};background:${kc}1f;border:1px solid ${kc}66">${kl}</span><span class="st" title="${esc(stops.replace(/<[^>]+>/g,''))}">${stops}</span><span class="pz-num mut">${fmt(m.km,0)} km</span><div class="bar" title="remplissage max ${fmt(m.fill_max_m3,2)} m³"><i style="width:${clamp((m.fill_max_m3||0)/3.65,0,1)*100}%;background:var(--info)"></i></div></div>`}).join('')}</div>`;
}
function m3Bars(plan){
  const o=(plan&&plan.m3_value_by_corridor)||{},e=Object.entries(o).filter(x=>x[1]>=.05).sort((a,b)=>b[1]-a[1]).slice(0,8),mx=Math.max(1,...e.map(x=>x[1]));if(!e.length)return '<p class="mut sm">Aucun corridor ne gagne à un m³ de plus dans ce plan.</p>';
  return `<div class="pz-m3">${e.map(([k,v],i)=>`<div class="r"><span>${esc(k.replace('>',' → '))}</span><div class="t"><i style="width:${v/mx*100}%;animation-delay:${i*60}ms"></i></div><b class="pz-num" style="text-align:right">${eur(v,1)}</b></div>`).join('')}</div>`;
}
function planPanel(){
  const p=PL3.avant;if(!p)return '<p class="mut">Plan du solveur absent.</p>';
  return `<div class="pz-chips" style="margin-bottom:10px">${badge('plan_avant')}<span class="chip">calculé ${p.computed_at?F.full.format(ts(p.computed_at)):''}</span><span class="chip">${fmt(p.missions_total)} missions</span><span class="chip">objectif : garde › pénalités € › km › CO₂</span></div>
  ${kpiGrid(p.kpis)}
  ${sec('Missions modifiées · relais de camionnette en camionnette')}${missionsList(p,7)}
  ${sec('Valeur du m³ par corridor · ce que rapporte un m³ de plus, maintenant')}${m3Bars(p)}`;
}
function whatIfPanel(choice){
  const base=PL3.avant||{},w=base.what_if||(PL3.oui||{}).what_if||{},QS=IMP.questions_for_humans||[],q=QS.find(x=>w.variable&&x.variable===w.variable)||QS.find(x=>/Lyon>Marseille/.test(x.variable||''))||QS[0]||{};
  const cur=choice==='oui'?PL3.oui:choice==='non'?PL3.non:null;
  const opt=(id,lab,o)=>`<div class="o ${choice===id?'sel':''}"><small>${lab}</small><b>${eur((o||{}).expected_penalty_eur)}</b><span class="mut sm">pénalités espérées · ${fmt((o||{}).km,0)} km</span></div>`;
  return `<div class="pz-q"><div class="to">${ic('q',14)} La variable la plus incertaine devient une question · à : ${esc(q.to_role||'responsable de la tour de contrôle')}</div>
   <div class="qq">« ${esc(q.question||w.variable||'')} »</div><div class="mut sm" style="margin:-4px 0 12px">${esc(q.reason||'')}${w.p!=null?` · P(vrai) = ${pr(w.p)}`:''}</div>
   <div class="act"><button class="pz-btn ok" data-wi="oui" aria-pressed="${choice==='oui'}">${ic('check',16)} Oui</button><button class="pz-btn no" data-wi="non" aria-pressed="${choice==='non'}">${ic('x',16)} Non</button></div>
   <div class="pz-wi">${opt('oui','Plan si oui',w.if_true)}${opt('non','Plan si non',w.if_false)}</div>
   <div class="pz-stake"><span>Enjeu de la réponse (valeur de l'information)</span><b>${eur(w.stake_eur)}</b></div></div>
  ${sec(cur?`Plan recalculé · réponse « ${choice} »`:'Plan proposé · avant votre réponse')}${kpiGrid((cur||base).kpis,cur?base.kpis:null)}
  ${sec('Écart avec le plan en cours')}<div class="pz-diff">${((cur||base).diff||[]).map(d=>`<div class="d"><b>${esc(d.vehicle_id)}</b><span>${esc(d.change)}</span></div>`).join('')}</div>
  <div class="pz-src">${badge(cur?(choice==='oui'?'plan_oui':'plan_non'):'plan_avant')}<span>FleetPlan v1 · ${esc((cur||base).inputs_sha256||'')}</span></div>`;
}
