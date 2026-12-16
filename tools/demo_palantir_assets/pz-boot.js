/* R4T · démarrage : lit la source (R4T_SOURCE), fusionne avec l'instantané embarqué, puis lance la couche. */
(()=>{
  const el=document.getElementById('palantir-data');
  const BASE=window.PZ_SNAPSHOT||(el?JSON.parse(el.textContent):{});
  const src=window.R4T_SOURCE;
  const delai=(p,ms)=>Promise.race([p,new Promise((_,ko)=>setTimeout(()=>ko(new Error('délai dépassé')),ms))]);
  const pick=(arr,fn)=>(Array.isArray(arr)?arr:[]).find(fn);
  function vue(st){
    if(!st)return {};const o={};
    if(st.plans){const p=st.plans;o.plans={avant:p.avant||null,oui:p.si_oui||p.oui||null,non:p.si_non||p.non||null}}
    if(st.croyances){const c=Array.isArray(st.croyances)?st.croyances:[st.croyances.zara,st.croyances.silence];const z=pick(c,x=>x&&String(x.parcel_id)==='360');o.croyances={zara:z||c[0]||null,silence:pick(c,x=>x&&x!==z)||c[1]||null}}
    if(st.impact)o.impact=st.impact;
    if(st.comptes)o.comptes=st.comptes;
    return o;
  }
  function start(st,cap){
    const v=vue(st&&st.mode==='direct'?st:null);
    const P=Object.assign({},BASE,v);
    P.plans=Object.assign({},BASE.plans,Object.fromEntries(Object.entries(v.plans||{}).filter(([,x])=>x)));
    P.croyances=Object.assign({},BASE.croyances,Object.fromEntries(Object.entries(v.croyances||{}).filter(([,x])=>x)));
    P.mode={mode:st&&st.mode==='direct'?'direct':'instantane',as_of:(st&&st.as_of)||BASE.as_of||null,source:src?src.nom:'aucune',erreur:st&&st.erreur||null};
    P.capacites=cap||{sujet:null,nom:'Non connecté',roles:[],actions:[],simule:true,libelle:'aucune source d\'identité'};
    window.__PZ_P=P;
    if(window.__PZ_MAIN)window.__PZ_MAIN();
  }
  if(!src){start(null,null);return}
  Promise.all([delai(src.etat(),9000).catch(e=>({mode:'instantane',erreur:String(e.message||e)})),delai(src.capacites?src.capacites():Promise.resolve(null),5000).catch(()=>null)]).then(([st,cap])=>start(st,cap));
})();
