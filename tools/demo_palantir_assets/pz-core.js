/* ===== Palantir des colis · noyau : données, formats, icônes, scène, panneau ===== */
const R=window.__R4T;
const P=window.__PZ_P;
/* identité : capacités fournies par la source (Rayfin : SSO Fabric ; local : profil simulé explicite) */
const CAP=P.capacites||{roles:[],actions:[]};
const ROLE_OF={'plan.valider':'Tour de contrôle','plan.refuser':'Tour de contrôle','question.repondre':'Tour de contrôle','question.poser':'Tour de contrôle ou Superviseur de dépôt','compte.proteger':'Tour de contrôle ou Support','enlevement.affecter':'Tour de contrôle ou Superviseur de dépôt','quai.repondre':'Quai','expediteurs.prevenir':'Tour de contrôle ou Support'};
const can=a=>!a||(CAP.actions||[]).includes(a);
const gate=a=>can(a)?'':`aria-disabled="true" title="Réservé au rôle ${ROLE_OF[a]||'…'}"`;
const roleFor=a=>{const r=window.R4T_ROLES||{};return (CAP.roles||[]).find(x=>(r[x]||[]).includes(a))||(CAP.roles||[])[0]||'aucun rôle'};
const who=a=>`${CAP.nom||'—'} (${roleFor(a)})${CAP.simule?' · identité simulée':''}`;
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),lerp=(a,b,u)=>a+(b-a)*u;
const SHOT=new URLSearchParams(location.search).has('shot');if(SHOT)document.body.classList.add('pz-shot');
const RM=SHOT||(window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches);
const fmt=(n,d=0)=>n==null||isNaN(n)?'—':Number(n).toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d});
const pr=p=>p==null?'—':fmt(p,2);
const pc=(p,d=0)=>p==null?'—':fmt(p*100,d)+'\u00a0%';
const eur=(n,d=2)=>n==null?'—':fmt(n,d)+'\u00a0€';
const TZ='Europe/Paris';
const dtf=o=>new Intl.DateTimeFormat('fr-FR',{timeZone:TZ,...o});
const F={hm:dtf({hour:'2-digit',minute:'2-digit'}),dm:dtf({day:'2-digit',month:'2-digit'}),wd:dtf({weekday:'short',day:'2-digit',month:'2-digit'}),full:dtf({weekday:'short',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}),long:dtf({weekday:'long',day:'numeric',month:'long',year:'numeric'})};
const FU={dmy:new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',day:'2-digit',month:'2-digit',year:'numeric'}),wd:new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',weekday:'short',day:'2-digit',month:'2-digit'}),long:new Intl.DateTimeFormat('fr-FR',{timeZone:'UTC',weekday:'long',day:'numeric',month:'long',year:'numeric'})};
const ts=iso=>iso?new Date(iso):null;
const day=iso=>iso?new Date(iso+'T00:00:00Z'):null;
const hm=iso=>iso?F.hm.format(ts(iso)):'—';
const dmy=iso=>iso?FU.dmy.format(day(iso.slice(0,10))):'—';
const wdy=iso=>iso?FU.wd.format(day(iso.slice(0,10))):'—';
const shortHash=h=>h?String(h).slice(0,10)+'…':'—';
const ICO={
 box:'<path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="M3 7l9 4 9-4M12 11v10"/>',
 truck:'<path d="M2 6h11v10H2zM13 9h4l3 3v4h-7"/><circle cx="6" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
 alert:'<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
 snow:'<path d="M12 2v20M4.9 4.9l14.2 14.2M2 12h20M4.9 19.1L19.1 4.9"/><path d="M9 3l3 3 3-3M9 21l3-3 3 3M3 9l3 3-3 3M21 9l-3 3 3 3"/>',
 brain:'<circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4M5 5l2.5 2.5M16.5 16.5L19 19M19 5l-2.5 2.5M7.5 16.5L5 19"/>',
 cal:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
 shield:'<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
 scale:'<path d="M12 3v18M7 21h10M5 7h14"/><path d="M5 7l-3 7a4 4 0 0 0 6 0zM19 7l-3 7a4 4 0 0 0 6 0z"/>',
 mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
 graph:'<circle cx="5" cy="6" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M7.5 6h9M6.5 8l4.3 7.8M17.5 8l-4.3 7.8"/>',
 eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
 q:'<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01"/>',
 check:'<path d="M4 12l5 5L20 6"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
 next:'<path d="M9 5l7 7-7 7"/>',prev:'<path d="M15 5l-7 7 7 7"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
 play:'<path d="M7 4l13 8-13 8z"/>',route:'<circle cx="6" cy="19" r="2.5"/><circle cx="18" cy="5" r="2.5"/><path d="M8.5 19H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6.5"/>',
 lock:'<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',qr:'<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><path d="M14 14h3v3h-3zM18 18h3v3h-3zM14 20h2M20 14v2"/>',
 user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',bolt:'<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>'
};
const ic=(n,s=16,w=2)=>`<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICO[n]||''}</svg>`;
/* origine des données : réel, simulé, fixture */
const SRC=P.sources||{};
function badge(key,extra=''){
  const s=SRC[key]||{};
  if(s.kind==='fixture')return `<span class="pz-badge fix" title="Fixture en attendant la brique : ${esc(s.path)}">fixture · simulé</span>${extra}`;
  if(s.kind==='absent')return `<span class="pz-badge fix" title="${esc(s.path)} introuvable">donnée absente</span>`;
  if(s.simulated===false)return `<span class="pz-badge real" title="${esc(s.path)} · ${esc(s.sha256)}">réponses réelles</span>${extra}`;
  return `<span class="pz-badge sim" title="${esc(s.path)} · ${esc(s.sha256)}">simulé</span>${extra}`;
}
const realBadge=t=>`<span class="pz-badge real">${esc(t||'base Fabric')}</span>`;
const aiBadge=t=>`<span class="pz-badge ai">${ic('brain',11)} ${esc(t||'Microsoft-Decision-1.1')}</span>`;
const humBadge=t=>`<span class="pz-badge hum">${ic('user',11)} ${esc(t||'humain')}</span>`;
/* compteurs animés */
function countUp(root){
  $$('[data-to]',root).forEach(el=>{
    const to=+el.dataset.to,d=+(el.dataset.dec||0),suf=el.dataset.suf||'',from=+(el.dataset.from||0),dur=+(el.dataset.dur||1300);
    if(RM){el.textContent=fmt(to,d)+suf;return}
    const t0=performance.now();
    const step=now=>{const u=clamp((now-t0)/dur,0,1),e=1-Math.pow(1-u,3);el.textContent=fmt(lerp(from,to,e),d)+suf;if(u<1&&el.isConnected)requestAnimationFrame(step)};
    requestAnimationFrame(step);
  });
}
const num=(v,d=0,suf='',from=0)=>`<span class="pz-num" data-to="${v}" data-dec="${d}" data-suf="${esc(suf)}" data-from="${from}">${fmt(from,d)}${esc(suf)}</span>`;
/* minuteries de l'étape en cours (annulées à chaque changement d'étape) */
const TM=new Set();
const later=(fn,ms)=>{const id=setTimeout(()=>{TM.delete(id);fn()},ms);TM.add(id);return id};
const every=(fn,ms)=>{const id=setInterval(fn,ms);TM.add(-id);return id};
function clearTimers(){TM.forEach(id=>id<0?clearInterval(-id):clearTimeout(id));TM.clear()}
const sec=t=>`<div class="pz-sec">${t}</div>`;
/* échelles de couleur */
const heatHue=p=>p<.5?175-130*p*2:45-45*(p-.5)*2;
const heatCol=(p,a=1)=>`hsla(${heatHue(clamp(p,0,1))},88%,${56+4*(1-p)}%,${a})`;
const LEVELS=[['aucun','Aucun',175],['moins_30','< 30 min',90],['30_120','30 min à 2 h',40],['plus_120','> 2 h',0]];
const ROUTE={automatic:'Automatique',human_validates:"L'humain valide",human_decides:"L'humain décide",human_review:'Revue humaine'};
const route=r=>`<span class="pz-route ${esc(r)}">${esc(ROUTE[r]||r||'—')}</span>`;
const KIND={mixte:['Mixte','#5eead4'],navette:['Navette','#fbbf24'],local:['Locale','#d7f36a'],livraison:['Livraison','#d7f36a'],enlevement:['Enlèvement','#7dd3fc'],relais:['Relais','#a78bfa'],pickup:['Enlèvement','#7dd3fc'],delivery:['Livraison','#d7f36a'],mixed:['Mixte','#5eead4'],shuttle:['Navette','#fbbf24'],relay:['Relais','#a78bfa'],reserve:['Réserve','#f87171'],reposition:['Repositionnement','#9fb8b6']};
const kind=k=>KIND[k]||[k||'—','#9fb8b6'];
const NAMES={recipient:'Destinataire',sender:'Zara (expéditeur)'};
const nice=id=>NAMES[id]||id;
