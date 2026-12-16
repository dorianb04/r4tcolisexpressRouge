# Registre des paramètres Box Radar — Fabric Apps

Application interne Fabric SSO ; base propre, versions immuables, activation optimiste et audit.
Il ne s’agit pas d’une Power Apps Code App. Aucun connecteur vers la base des colis.

Exploitation, identifiants déployés et limites réelles : [registre-parametres.md](../../docs/registre-parametres.md).

Node.js 24 LTS :

```powershell
npm ci
npm --prefix rayfin/functions ci
npm test
npm run build
npm run lint
```

Les contrats `types.ts` sont générés par `npx rayfin functions init` (sans `--force`),
puis versionnés ; les secrets, jetons, environnements et métadonnées locales ne le sont pas.
Les tests SQLite vérifient les invariants d’écriture, pas la disponibilité SQL Fabric.
