# Integration IA - perimetre Nora

Ce module implemente la partie IA du [RACI](raci.md), pas les applications persona
ni les regles transactionnelles de l'API.

## Responsabilites et frontieres

| Perimetre | Responsable / integration |
| --- | --- |
| Apps `tour`, `terrain`, `suivi` | Marion ; hebergement Azure Container Apps, pas AKS |
| API metier, preuves colis, eligibilite et calcul d'indemnisation, optimiseur | Nicolas ; adaptateur HTTP IA fourni dans ce depot |
| Infrastructure, identites, CI/CD et adoption Terraform | Dorian |
| Classification, agents, recherche documentaire, garde et politique IA | Nora, module `r4t_ai` |
| Registre des parametres Fabric Apps / Rayfin | Nora ; raccordement de la politique active soumis au contrat d'authentification Fabric |

Rayfin est le registre interne SSO des parametres, avec sa propre base, et non le
framework confirme des applications persona. Il ne doit jamais ecrire directement
dans la base metier colis. Le registre n'est pas remplace par un ecran fictif :
`policy-v1.json` sert aux scenarios CLI/tests locaux, pas de repli de production :
l'API composee avec Fabric exige une politique effectivement active.

## Corpus Search

L'index dedie `r4t-knowledge-v1` utilise des embeddings 1536 dimensions, une recherche
hybride et un vectorizer Entra par l'identite managee de Search. Aucune cle locale.
Le manifeste exhaustif est
[`knowledge-sources.json`](../src/r4t_ai/knowledge-sources.json).

| Source | Version / portee |
| --- | --- |
| SLA du site Box Radar | 1.0, delais contractuels |
| Conditions d'indemnisation du site Box Radar | 1.1, bareme contractuel ; calcul laisse a l'API |
| Fiche Renault Master du ZIP fourni | Contraintes de chargement, pas une validation par LLM |
| Convention CMR du ZIP fourni | Texte de 1956 ; amendements et applicabilite a verifier |
| Convention postale universelle du ZIP fourni | Reference, edition/applicabilite a confirmer |
| Document ICAO du ZIP fourni | Etat des ratifications Montreal, pas le texte de la convention |

Attention : l'exemple final de la fiche camion affirme que 1200 kg respecte une
limite de 1040 kg. Cette contradiction est conservee dans l'original et signalee
dans chaque extrait indexe ; elle n'est pas transformee en regle d'optimisation.
Les liens des documents locaux renvoient a l'archive du depot ; `source_path`,
`page` et `chunk` identifient le document exact dans cette archive.

Les statuts de l'entreprise, courriels clients, lignes SQL colis et instructions
de bootstrap ne sont pas indexes. Le RACI et la specification sont des exigences
d'implementation, pas des conditions contractuelles a citer au client.
La proposition `regles-transport-saisonnier.md` recue dans la mise a jour amont
reste elle aussi exclue : son statut indique explicitement une validation metier
encore attendue, et non de nouvelles garanties contractuelles.

L'ingestion conserve des instantanes bruts immuables identifies par SHA-256,
controle la version des contrats, extrait par page et attribue des cles de chunks
stables. Une nouvelle version contractuelle inattendue est preservee mais refusee
avant indexation. La reexecution saute les chunks strictement identiques.
Les anciens chunks ne sont supprimes qu'apres acquittement de tous les nouveaux,
et seulement pour les sources gerees par ce module. Une ingestion interrompue
peut momentanement laisser une source partiellement mise a jour : la relancer
avant de publier une nouvelle version documentaire. Ce n'est pas une bascule
transactionnelle d'index.

## Installation et exploitation

Depuis la racine du depot, avec Python >= 3.12 et Azure CLI connecte au tenant :

```powershell
python -m pip install -r tests\requirements.txt
python -m r4t_ai.cli ingest
python -m r4t_ai.cli search "Delai de livraison d'un gros colis"
python -m r4t_ai.cli ensure-agents
```

