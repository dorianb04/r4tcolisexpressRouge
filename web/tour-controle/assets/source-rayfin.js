/* R4T · source de données « Rayfin » (Fabric Apps) : coquille à compléter par l'agent Rayfin
 * (branche feat/tour-rayfin, apps/tour-controle/). Même contrat que source-locale.js.
 * Les fonctions Rayfin lisent les tables Fabric r4t_tour_* ; l'identité vient de la connexion
 * Fabric (SSO Entra) et les rôles des personas : Tour de contrôle, Superviseur de dépôt,
 * Support, Quai, Direction. Activation : window.R4T_CONFIG = {source: 'rayfin'}.
 * En cas d'échec, repli sur la source locale (instantané), jamais sur une identité inventée. */
(()=>{
  const cfg=window.R4T_CONFIG||{};
  // À COMPLÉTER : brancher l'appel de fonction du SDK Rayfin (nom des fonctions à confirmer).
  async function appeler(nom,args){
    const sdk=window.rayfin||window.Rayfin;
    if(!sdk||!sdk.functions||typeof sdk.functions.invoke!=='function')throw new Error('SDK Rayfin absent');
    return sdk.functions.invoke(nom,args||{});
  }
  window.R4T_SOURCE_RAYFIN={
    nom:'rayfin',
    async etat(){const r=await appeler('r4t_tour_etat');return Object.assign({mode:'direct'},r)},
    async imprevu(texte){return appeler('r4t_tour_imprevu',{texte})},
    async repondre(questionId,reponse){return appeler('r4t_tour_repondre',{question_id:questionId,reponse})},
    async positions(){const r=await appeler('r4t_tour_positions');return Object.assign({mode:'direct'},r)},
    async capacites(){const r=await appeler('r4t_tour_capacites');return Object.assign({simule:false},r)}
  };
  if(cfg.source==='rayfin'){
    const rf=window.R4T_SOURCE_RAYFIN,loc=window.R4T_SOURCE_LOCALE;
    window.R4T_SOURCE={
      nom:'rayfin',
      etat:()=>rf.etat().catch(e=>loc?loc.etat().then(s=>Object.assign(s,{erreur:'Rayfin : '+(e.message||e)})):Promise.reject(e)),
      imprevu:t=>rf.imprevu(t),
      repondre:(q,r)=>rf.repondre(q,r),
      positions:()=>rf.positions().catch(e=>({mode:'instantane',positions:[],erreur:'Rayfin : '+(e.message||e)})),
      capacites:()=>rf.capacites().catch(()=>({sujet:null,nom:'Non connecté',roles:[],actions:[],simule:false,erreur:'identité Fabric indisponible'}))
    };
  }
})();
