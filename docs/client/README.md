# Copies datées des documents du client

Ce dossier conserve, **à l'identique**, les documents contractuels du client Box Radar
(exigence FAB-005). Ce sont les sources du moteur de règles contractuelles
(`src/r4t_rules/`, voir [`docs/moteur-regles.md`](../moteur-regles.md)).

La marque actuelle est **Box Radar**. Les copies datées conservent le nom publié
à leur date de récupération ; leur contenu et leurs empreintes ne sont pas
réécrits lors d'un changement de marque.

| Fichier | Document | Version | Établi le | Récupéré le | SHA-256 |
|---|---|---|---|---|---|
| `2026-11-26-accord-niveau-de-service-v1.0.md` | Accord de niveau de service (SLA) : délais de livraison des colis | 1.0 | 26/11/2026 | 16/12/2026 | `9a48746ebe6189e8c7d5a038c949b0fdfbf6b6bfbbc3c89da450e226edd08fdc` |
| `2026-11-26-conditions-indemnisation-v1.1.md` | Conditions d'indemnisation en cas de dépassement des délais de livraison | 1.1 | 26/11/2026 | 16/12/2026 | `0861f83b47e42a8986fbdac68c1fe395eae3d7cdc9ecc7dc4125f07abb1af294` |

## Provenance

Les deux documents ont été récupérés le 16/12/2026 sur le site du client, puis copiés octet pour
octet, fins de ligne CRLF comprises. Le fichier `.gitattributes` de ce dossier désactive toute
conversion des fins de ligne par Git : l'empreinte reste la même sous Windows et sur la CI Linux.

## Règles

1. **Ne jamais modifier une copie datée**, même pour corriger une coquille : elle prouve ce que le
   client a publié, y compris ses imperfections (par exemple l'absence d'article 8 dans le SLA).
2. **Une nouvelle version donne un nouveau fichier daté**, nommé
   `AAAA-MM-JJ-<document>-v<version>.md` d'après la date d'établissement du document, ajouté à côté
   de l'ancien et jamais à sa place.
3. Une nouvelle version entraîne une nouvelle politique (`src/r4t_rules/policy-vN.json`) qui
   référence le nouveau fichier et son SHA-256, une entrée au journal des décisions, la mise à jour
   de la spécification, puis le rejeu de tous les tests (FAB-004).

## Contrôle des empreintes

Le test `tests/unit/test_rules_policy.py::test_dated_client_copies_match_the_policy_hashes`
compare l'empreinte SHA-256 de chaque copie à celle déclarée dans
`src/r4t_rules/policy-v1.json` (`source.documents[].sha256`) : toute modification d'une copie fait
échouer la CI.

Pour comparer un document fraîchement téléchargé sur le site du client :

```powershell
Get-FileHash .\docs\client\*.md -Algorithm SHA256
```

```bash
sha256sum docs/client/*.md
```

Une empreinte différente signale une nouvelle version : appliquer la règle 2. Si seules les fins de
ligne diffèrent (CRLF ou LF), le contenu est inchangé : le noter au journal, sans nouvelle version.