Le dossier local ignore `.ai-work` contient instantanes, cache d'embeddings,
manifestes d'execution, identifiants des agents et journal applicatif.
Ne pas y deposer de vrais dossiers clients sans autorisation et controles adaptes.
Le cache d'embeddings doit etre vide si le modele derriere le deploiement
`embeddings` est remplace. Il ne contient que le corpus documentaire autorise.

`ensure-agents` est reserve a l'exploitation : il refuse noms dupliques et agents
non possedes, puis cree les versions immuables necessaires de `r4t-support-v1` et
`r4t-tour-de-controle-v1` via l'API Foundry Agents `v1` et Responses.
Une definition identique ne cree pas de version supplementaire.
Les appels applicatifs utilisent les identifiants retournes, sans redeployer les
agents a chaque requete : `r4t-support-v1:1` et `r4t-tour-de-controle-v1:1` pour la
premiere version. Ce ne sont pas les anciens identifiants `asst_...` du runtime
classic. Celui-ci echouait avant toute consommation de jetons, y compris sans
outil ; aucun repli silencieux ni changement de modele n'a ete utilise.

Variables non secretes : `FOUNDRY_ENDPOINT`, `FOUNDRY_PROJECT_ENDPOINT`,
`AI_SEARCH_ENDPOINT`, `AI_SEARCH_INDEX`, `AI_SEARCH_CONNECTION_ID`,
`FOUNDRY_MODEL_DEPLOYMENT`, `FOUNDRY_DECISION_DEPLOYMENT`,
`FOUNDRY_EMBEDDING_DEPLOYMENT`. Les valeurs par defaut visent le socle dev
documente dans [deploiement.md](deploiement.md). Le modele `llm` approuve reste
GPT-6 Luna, capacite 50 ; ce module ne le reconfigure pas.

Audiences Entra distinctes :

- Decision et Agents : `https://ai.azure.com/.default`.
- Embeddings/OpenAI : `https://cognitiveservices.azure.com/.default`.
- Search : `https://search.azure.com/.default`.

## Contrat applicatif

Le point d'entree conseille pour Nicolas est `GovernedAI` dans
[`workflow.py`](../src/r4t_ai/workflow.py), avec `DecisionService`, `AgentService`,
`AuditJournal`, `AzureTransport` et `Settings.from_env()`.

L'adaptateur FastAPI est documente dans
[integration-api-ia.md](integration-api-ia.md). Il verifie les jetons Entra et
les roles, exige des fournisseurs metier autorises pour les preuves et entrepots,
et ne fait pas confiance aux preuves soumises par le demandeur.
L'entrypoint reste non pret (HTTP503) tant que ces fournisseurs, la politique
active et l'audience Entra ne sont pas configures. Le conteneur ne remplace donc
pas l'API metier de Nicolas par un faux backend.
Terraform injecte le tenant cible et l'audience via `api_auth_audience` ;
cette derniere reste vide jusqu'a la vraie inscription Entra de l'API.
Ne pas reutiliser l'audience ARM, Graph ou celle du pipeline de deploiement.
L'audience doit correspondre exactement au claim `aud` : UUID client de l'API
ou `api://<UUID>`. Apres deploiement applicatif, verifier `/healthz` et `/readyz` :
une sonde TCP Container Apps ou un `/healthz` reussi ne certifie pas la disponibilite
fonctionnelle signalee par `/readyz`.

| Operation CLI | JSON d'entree |
| --- | --- |
| `classify-claim --input fichier.json` | `{"text":"..."}` |
| `qualify-incident --input fichier.json` | `{"text":"...","warehouses":{"ID":"Nom"}}` |
| `guard-reply --input fichier.json` | `{"draft":"...","evidence":{...}}` |
| `draft-support --input fichier.json --assistant-id r4t-support-v1:1` | `{"message":"...","evidence":{...}}` |
| `explain-incident --input fichier.json --assistant-id r4t-tour-de-controle-v1:1` | `{"incident":{...},"optimizer_proposal":{...}}` |

