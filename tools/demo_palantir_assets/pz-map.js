/* ===== Palantir des colis · cartes : Azure Maps (tour vivante) ou SVG intégré (plan B) ===== */
const GEO=P.geo||{};
const DEP=GEO.depots||{};
const LEA_LINE=((P.lea&&P.lea.polyline)||[]).map(x=>[x.lon,x.lat]);
/* corridors non orientés : un trait par paire, probabilité maximale des deux sens */
function corridorPairs(){
  const m=new Map();
  ((P.impact&&P.impact.corridors)||[]).forEach(c=>{
    if(!c.geom||c.geom.length<2)return;const [a,b]=String(c.corridor).split('>');const k=[a,b].sort().join('|');
    const o=m.get(k);if(!o||c.p_affected>o.p)m.set(k,{k,label:`${a} ⇄ ${b}`,p:c.p_affected,geom:c.geom,route:c.route,delay:c.expected_delay_min});
  });
  return [...m.values()].sort((a,b)=>b.p-a.p).map((c,i)=>({...c,rank:i}));
}
function circle(ll,km,n=48){const out=[];for(let i=0;i<=n;i++){const a=i/n*2*Math.PI;out.push([ll[0]+km/(111*Math.cos(ll[1]*Math.PI/180))*Math.cos(a),ll[1]+km/111*Math.sin(a)])}return out}
const cumLen=g=>{const c=[0];for(let i=1;i<g.length;i++)c.push(c[i-1]+Math.hypot((g[i][0]-g[i-1][0])*Math.cos(g[i][1]*Math.PI/180),g[i][1]-g[i-1][1]));return c};
function along(g,c,u){const L=c[c.length-1]*u;let i=1;while(i<c.length-1&&c[i]<L)i++;const s=c[i]-c[i-1]||1,f=(L-c[i-1])/s;return [lerp(g[i-1][0],g[i][0],f),lerp(g[i-1][1],g[i][1],f)]}
const SNOW_LL=[4.55,45.85];
/* camionnettes du plan qui roulent le long de leurs missions */
function vanTracks(plan){
  return ((plan&&plan.missions)||[]).filter(m=>m.geom&&m.geom.length>=2&&m.km>0).map((m,i)=>({id:m.vehicle_id,kind:m.kind,g:m.geom,c:cumLen(m.geom),per:9000+((m.km||100)*28),off:(i*0.137)%1,chg:m.changed_from_previous}));
}
function vanPos(tr,now){const u=((now/tr.per)+tr.off)%1,pp=u<.5?u*2:2-u*2;return along(tr.g,tr.c,pp)}
/* flocons sur la carte (les deux modes) */
function snowLayer(on){
  const wrap=$('.mapwrap');if(!wrap)return;let s=$('#pz-snowfx');
  if(!s){s=document.createElement('div');s.id='pz-snowfx';s.className='pz-snow';let h='';for(let i=0;i<90;i++){const x=(i*37.7)%100,d=6+((i*13)%9),dl=-((i*7.3)%12),sz=2+(i%3);h+=`<i style="left:${x}%;width:${sz}px;height:${sz}px;animation-duration:${d}s;animation-delay:${dl}s;opacity:${.35+(i%5)/10}"></i>`}s.innerHTML=h;wrap.appendChild(s)}
  s.classList.toggle('on',!!on&&!RM);
}
const MAPX={mode:null,spec:{},timer:0,vans:[],
  init(){
    if(this.mode)return;
    if(window.__PZ_FALLBACK){this.useSvg(window.__PZ_FALLBACK);return}
    if(R.MAPOK){this.useAzure();return}
    let n=0;const w=setInterval(()=>{n++;if(this.mode){clearInterval(w);return}if(window.__PZ_FALLBACK){clearInterval(w);this.useSvg(window.__PZ_FALLBACK)}else if(R.MAPOK){clearInterval(w);this.useAzure()}else if(n>60){clearInterval(w);this.useSvg('timeout')}},250);
  },
  useAzure(){this.mode='azure';AZ.setup();this.apply()},
  useSvg(reason){if(this.mode==='svg')return;this.mode='svg';SV.setup(reason);this.apply()},
  set(spec){this.spec=Object.assign({snow:false,corr:false,relays:false,plan:null,lea:null,pin:null,fly:null,focus:null,draw:false},spec||{});this.apply()},
  apply(){
    snowLayer(this.spec.snow);
    this.vans=this.spec.plan?vanTracks(this.spec.plan):[];
    if(this.mode==='azure')AZ.apply(this.spec);else if(this.mode==='svg')SV.apply(this.spec);
    if(window.PZFX)window.PZFX.apply(this.spec,this.mode);
  },
  frame(now){if(this.mode==='azure')AZ.frame(now);else if(this.mode==='svg')SV.frame(now)}
};
const FLY={
  france:{c:[2.6,46.55],z:5.25,b:[-4.8,42.3,8.2,51.1]},
  centre:{c:[2.9,46.6],z:6.4,b:[0.2,45.2,5.6,47.9]},
  lyon:{c:[4.62,45.9],z:7.7,b:[3.6,45.3,5.5,46.4]},
  paris:{c:[2.35,48.84],z:10.5,b:[2.05,48.70,2.65,48.97]},
  rhone:{c:[4.9,44.6],z:7,b:[3.9,43.1,6.0,46.1]},
  mande:{c:[2.42,48.85],z:12,b:[2.30,48.80,2.52,48.90]},
  lyonq:{c:[4.92,45.72],z:11,b:[4.75,45.64,5.05,45.80]},
  ouest:{c:[1.6,48.1],z:7,b:[0.3,47.1,2.8,49.0]},
  quai:{c:[4.82,45.79],z:11.5,b:[4.70,45.72,4.95,45.86]},
  south:{c:[3.6,45.6],z:6.1,b:[-0.2,43.0,6.2,48.9]}
};
/* ---------- Azure Maps ---------- */
const AZ={ds:null,dsV:null,mk:[],rev:0,revT:0,
  map(){return R.MAP&&R.MAP()},
  setup(){
    const M=this.map();if(!M||this.ds)return;
    this.ds=new atlas.source.DataSource();this.dsV=new atlas.source.DataSource();M.sources.add([this.ds,this.dsV]);
    const before=M.layers.getLayerById('trksel')?'trksel':undefined;
    const col=['interpolate',['linear'],['get','p'],0,'#2dd4bf',.5,'#fbbf24',1,'#f43f5e'];
    const add=l=>M.layers.add(l,before);
    add(new atlas.layer.PolygonLayer(this.ds,'pz-snow',{fillColor:'rgba(186,230,253,0.16)',filter:['==',['get','k'],'snow']}));
    add(new atlas.layer.LineLayer(this.ds,'pz-snow-ln',{strokeColor:'#bae6fd',strokeWidth:1.5,strokeDashArray:[2,2],strokeOpacity:.7,filter:['==',['get','k'],'snowln']}));
    add(new atlas.layer.LineLayer(this.ds,'pz-lea',{strokeColor:'#d7f36a',strokeWidth:5,strokeOpacity:.9,lineJoin:'round',filter:['==',['get','k'],'lea']}));
    add(new atlas.layer.LineLayer(this.ds,'pz-corr-glow',{strokeColor:col,strokeWidth:['+',8,['*',14,['get','p']]],strokeOpacity:.22,blur:6,lineCap:'round',filter:['all',['==',['get','k'],'corr'],['<',['get','rank'],0]]}));
    add(new atlas.layer.LineLayer(this.ds,'pz-corr',{strokeColor:col,strokeWidth:['+',2,['*',6,['get','p']]],strokeOpacity:.95,lineCap:'round',lineJoin:'round',filter:['all',['==',['get','k'],'corr'],['<',['get','rank'],0]]}));
    add(new atlas.layer.LineLayer(this.ds,'pz-mis-glow',{strokeColor:['get','col'],strokeWidth:['case',['get','hl'],12,0],strokeOpacity:.25,blur:5,lineJoin:'round',lineCap:'round',filter:['==',['get','k'],'mis']}));
    add(new atlas.layer.LineLayer(this.ds,'pz-mis',{strokeColor:['get','col'],strokeWidth:['case',['get','hl'],4.5,1.6],strokeOpacity:['case',['get','hl'],.95,.28],lineJoin:'round',lineCap:'round',filter:['==',['get','k'],'mis']}));
    M.layers.add(new atlas.layer.BubbleLayer(this.dsV,'pz-vans',{radius:7,color:['get','col'],strokeColor:'#06141a',strokeWidth:2,pitchAlignment:'map'}));
    M.layers.add(new atlas.layer.SymbolLayer(this.dsV,'pz-vans-t',{iconOptions:{image:'none'},textOptions:{textField:['get','id'],size:10,offset:[0,1.4],color:'#ffffff',haloColor:'#06141a',haloWidth:2,optional:true}}));
  },
  html(ll,html){const el=document.createElement('div');el.innerHTML=html;const m=new atlas.HtmlMarker({position:ll,htmlContent:el.firstElementChild,anchor:'center'});this.map().markers.add(m);this.mk.push(m);return m},
  apply(s){
    const M=this.map();if(!M||!this.ds)return;this.ds.clear();this.dsV.clear();this.mk.forEach(m=>M.markers.remove(m));this.mk=[];clearInterval(this.revT);
    if(s.snow){const c=circle(SNOW_LL,70);this.ds.add(new atlas.data.Feature(new atlas.data.Polygon([c]),{k:'snow'}));this.ds.add(new atlas.data.Feature(new atlas.data.LineString(c),{k:'snowln'}));
      this.html([4.55,46.5],`<div class="pz-fxl snow">${ic('snow',12)} neige et verglas</div>`)}
    if(s.lea&&LEA_LINE.length>1)this.ds.add(new atlas.data.Feature(new atlas.data.LineString(LEA_LINE),{k:'lea'}));
    if(s.corr){const cs=corridorPairs();cs.forEach(c=>this.ds.add(new atlas.data.Feature(new atlas.data.LineString(c.geom),{k:'corr',p:c.p,rank:c.rank})));
      this.rev=RM?99:0;const step=()=>{['pz-corr','pz-corr-glow'].forEach(id=>{const l=M.layers.getLayerById(id);l&&l.setOptions({filter:['all',['==',['get','k'],'corr'],['<',['get','rank'],this.rev]]})})};step();
      if(!RM)this.revT=setInterval(()=>{this.rev++;step();if(this.rev>cs.length)clearInterval(this.revT)},260)}
    if(s.plan){const hl=m=>s.focus?s.focus.includes(m.vehicle_id):!!m.changed_from_previous;((s.plan.missions)||[]).forEach(m=>{if(m.geom&&m.geom.length>1)this.ds.add(new atlas.data.Feature(new atlas.data.LineString(s.draw?m.geom.slice(0,2):m.geom),{k:'mis',col:hl(m)?(s.focusCol||kind(m.kind)[1]):kind(m.kind)[1],chg:!!m.changed_from_previous,hl:hl(m),vid:m.vehicle_id}))});
      if(s.draw&&!RM){const full=Object.fromEntries(((s.plan.missions)||[]).map(m=>[m.vehicle_id,m.geom]));let st=0;clearInterval(this.drawT);this.drawT=setInterval(()=>{st++;const u=st/28;this.ds.getShapes().forEach(sh=>{const p=sh.getProperties();if(p.k!=='mis')return;const g=full[p.vid]||[];const n=Math.max(2,Math.ceil(g.length*Math.min(1,u)));sh.setCoordinates(g.slice(0,n))});if(u>=1)clearInterval(this.drawT)},45)}}
    if(s.relays)Object.entries(GEO.relays||{}).forEach(([k,ll])=>this.html(ll,`<div class="pz-relaym"><i class="r"></i><i class="r b"></i><i class="c"></i><b>relais</b></div>`));
    if(s.pin)this.html(s.pin.ll,`<div class="pz-pin"><span class="c">${ic('box',13)}</span><b>${esc(s.pin.label)}</b></div>`);
    (s.pins||[]).forEach(p=>{const m=this.html(p.ll,`<div class="pz-accb ${p.cls||''}"><i></i>${esc(p.label)}</div>`);m.setOptions({anchor:p.dx<0?'bottom-right':'bottom-left',pixelOffset:[p.dx<0?-10:10,-10]})});
    if(s.fly){const f=FLY[s.fly]||s.fly;const tw=document.body.classList.contains('pz-tower');const pad=tw?{top:90,bottom:50,left:50,right:document.body.classList.contains('pz-qcol')?100:490}:{top:150,bottom:120,left:330,right:document.body.classList.contains('dr')?480:80};
      try{M.setCamera({bounds:f.b,padding:pad,type:'fly',duration:RM?0:1600})}catch(e){M.setCamera({center:f.c,zoom:f.z,type:'fly',duration:1600})}}
  },
  movePin(ll){const m=this.mk.find(x=>x.getElement&&x.getElement().classList.contains('pz-pin')&&x.getElement().querySelector('.c'));m&&m.setOptions({position:ll})},
  frame(now){if(!this.dsV||!MAPX.vans.length)return;if(now-(this._l||0)<60)return;this._l=now;this.dsV.clear();this.dsV.add(MAPX.vans.map(t=>new atlas.data.Feature(new atlas.data.Point(vanPos(t,now)),{id:t.id,col:kind(t.kind)[1]})))}
};
/* ---------- SVG intégré ---------- */
const K=100,COSL=Math.cos(46.6*Math.PI/180);
const X=lon=>(lon+5.4)*K*COSL,Y=lat=>(51.4-lat)*K;
const pt=ll=>[X(ll[0]),Y(ll[1])];
const path=g=>g.map((ll,i)=>(i?'L':'M')+X(ll[0]).toFixed(1)+' '+Y(ll[1]).toFixed(1)).join('');
const SV={el:null,svg:null,vb:[0,0,1040,1020],anim:0,
  setup(reason){
    const host=$('#mapEl');if(!host)return;$('#mapmsg')&&($('#mapmsg').style.display='none');
    const land=path(GEO.france||[])+'Z',corse=path(GEO.corse||[])+'Z';
    let grat='';for(let lon=-4;lon<=9;lon+=2)grat+=`<path class="grat" d="M${X(lon)} ${Y(51.5)}V${Y(41)}"/>`;for(let lat=42;lat<=51;lat++)grat+=`<path class="grat" d="M${X(-5.5)} ${Y(lat)}H${X(10)}"/>`;
    const tours=(R.FLEET||[]).map(t=>`<path class="tour" d="${path(t.tour.pts.filter((_,i)=>i%6===0))}"/>`).join('');
    const deps=Object.entries(DEP).map(([k,ll])=>{const[x,y]=pt(ll),nm={PAR:'Paris',ISY:'Issy',TRS:'Tours',BOU:'Bourges',LYO:'Lyon',MRS:'Marseille'}[k];const dx=k==='ISY'?-1:1;return `<g class="dep ${k==='ISY'?'z2':''}" transform="translate(${x} ${y})"><rect x="-6" y="-6" width="12" height="12" rx="3" style="transform:scale(var(--u))"/><text x="${dx*12}" y="4" text-anchor="${dx<0?'end':'start'}" style="font-size:calc(var(--u) * 15px)">${nm}</text></g>`}).join('');
    host.innerHTML=`<div id="pz-svgmap"><svg viewBox="${this.vb.join(' ')}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Carte de France intégrée : dépôts, corridors, camionnettes et relais">
    <defs><radialGradient id="pzSnowG"><stop offset="0" stop-color="#bae6fd" stop-opacity=".38"/><stop offset="1" stop-color="#bae6fd" stop-opacity="0"/></radialGradient><filter id="pzGlow"><feGaussianBlur stdDeviation="4"/></filter></defs>
    <g>${grat}</g><path class="land" d="${land}"/><path class="land" d="${corse}"/><g>${tours}</g>
    <g id="sv-snow"></g><g id="sv-lea"></g><g id="sv-corr"></g><g id="sv-mis"></g><g>${deps}</g><g id="sv-relay"></g><g id="sv-trk"></g><g id="sv-vans"></g><g id="sv-pin"></g></svg>
    <div class="glass pz-fbk">${ic('eye',13)} Carte intégrée (plan B) · ${reason==='key'?'aucune clé Azure Maps':reason==='auth'?'clé Azure Maps refusée':'Azure Maps injoignable'} <button class="btn sm" id="pz-key">Saisir une clé</button></div></div>`;
    this.el=$('#pz-svgmap');this.svg=$('svg',this.el);this.setU();
    $('#pz-key').onclick=()=>{if(R.askKey){$('#mapmsg').style.display='grid';R.askKey()}};
    window.addEventListener('resize',()=>this.setU());
  },
  setU(){if(!this.svg)return;const r=this.svg.getBoundingClientRect(),s=Math.max(this.vb[2]/Math.max(r.width,1),this.vb[3]/Math.max(r.height,1));this.svg.style.setProperty('--u',s.toFixed(3));this.svg.classList.toggle('zoomed',this.vb[2]<420)},
  fit(b){
    const r=this.svg.getBoundingClientRect();const tw=document.body.classList.contains('pz-tower');const padR=tw?(document.body.classList.contains('pz-qcol')?90:470):document.body.classList.contains('dr')?470:40,padL=tw?40:320;
    const x0=X(b[0]),x1=X(b[2]),y0=Y(b[3]),y1=Y(b[1]);const vw=Math.max(r.width-padR-padL,200),vh=Math.max(r.height-260,200);
    const s=Math.max((x1-x0)/vw,(y1-y0)/vh);const W=r.width*s,H=r.height*s;const cx=(x0+x1)/2,cy=(y0+y1)/2;
    const left=cx-(padL+vw/2)*s,topY=cy-((tw?80:130)+vh/2)*s;return [left,topY,W,H];
  },
  flyTo(b){
    const to=this.fit(b),from=this.vb.slice(),t0=performance.now(),D=1400;cancelAnimationFrame(this.anim);
    if(RM){this.vb=to;this.svg.setAttribute('viewBox',to.map(v=>v.toFixed(2)).join(' '));this.setU();return}
    const st=now=>{const u=clamp((now-t0)/D,0,1),e=u<.5?4*u*u*u:1-Math.pow(-2*u+2,3)/2;this.vb=from.map((v,i)=>lerp(v,to[i],e));this.svg.setAttribute('viewBox',this.vb.map(v=>v.toFixed(2)).join(' '));this.setU();if(u<1)this.anim=requestAnimationFrame(st)};
    this.anim=requestAnimationFrame(st);
  },
  apply(s){
    if(!this.svg)return;const g=id=>$('#'+id,this.svg);
    g('sv-snow').innerHTML=s.snow?(()=>{const[x,y]=pt(SNOW_LL);return `<circle cx="${x}" cy="${y}" r="78" fill="url(#pzSnowG)"/><circle cx="${x}" cy="${y}" r="70" fill="none" stroke="#bae6fd" stroke-opacity=".55" stroke-dasharray="4 4" style="vector-effect:non-scaling-stroke"/><text class="lbl" x="${x+40}" y="${y+92}" text-anchor="middle" fill="#bae6fd" style="font-size:calc(var(--u) * 12px)">neige et verglas</text>`})():'';
    g('sv-lea').innerHTML=s.lea&&LEA_LINE.length>1?`<path d="${path(LEA_LINE)}" fill="none" stroke="#d7f36a" stroke-width="5" stroke-linejoin="round" style="vector-effect:non-scaling-stroke" opacity=".9"/>`:'';
    if(s.corr){const cs=corridorPairs();g('sv-corr').innerHTML=cs.map(c=>`<path class="pz-corr-glow" data-r="${c.rank}" d="${path(c.geom)}" stroke="${heatCol(c.p)}" stroke-width="${10+14*c.p}"/><path class="pz-corr" data-r="${c.rank}" d="${path(c.geom)}" stroke="${heatCol(c.p)}" stroke-width="${2+6*c.p}"><title>${esc(c.label)} · p = ${pr(c.p)}</title></path>`).join('');
      cs.forEach(c=>later(()=>$$(`[data-r="${c.rank}"]`,this.svg).forEach(e=>e.classList.add('on')),RM?0:120+c.rank*260))}else g('sv-corr').innerHTML='';
    {const hl=m=>s.focus?s.focus.includes(m.vehicle_id):!!m.changed_from_previous;g('sv-mis').innerHTML=s.plan?((s.plan.missions)||[]).filter(m=>m.geom&&m.geom.length>1).map(m=>`<path class="pz-mission ${hl(m)?'hl':''} ${s.draw&&!RM?'pz-draw':''}" d="${path(m.geom)}" stroke="${hl(m)?(s.focusCol||kind(m.kind)[1]):kind(m.kind)[1]}" stroke-opacity="${hl(m)?.95:.3}" stroke-width="${hl(m)?4:1.6}"/>`).join(''):''}
    g('sv-relay').innerHTML=s.relays?Object.entries(GEO.relays||{}).map(([k,ll])=>{const[x,y]=pt(ll);return `<g class="pz-relay" transform="translate(${x} ${y})"><circle class="r" r="7" style="r:calc(var(--u) * 7px)"/><circle class="r b" r="7" style="r:calc(var(--u) * 7px)"/><circle class="c" r="7" style="r:calc(var(--u) * 7px)"/><text class="lbl" y="20" text-anchor="middle" fill="#c4b5fd" style="font-size:calc(var(--u) * 11px);transform:translateY(calc(var(--u) * 8px))">relais</text></g>`}).join(''):'';
    this.drawPin(s.pin);this.drawPins(s.pins||[]);
    if(s.fly){const f=FLY[s.fly]||s.fly;this.flyTo(f.b)}
  },
  drawPin(pin){const g=$('#sv-pin',this.svg);if(!g)return;if(!pin){g.innerHTML='';return}const[x,y]=pt(pin.ll),ring=pin.ring||0;
    g.innerHTML=`<g transform="translate(${x} ${y})">${ring?`<circle r="${10+ring*26}" fill="rgba(251,191,36,.12)" stroke="#fbbf24" stroke-dasharray="3 3" style="vector-effect:non-scaling-stroke;r:calc(var(--u) * ${10+ring*26}px);transition:r .8s"/>`:''}<rect x="-9" y="-9" width="18" height="18" rx="5" fill="#d7f36a" stroke="#06141a" stroke-width="2" style="transform:scale(var(--u));filter:drop-shadow(0 0 6px #d7f36a)"/><text class="lbl" y="26" text-anchor="middle" style="font-size:calc(var(--u) * 13px);transform:translateY(calc(var(--u) * 6px))">${esc(pin.label)}</text></g>`},
  drawPins(ps){let g=$('#sv-pins',this.svg);if(!g){g=document.createElementNS(this.svg.namespaceURI,'g');g.id='sv-pins';this.svg.appendChild(g)}g.innerHTML=ps.map(p=>{const[x,y]=pt(p.ll),dx=p.dx<0?-1:1;return `<g transform="translate(${x} ${y})" class="pz-accpin ${p.cls||''}"><circle r="6" style="r:calc(var(--u) * 6px)"/><g style="transform:scale(var(--u))"><line x1="0" y1="0" x2="${dx*16}" y2="-16" class="ld"/><rect x="${dx<0?-16-(p.label.length*6.4+16):16}" y="-28" width="${p.label.length*6.4+16}" height="20" rx="10"/><text x="${dx<0?-24:24}" y="-14" text-anchor="${dx<0?'end':'start'}">${esc(p.label)}</text></g></g>`}).join('')},
  frame(now){
    if(!this.svg)return;if(now-(this._l||0)<50)return;this._l=now;
    const tk=$('#sv-trk',this.svg);tk.innerHTML=(R.FLEET||[]).map(t=>{const[x,y]=pt(t.pos.ll);return `<circle class="trk ${t.status}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="4" style="r:calc(var(--u) * 4.5px)"/>`}).join('');
    $('#sv-vans',this.svg).innerHTML=MAPX.vans.map(t=>{const[x,y]=pt(vanPos(t,now));return `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><rect x="-8" y="-5" width="16" height="10" rx="2.5" fill="${kind(t.kind)[1]}" stroke="#06141a" stroke-width="1.5" style="transform:scale(var(--u))"/>${t.chg?`<text class="lbl" y="-9" text-anchor="middle" style="font-size:calc(var(--u) * 10px);transform:translateY(calc(var(--u) * -2px))">${esc(t.id)}</text>`:''}</g>`}).join('');
  }
};
function mapLoop(now){MAPX.frame(now);requestAnimationFrame(mapLoop)}
requestAnimationFrame(mapLoop);
window.PZ={fallback:r=>MAPX.useSvg(r)};
