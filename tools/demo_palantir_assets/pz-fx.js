/* ===== Palantir des colis · effets de carte liés à la décision active ===== */
const PZFX={mk:[],timers:[],
  clear(){this.timers.forEach(clearInterval);this.timers=[];const M=AZ.map&&AZ.map();this.mk.forEach(m=>{try{M.markers.remove(m)}catch(e){}});this.mk=[];if(M){['pz-unc'].forEach(id=>{const l=M.layers.getLayerById(id);if(l)try{M.layers.remove(l)}catch(e){}});if(this.ds){try{M.sources.remove(this.ds)}catch(e){}this.ds=null}}const g=SV.svg&&$('#sv-fx',SV.svg);if(g)g.innerHTML=''},
  apply(s,mode){
    this.clear();if(!mode)return;
    const unc=s.unc?corridorPairs().find(c=>{const[a,b]=s.unc.name.split('>');return c.label.includes(a)&&c.label.includes(b)}):null;
    if(mode==='azure')this.az(s,unc);else this.sv(s,unc);
  },
  az(s,unc){
    const M=AZ.map();if(!M)return;
    const add=(ll,html,anchor='center',off=[0,0])=>{const el=document.createElement('div');el.innerHTML=html;const m=new atlas.HtmlMarker({position:ll,htmlContent:el.firstElementChild,anchor,pixelOffset:off});M.markers.add(m);this.mk.push(m);return m};
    if(s.pulse&&!RM){let k=0;this.timers.push(setInterval(()=>{k++;const l=M.layers.getLayerById('pz-corr-glow');l&&l.setOptions({strokeOpacity:.14+.22*(1+Math.sin(k/3))/2})},90))}
    if(unc&&unc.geom){this.ds=new atlas.source.DataSource();M.sources.add(this.ds);this.ds.add(new atlas.data.Feature(new atlas.data.LineString(unc.geom)));const ly=new atlas.layer.LineLayer(this.ds,'pz-unc',{strokeColor:'#fde68a',strokeWidth:3,strokeDashArray:[2,2],lineCap:'round'});M.layers.add(ly);
      if(!RM){let on=true;this.timers.push(setInterval(()=>{on=!on;ly.setOptions({strokeOpacity:on?1:.25})},520))}
      const mid=unc.geom[Math.floor(unc.geom.length/2)];add(mid,`<div class="pz-fxl unc">${ic('q',12)} incertain ${pr(s.unc.p)}</div>`,'left',[14,0])}
    (s.badges||[]).forEach(b=>add(b.ll,`<div class="pz-fxl ${b.cls||''}">${b.html}</div>`,b.anchor||'bottom',b.off||[0,-14]));
    if(s.held)add(s.held.ll,`<div class="pz-held">${'<i></i>'.repeat(Math.min(12,s.held.count||0))}<b>${esc(s.held.label)}</b></div>`,'top',[0,14]);
    if(s.halo)add(s.halo.ll,`<div class="pz-halo ${s.halo.ok?'ok':''}"><i></i><i></i><b>${esc(s.halo.label||'')}</b></div>`);
  },
  sv(s,unc){
    if(!SV.svg)return;let g=$('#sv-fx',SV.svg);if(!g){g=document.createElementNS(SV.svg.namespaceURI,'g');g.id='sv-fx';SV.svg.appendChild(g)}
    SV.svg.classList.toggle('pz-pulse',!!s.pulse);
    let h='';
    if(unc&&unc.geom){const mid=pt(unc.geom[Math.floor(unc.geom.length/2)]);h+=`<path class="pz-unc" d="${path(unc.geom)}"/><g transform="translate(${mid[0]} ${mid[1]})"><g style="transform:scale(var(--u))"><rect x="12" y="-11" width="104" height="22" rx="11" class="pz-fxr unc"/><text x="64" y="4" text-anchor="middle" class="pz-fxt unc">incertain ${pr(s.unc.p)}</text></g></g>`}
    (s.badges||[]).forEach(b=>{const[x,y]=pt(b.ll),txt=String(b.text||'');h+=`<g transform="translate(${x} ${y})"><g style="transform:scale(var(--u))"><rect x="${-(txt.length*3.6+12)}" y="-40" width="${txt.length*7.2+24}" height="24" rx="12" class="pz-fxr ${b.cls||''}"/><text x="0" y="-24" text-anchor="middle" class="pz-fxt">${esc(txt)}</text></g></g>`});
    if(s.held){const[x,y]=pt(s.held.ll);let dots='';for(let i=0;i<Math.min(12,s.held.count||0);i++)dots+=`<circle cx="${(i%6)*9-22}" cy="${22+Math.floor(i/6)*9}" r="3.2" class="pz-heldd" style="animation-delay:${i*90}ms"/>`;h+=`<g transform="translate(${x} ${y})"><g style="transform:scale(var(--u))">${dots}<text x="0" y="${48}" text-anchor="middle" class="pz-fxt">${esc(s.held.label)}</text></g></g>`}
    if(s.halo){const[x,y]=pt(s.halo.ll);h+=`<g transform="translate(${x} ${y})"><g style="transform:scale(var(--u))"><circle r="${s.halo.ok?14:40}" class="pz-haloc ${s.halo.ok?'ok':''}"/><circle r="6" class="pz-halod ${s.halo.ok?'ok':''}"/><text y="${s.halo.ok?-22:-48}" text-anchor="middle" class="pz-fxt">${esc(s.halo.label||'')}</text></g></g>`}
    g.innerHTML=h;
  },
  ripple(ll,cls='ok'){
    if(!ll)return;
    if(MAPX.mode==='azure'){const M=AZ.map();if(!M)return;const el=document.createElement('div');el.innerHTML=`<div class="pz-ripple ${cls}"><i></i><i></i><i></i></div>`;const m=new atlas.HtmlMarker({position:ll,htmlContent:el.firstElementChild,anchor:'center'});M.markers.add(m);setTimeout(()=>{try{M.markers.remove(m)}catch(e){}},2600)}
    else if(SV.svg){const[x,y]=pt(ll);const g=document.createElementNS(SV.svg.namespaceURI,'g');g.setAttribute('transform',`translate(${x} ${y})`);g.innerHTML=`<g style="transform:scale(var(--u))"><circle r="10" class="pz-rip ${cls}"/><circle r="10" class="pz-rip ${cls} b"/></g>`;SV.svg.appendChild(g);setTimeout(()=>g.remove(),2600)}
  }
};
window.PZFX=PZFX;