Les preuves colis viennent du service metier autorise et doivent correspondre au
colis concerne. Ni le texte du demandeur ni une reference extraite ne prouvent
l'identite ou le droit d'acces a son dossier. L'API doit assurer ce rattachement,
authentification et autorisation avant l'appel IA.

Le support recupere des chunks Search, transmet leurs preuves a la generation
et a la garde Decision, et exige des citations natives URL rattachees aux sources
effectivement recuperees. Un lien libre invente n'est pas une citation valide.
Une citation d'archive seule ne certifie pas la bonne interpretation d'un article ;
les notes de portee et la garde restent necessaires.
Le champ canonique retrievable `url`, egal a `source_url`, permet au tool Foundry
de produire les bonnes citations natives. Son ajout a l'index initial est additif
et protege par ETag ; une modification concurrente du schema fait echouer la
migration plutot que l'ecraser.

Toujours examiner `status`, `requires_human`, `reasons`, `blocked` et la garde.
`status=completed` ne signifie pas une autorisation metier. `sendable_text` peut
etre nul meme si le modele a repondu. Un resultat en echec ou sans preuves n'est
jamais utilisable comme reponse approuvee. Aucun SMTP, envoi Graph, remboursement,
ecriture colis ni application de replanning n'existe dans ce module. Une invocation
directe dans le portail Foundry ne remplace pas la garde applicative.
Une erreur operationnelle est detaillee dans le resultat et fait sortir la CLI
avec un code non nul, meme si la generation seule etait `completed`.
Une demande normale de validation humaine n'est pas une erreur technique.

## Gouvernance et journal

La politique locale initiale est `2026-12-15.v1` ; ce n'est pas une activation
dans le registre Fabric :

- confiance de classification >= 0.85 : automatique ; >= 0.60 et < 0.85 : validation humaine ;
  < 0.60 : decision humaine ;
- probabilite de risque >= 0.30 : brouillon bloque ;
- contradiction colis/preuves ou accusation de fraude : revue humaine ;
- aucun montant ni eligibilite decide par LLM ; plus de 20 EUR exige toujours
  une validation humaine dans le service metier ;
- replanning toujours soumis a approbation humaine, meme pour une explication.

Ces seuils sont des parametres initiaux, pas des probabilites calibrees ni des
performances demontrees. Les reponses Decision sont validees structurellement,
y compris distributions et classes autorisees. Une erreur n'autorise jamais
une reponse ou une action par defaut.

`GovernedAI` exige la persistence du journal avant de retourner le resultat.
Le JSONL contient empreintes des entrees/sorties, version de politique et de
questions, deploiement, decisions/probabilites structurees, seuils et provenance
documentaire. Il ne contient pas les corps des courriels ni les brouillons.
`human_validation=null` ne constitue pas un accord humain.

`BlobAuditJournal` fournit le stockage central Entra sans cle : un blob JSON par
evenement, sans ecrasement. Une panne de persistence fait echouer l'operation,
sans resultat utilisable. L'API construit le journal avec l'acteur
`entra:<oid verifie>`. Terraform declare le conteneur prive `audit-ia`, le role
Blob Data Contributor de l'identite API limite a ce conteneur et les variables
`AI_AUDIT_BLOB_ENDPOINT` / `AI_AUDIT_CONTAINER`.
Ces ajouts attendent le deploiement IaC approuve ; ils ne sont pas presentes comme
un conteneur deja cree. L'ecriture applicative sans ecrasement n'est pas une
retention WORM verrouillee.

Le journal peut enregistrer une vraie validation/rejection par un acteur Entra
et l'UUID de l'evenement relu. Cela n'ajoute ni ecran ni route d'approbation :
le service metier doit autoriser l'approbateur et verifier l'objet vise.
Le nom de deploiement est trace ; les versions effectives des deploiements LLM
restent a conserver dans les traces de la plateforme.

