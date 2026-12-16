/* ===== Palantir des colis · croyance d'un colis (Belief v1) ===== */
const RC=P.recit||{};const ACC=RC.comptes||{};const TF=P.tour||{};
const ZB=(P.croyances&&P.croyances.zara)||{},SB=(P.croyances&&P.croyances.silence)||{};
const BEL=ZB.snaps||[],SIL=SB.snaps||[];
const C360=TF.colis_360||{id:'360',destination:'Le Plessis-Robinson',cm:[],kg:null};
const PLACES=(P.geo&&P.geo.places)||{};
const FICTIF=`<span class="pz-badge sim" title="Noms et chiffres issus du jeu de données synthétique fourni">${esc(P.fictif||'données fictives du jeu fourni')}</span>`;
const norm=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
const HUBN={1:'Paris',2:'Lyon',3:'Marseille',4:'Tours',5:'Bourges',6:'Issy-les-Moulineaux'};
function plabel(kind,id){
  const s=String(id||'');
  if(kind==='unknown'||(!s&&kind!=='sender'))return 'Lieu inconnu';
  if(kind==='sender')return s||'Chez l\'expéditeur';
  if(kind==='recipient'||kind==='person')return s||'Destinataire';
  const m=/^entrep[oô]t (\d)$/i.exec(s);if(m)return `Entrepôt ${m[1]} · ${HUBN[m[1]]||''}`;
  return s;
}
const holder=h=>h?plabel(h.kind,h.id):'—';
const placeLL=(kind,id)=>{
  const s=norm(id);
  if(kind==='sender')return DEP.TRS;
  if(/entrepot 6|issy/.test(s))return DEP.ISY;if(/priest/.test(s))return PLACES['saint-priest']||DEP.LYO;
  if(/van-trs-07/.test(s))return PLACES['saint-priest']||DEP.LYO;
  if(/plessis|destinataire/.test(s))return PLACES['le plessis-robinson']||DEP.ISY;
  if(/tours/.test(s))return DEP.TRS;if(/lyon/.test(s))return DEP.LYO;if(/bourges/.test(s))return DEP.BOU;
  return null;
};
const top1=s=>(s.locations||[]).slice().sort((a,b)=>b.p-a.p)[0]||{};
const known=s=>(s.locations||[]).filter(l=>l.place_kind!=='unknown').sort((a,b)=>b.p-a.p)[0]||top1(s);
function beliefBars(s){
  return `<div class="pz-belief">${(s.locations||[]).slice().sort((a,b)=>b.p-a.p).map(l=>`<div class="b ${l.place_kind==='unknown'?'unk':l.place_kind==='vehicle'?'veh':''}"><span class="n">${esc(plabel(l.place_kind,l.place_id))}<small>${esc(l.place_kind)}</small></span><div class="t"><i style="transform:scaleX(${clamp(l.p,0,1)})"></i></div><span class="p">${pc(l.p,1)}</span></div>`).join('')}</div>`;
}
function meters(s){
  const en=s.entropy_bits??0,an=s.anomaly_p??0,si=s.silence_h??0,po=s.p_on_time??0;
  const m=(l,v,cls,w,col)=>`<div class="pz-meter ${cls}"><small>${l}</small><b>${v}</b><div class="bar"><i style="width:${clamp(w,0,1)*100}%;background:${col}"></i></div></div>`;
  return `<div class="pz-meters">${m('Silence',fmt(si,1)+' h',si>6?'warn':'',si/60,'var(--warn)')}${m("Probabilité d'anomalie",pr(an),an>.4?'bad':an>.1?'warn':'ok',an,an>.4?'var(--bad)':'var(--warn)')}${m('Entropie',fmt(en,2)+' bit',en>2?'bad':en>.8?'warn':'ok',en/4,en>2?'var(--bad)':en>.8?'var(--warn)':'var(--lime)')}${m("P(à l'heure)",pr(po),po<.5?'bad':po<.85?'warn':'ok',po,po<.5?'var(--bad)':'var(--lime)')}</div>`;
}
function chain(snaps,cur,dest){
  const nodes=[],key=h=>h?`${h.kind}:${h.id}`:'';
  snaps.forEach(s=>{const h=s.holder_confirmed;if(h&&!nodes.some(n=>n.k===key(h)))nodes.push({k:key(h),l:holder(h)});const o=s.open_transfer;if(o&&o.to&&!nodes.some(n=>n.k===key(o.to)))nodes.push({k:key(o.to),l:holder(o.to),pend:true})});
  if(dest)nodes.push({k:'dest',l:dest,future:true});
  const s=snaps[cur]||{},h=key(s.holder_confirmed),o=s.open_transfer,ci=nodes.findIndex(n=>n.k===h),oi=o?nodes.findIndex(n=>n.k===key(o.to)):-1,unk=(s.anomaly_p||0)>.4;
  return `<div class="pz-chain">${nodes.map((n,i)=>{const cls=i<ci?'done':i===ci?(o?'done':'cur'):'';const open=i===oi;return `<div class="n ${cls} ${open?'open cur':''}"><span class="o" ${i===ci&&unk?'style="border-color:var(--bad);box-shadow:0 0 0 5px rgba(248,113,113,.18)"':''}>${i<ci||(i===ci&&o)?ic('check',11,3):''}</span><b>${esc(n.l)}</b>${open?'<span style="color:var(--warn)">passation ouverte</span>':i===ci&&unk?'<span style="color:#fca5a5">plus de nouvelles</span>':n.future?'<span>destination</span>':''}</div>`}).join('')}</div>`;
}
function curve(snaps,cur,key='p_on_time',lab="P(à l'heure)"){
  const W=600,H=150,pad=30,n=snaps.length;if(!n)return '';const ys=snaps.map(s=>s[key]??0);
  const x=i=>pad+(W-2*pad)*(n>1?i/(n-1):.5),y=v=>14+(H-40)*(1-v);
  const pts=ys.map((v,i)=>[x(i),y(v)]);const d=pts.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join('');
  let len=0;for(let i=1;i<pts.length;i++)len+=Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]);
  const grid=[0,.5,1].map(v=>`<line class="gr" x1="${pad}" x2="${W-pad}" y1="${y(v)}" y2="${y(v)}"/><text x="2" y="${y(v)+3}">${pr(v)}</text>`).join('');
  return `<svg class="pz-curve" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="${esc(lab)} au fil du temps"><defs><linearGradient id="pzCurveFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#d7f36a" stop-opacity=".28"/><stop offset="1" stop-color="#d7f36a" stop-opacity="0"/></linearGradient></defs>${grid}
  <path class="ar" d="${d}L${x(n-1)} ${H-26}L${x(0)} ${H-26}Z"/><path class="ln" d="${d}" style="--len:${len.toFixed(0)}"/>
  <line x1="${x(cur)}" x2="${x(cur)}" y1="10" y2="${H-26}" stroke="rgba(215,243,106,.35)" stroke-dasharray="3 3"/>
  ${pts.map((p,i)=>`<circle class="pt ${i===cur?'cur':''}" cx="${p[0]}" cy="${p[1]}" r="${i===cur?6:3.5}" ${snaps[i].simulated?'':'style="stroke:#7dd3fc"'}/><text x="${p[0]}" y="${H-8}" text-anchor="middle">${F.dm.format(ts(snaps[i].as_of))}</text>`).join('')}</svg>`;
}
function objHead(icon,id,meta,tone){
  const st=tone==='warn'?'background:linear-gradient(135deg,rgba(251,191,36,.1),rgba(248,113,113,.05));border-color:rgba(251,191,36,.35)':'';
  return `<div class="pz-obj" style="${st}"><div class="ic" ${tone==='warn'?'style="color:var(--warn);background:rgba(251,191,36,.12);border-color:rgba(251,191,36,.4)"':''}>${ic(icon,26)}</div><div><b>${id}</b><div class="meta">${meta}</div></div><div style="text-align:right">${FICTIF}</div></div>`;
}
const snapTag=s=>s.simulated?'<span class="pz-badge sim">simulé</span>':'<span class="pz-badge real">historique</span>';
function stakeBox(meta){
  const st=meta.stake||{};if(st.stake_eur==null)return '';
  return `<div class="pz-stake"><span>Valeur en jeu : pénalité ${eur(st.penalty_eur,0)} + rétention du compte ${eur(st.retention_eur,0)}<small style="display:block;color:var(--mut);font-size:11px;margin-top:2px">${esc(st.rule||'')}</small></span><b>${eur(st.stake_eur,0)}</b></div>`;
}
function beliefView(meta,snaps,cur,opts={}){
  const s=snaps[cur]||{},acc=meta.account||s.account||{};
  return `${objHead(opts.icon||'box',`Colis n° ${esc(meta.parcel_id||s.parcel_id||'')}${acc.name?' · '+esc(acc.name):''}`,`${esc(meta.route||'')}${acc.segment?' · '+esc(acc.segment):''}${meta.contract_deadline?' · date limite '+dmy(meta.contract_deadline):''}`,opts.tone)}
  <div class="pz-snap" id="${opts.pre}-lb">${snapTag(s)}<b>${esc(s.label||'')}</b><span class="mut sm">${F.full.format(ts(s.as_of))}</span></div>
  ${sec('Croyance · où est le colis ?')}<div id="${opts.pre}-bb">${beliefBars(s)}</div><div id="${opts.pre}-mt">${meters(s)}</div>
  ${sec('Chaîne de garde')}<div id="${opts.pre}-ch">${chain(snaps,cur,opts.dest)}</div>
  ${opts.curve?`${sec(opts.curveLab||"Probabilité d'être à l'heure")}<div id="${opts.pre}-cv">${curve(snaps,cur)}</div>`:''}
  ${opts.stake?stakeBox(meta):''}`;
}
function updBelief(meta,snaps,cur,opts){
  const s=snaps[cur]||{},g=id=>$('#'+opts.pre+id);if(!g('-bb'))return;
  g('-lb').innerHTML=`${snapTag(s)}<b>${esc(s.label||'')}</b><span class="mut sm">${F.full.format(ts(s.as_of))}</span>`;
  g('-bb').innerHTML=beliefBars(s);g('-mt').innerHTML=meters(s);g('-ch').innerHTML=chain(snaps,cur,opts.dest);if(g('-cv'))g('-cv').innerHTML=curve(snaps,cur);
  const k=known(s),ll=placeLL(k.place_kind,k.place_id)||opts.ll;const ring=clamp(s.anomaly_p||0,0,1);
  if(MAPX.mode==='svg')SV.drawPin({ll,label:opts.pin,ring});else if(MAPX.mode==='azure')AZ.movePin(ll);
}
function playBelief(meta,snaps,opts,from=0,to=snaps.length-1,ms=1700){
  let i=from;updBelief(meta,snaps,i,opts);every(()=>{if(i<to){i++;updBelief(meta,snaps,i,opts)}},ms);
}
function question(q,ans){
  q=q||{};
  return `<div class="pz-q"><div class="to">${ic('q',14)} Une seule question fermée · à : ${esc(q.to_role||'')} ${q.target_id?'· '+esc(q.target_id):''}</div><div class="qq">« ${esc(q.question||'')} »</div>
  <div class="pz-chips" style="margin-bottom:12px">${q.expected_entropy_reduction_bits!=null?`<span class="pz-badge ai">gain attendu ${fmt(q.expected_entropy_reduction_bits,2)} bit</span>`:''}${q.stake_eur!=null?`<span class="pz-badge sim">enjeu ${eur(q.stake_eur,0)}</span>`:''}</div>
  <div class="act">${ans?`<span class="pz-stamp ok">${ic('check',16,3)} « ${esc(ans)} »</span><span class="mut sm">la réponse devient une étiquette de calibration</span>`:`<button class="pz-btn ok" data-ans="oui">${ic('check',16)} Oui</button><button class="pz-btn no" data-ans="non">${ic('x',16)} Non</button><span class="mut sm">la réponse met à jour la croyance</span>`}</div></div>`;
}
