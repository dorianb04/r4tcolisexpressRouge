/* R4T · source de données « Rayfin » (Fabric Apps), branchée par apps/tour-controle (feat/tour-rayfin).
 * Même contrat que source-locale.js. Le pont r4t.config.js (bundle Rayfin) fournit R4T_RAYFIN_BRIDGE :
 * identité SSO Fabric (Entra), lectures par le connecteur natif fabric-sqldatabase (R4TColisExpress),
 * écritures uniquement par les fonctions gouvernées (rôle vérifié côté serveur, audit r4t_tour_answer).
 * En cas d'échec, repli sur la source locale (instantané) signalé, jamais sur une identité inventée. */
(()=>{
  const cfg=window.R4T_CONFIG||{};
  const br=()=>{const b=window.R4T_RAYFIN_BRIDGE;if(!b)throw new Error('pont Rayfin absent');return b};
  const msg=e=>String((e&&e.message)||e);
  const action=(b,id,rep)=>{
    if(id==='plan')return rep==='refuser'?b.refuserPlan('plan','Refusé depuis la file des décisions'):b.validerPlan('plan');
    if(id==='vb'&&rep==='valider')return b.validerEnlevement('vb');
    if(id==='vb')return b.repondreQuestion('enlevement:vb',rep);
    return b.repondreQuestion(id,rep);
  };
  window.R4T_SOURCE_RAYFIN={
    nom:'rayfin',
    async etat(){return Object.assign({mode:'direct'},await br().etat())},
    async imprevu(texte){return br().imprevu(texte)},
    async repondre(questionId,reponse){const r=await action(br(),String(questionId),String(reponse));return Object.assign({mode:'direct'},r)},
    async positions(){return br().positions()},
    async capacites(){return Object.assign({simule:false},await br().capacites())}
  };
  if(cfg.source==='rayfin'){
    const rf=window.R4T_SOURCE_RAYFIN,loc=window.R4T_SOURCE_LOCALE;
    window.R4T_SOURCE={
      nom:'rayfin',
      etat:()=>rf.etat().catch(e=>loc?loc.etat().then(s=>Object.assign(s,{erreur:'Rayfin : '+msg(e)})):Promise.reject(e)),
      imprevu:t=>rf.imprevu(t),
      repondre:(q,r)=>rf.repondre(q,r).catch(e=>{console.warn('[R4T]',msg(e));return {ok:false,mode:'direct',erreur:msg(e)}}),
      positions:()=>rf.positions().catch(e=>({mode:'instantane',positions:[],erreur:'Rayfin : '+msg(e)})),
      capacites:()=>rf.capacites().catch(e=>({sujet:null,nom:'Non connecté',roles:[],actions:[],simule:false,erreur:'identité Fabric indisponible : '+msg(e)}))
    };
  }
})();