### Registre Fabric Apps

Le registre est livre dans `apps/parameter-registry` et documente dans
[registre-parametres.md](registre-parametres.md). L'item Fabric
`223d55aa-d759-4c4d-8f8a-349381c11996` est deploye dans le workspace Box Radar ; son statut
management HTTP200 ne certifie pas les fonctions distantes ni la base SQL.
L'URL publiee est
https://elfin-lily-b1d8f912c0-swedencentral.webapp.fabricapps.net.

La verification deleguee distante rencontre `AADSTS65002`. La connexion,
l'attribution autorisee des roles et la validation SQL distante restent a terminer.
Aucune version initiale n'a ete publiee ou activee. La premiere activation doit
etre effectuee par un utilisateur effectivement autorise, pas simulee par les tests.

`getActivePolicy` fournit le contrat de lecture, mais Fabric Apps exige un jeton
delegue et le droit Execute sur l'item : la lecture directe par l'identite managee
Container Apps n'est pas supportee. L'adaptateur `FabricPolicyProvider` est maintenant implemente : jeton utilisateur
API verifie, OBO par assertion federee UAMI sans secret, puis SDK officiel Rayfin
en session isolee pour lire la version active et verifier sa provenance et son
hash. Sa configuration ACA et sa transmission CI/CD sont fournies.
L'inscription Entra/FIC, le consentement delegue, Execute utilisateur et
l'activation initiale restent a realiser et a verifier a distance. Le code
n'invente ni droits, ni version active, ni donnees metier de remplacement.
Le SSO navigateur du registre a aussi ete corrige et republie ; une reponse
anonyme 401 ne prouve toujours pas le parcours SQL authentifie.

La passerelle APIM Basic v2 et sa double validation utilisateur/MI sont livrees
en IaC ; voir [integration-api-ia.md](integration-api-ia.md#deployer-la-passerelle).
Le fournisseur Azure `Microsoft.ApiManagement` est maintenant `Registered`.
Le service Basic v2 et son identite systeme sont deployes par Terraform en
Sweden Central ; son etat est distant et le plan cible suivant est sans changement.
Aucune API n'est encore publiee : le `404` du point d'entree HTTPS est attendu.
L'inscription Entra API v2, les prerequis Fabric, l'adoption complete du socle et
le bootstrap/OIDC GitHub restent a terminer avant le raccordement des routes.
Aucun deploiement ACA fonctionnel n'est annonce.

## Evaluation et limites encore ouvertes

```powershell
python -m ruff check src tests
python -m pytest tests\unit tests\acceptance -q
python -m r4t_ai.cli replay-claims --input corpus-humain.json
```

Format du replay : objet contenant `fictitious: true`,
`labels_reviewed_by_human: true`, et `cases`, liste d'objets
`case_id`, `text`, `expected_reason`. Motifs autorises : `damage`, `loss`, `delay`,
`disputed_attempt`, `other`. Ces attestations doivent etre reelles ; le programme
ne cree ni corpus de 46 mails ni labels humains.

Le rapport mesure le motif de reclamation, compte les abstentions comme erreurs
et ne marque AC-011 demontre qu'avec les 46 cas et >= 90 % de bonnes classifications.
Il n'evalue pas AC-035 : une classification rapide n'est pas une reponse support
justifiee ou une transmission humaine complete. Le timeout de polling des agents
n'est pas un delai de bout en bout ; transport, retrieval et garde peuvent le depasser.

### Importer les mails sans toucher a la boite

```powershell
python -m r4t_ai.cli import-mailbox --tenant $env:R4T_MAIL_TENANT_ID --mailbox $env:R4T_MAILBOX_UPN --folder-id $env:R4T_MAIL_FOLDER_ID --output .ai-work\corpus-a-etiqueter.json --fictitious
```

Pour une boite partagee, distinguer explicitement le compte operateur de la cible :

```powershell
python -m r4t_ai.cli import-mailbox --tenant $env:R4T_MAIL_TENANT_ID --operator-upn $env:R4T_MAIL_OPERATOR_UPN --mailbox $env:R4T_MAILBOX_UPN --folder-id inbox --output .ai-work\corpus-partage-a-etiqueter.json --fictitious
```

Sans `--operator-upn`, le compte Graph doit etre celui de la boite selectionnee
et disposer de `Mail.Read`. Avec cette option, `/me` doit correspondre exactement
a l'operateur attendu **avant toute lecture de mail**, puis Graph doit autoriser
`Mail.Read.Shared` et l'acces Exchange a la boite cible. L'acces Exchange seul ne
remplace pas ce consentement OAuth. L'option ne reconnecte pas Azure CLI et ne
demande ni consentement ni elevation automatiquement.

L'import exige un dossier dedie et une attestation explicite de
corpus fictif. Il utilise uniquement GET, ne marque aucun message comme lu, ne
telecharge aucune piece jointe, n'envoie rien et n'indexe rien dans Search.
Les identifiants sont dedupliques ; un dossier plus grand que le maximum est refuse
plutot que tronque. La pagination ne peut changer ni compte cible ni dossier,
meme vers la boite propre de l'operateur. Un export existant ne peut pas etre
ecrase. L'export garde seulement les empreintes des identites source/operateur.

L'export met chaque `expected_reason` a `null` et laisse
`labels_reviewed_by_human=false`. Isabel/l'equipe doit fournir les vrais motifs
de reference puis attester leur revue ; aucune sortie du modele n'est utilisee
comme verite de reference. Un export fictif deja etiquete peut etre fourni
directement a `replay-claims`, sans connexion mail.

Acces constate le 15/12 : le connecteur Work IQ actif est sur un autre compte que
celui du hackathon ; aucun de ses mails n'a ete lu. Le repli Graph dans le tenant
hackathon refuse la lecture avec HTTP403, permission Mail.Read absente. Aucun
consentement ni elevation n'a ete tente. Les archives fournies ne contiennent pas
les 46 mails. La mesure AC-011 reste donc impossible sans corpus autorise et labels
humains ; la generation de 46 exemples ne la remplacerait pas.

Restent necessaires : les 46 mails fictifs etiquetes par l'equipe, l'acces Work IQ
ou Graph autorise en lecture, le branchement des preuves/API de Nicolas, les
ecrans de validation de Marion, le raccordement autorise de la politique du
registre Rayfin/Fabric Apps, le deploiement du stockage d'audit central,
la validation humaine de la portee des references juridiques et la mesure de la
latence/performance sur le parcours complet. Aucun de ces points n'est certifie
par les tests unitaires ni par quelques appels de demonstration.

## Etat dev confirme le 15/12/2026

Six sources / 176 chunks sont charges dans `r4t-knowledge-v1`. Les citations
natives pointent vers les documents Box Radar, et non vers la racine du service Search.
Les agents prompt actifs sont `r4t-support-v1:1` et `r4t-tour-de-controle-v1:1`.
Les anciens assistants classic du diagnostic ne sont pas utilises par le module.

Sur des scenarios fictifs : reclamation classee `damage`, proposition de
remboursement non autorisee bloquee, support avec recherche/citations/garde/audit
termine sans erreur technique, explication Tour terminee sans application du
replanning. La garde a autorise le contenu documentaire du support, mais l'agent
a conserve sa demande de revue humaine : cela ne constitue pas un envoi approuve.

Decision est passe de 1 a 10 unites. La propagation du nouveau quota a pris
plusieurs minutes : 10 requetes/minute et 10000 jetons/minute ont ensuite ete
observes sur le plan de donnees. Une erreur 429 reste possible sous charge ;
elle entraine un blocage explicite et une reprise humaine, jamais un envoi.
