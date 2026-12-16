# Pilote avarie au dépôt

Le pilote se lance depuis la CLI `r4t-ai` par un opérateur interne Entra. Il réutilise le déploiement Foundry `decision` (Microsoft-Decision-1.1), le conteneur Blob privé `preuves` et la base SQL Fabric `R4TColisExpress`. Il ne nécessite ni API supplémentaire, ni Redis, ni Eventstream. Il ne modifie pas les statuts logistiques, ne bloque pas une remise et n’envoie rien au client.

## Contrôle photo dans l'application atelier

La photo privée est transmise comme image au modèle de décision, sans catégorie saisie,
nom de fichier, numéro de colis ou état préexistant. Le modèle renvoie une observation et
une distribution de scores, pas un commentaire libre. L'interface affiche un libellé
fixe et le score ; le responsable vérifie la photo puis utilise **Envoyer**.
Aucun modèle génératif n'est appelé pour ce contrôle.
Les anciennes analyses LLM restent dans l'historique mais ne peuvent pas confirmer
un nouveau contrôle ; une nouvelle analyse Decision est enregistrée séparément.

Une photo incertaine ou inexploitable, ou un score inférieur au seuil `human_validates`
de la [politique locale versionnée](../src/r4t_ai/policy-v1.json), ne permet pas de confirmer
un état. Une indisponibilité ou une distribution invalide renvoie une erreur explicite,
sans inventer de résultat. Même avec un score élevé, le modèle ne valide ni une sortie,
ni une livraison, ni le contenu du colis ; les blocages métier restent appliqués.

L'identité Operations utilise le droit de données
`Microsoft.CognitiveServices/accounts/AIServices/providers/action`, attribué sur
le seul compte Foundry de l'application par un rôle personnalisé Terraform.
Cet ajout, approuvé séparément, ne permet ni lecture des clés ni administration.
Le rôle OpenAI historique ne suffit pas pour appeler Microsoft-Decision-1.1.
La demande de jeton du contrôle photo utilise le scope
`https://cognitiveservices.azure.com/.default` ; les autres questions conservent
`https://ai.azure.com/.default`.

## Préparation en dev

1. Installer l’extra opérateur : `python -m pip install -e ".[damage-pilot]"`. Se connecter au tenant du hackathon avec Azure CLI et vérifier que le pilote cible bien Box Radar dev. Le pilote ne reçoit aucun secret ni jeton en argument.
2. Le responsable SQL applique la [migration](../infra/fabric/migrations/001_avarie_pilote.sql) dans la base transactionnelle dev, pas dans le registre des paramètres ni dans le point de terminaison analytique. Elle ajoute un schéma indépendant et ne modifie ni les données ni les procédures historiques.
3. Le responsable des accès attribue le rôle SQL `avarie_pilote_operateur` à l’utilisateur Entra dédié, puis renseigne `avarie_pilote.Perimetre` avec ses **colis de test autorisés** et son identifiant de connexion SQL exact (`ORIGINAL_LOGIN()`). Le rôle ne donne pas accès aux tables métier. L’opérateur a aussi besoin d’inférer sur le déploiement Foundry existant et de lire/écrire les preuves sous le préfixe `pilote-avarie/` dans Blob. Ne pas élargir les droits sur tout le compte de stockage pour cette démo.
4. Configurer `R4T_DAMAGE_PILOT=dev`, `R4T_DAMAGE_FOUNDRY_ENDPOINT` (racine `https://<compte>.services.ai.azure.com`), `R4T_DAMAGE_FOUNDRY_DEPLOYMENT=decision`, `R4T_DAMAGE_BLOB_ENDPOINT` (racine HTTPS du compte Blob), `R4T_DAMAGE_SQL_SERVER` (serveur Fabric, `,1433` facultatif) et `R4T_DAMAGE_SQL_DATABASE` (nom physique de la base). En mode CLI, les identités doivent toutes provenir du tenant dev autorisé.

## Démonstration

```powershell
r4t-ai damage-fixtures --output .ai-work\avarie-photos
r4t-ai damage-preview --fixture torn

$caseId = [guid]::NewGuid().ToString()
$parcelId = 123 # Remplacer par l'Id entier du colis de test autorisé.
r4t-ai damage-assess --case-id $caseId --parcel-id $parcelId --fixture torn
r4t-ai damage-show --case-id $caseId
r4t-ai damage-review --case-id $caseId --observation torn
r4t-ai damage-show --case-id $caseId
```

Les quatre JPEG sont générés localement, sans étiquette, personne, donnée réelle ni EXIF. Seule l’image synthétique est transmise à Foundry, sans numéro de colis ni outil capable d’agir. Les labels de référence (`none_visible`, `crushed`, `torn`, `unusable`) décrivent des exemples construits pour le démonstrateur ; ils ne mesurent pas la précision sur le terrain.

La suggestion initiale et le constat humain sont conservés séparément. Si Foundry échoue, la suggestion vaut `unavailable` et la revue humaine reste possible. Si le stockage de la preuve échoue, aucun résultat final n’est enregistré ; réessayer avec **le même identifiant de dossier, le même colis et la même image**. Le chemin Blob est déterminé par l’identifiant du dossier ; le SHA-256 de la preuve est consultable via `damage-show`, sans URL signée. Une validation humaine ne peut pas être écrasée par une seconde saisie.

**Contrôles avant d’annoncer un pilote opérationnel :** refus d’un colis hors périmètre avant tout appel à Blob ou Foundry, preuve enregistrée sur le compte privé, absence de doublon après rejeu, cas où le modèle est indisponible, et validation persistée puis relue avec une identité opérateur à privilèges minimaux. Les tests de démonstration ne valident pas `FR-021` dans son intégralité.

## Réclamations fictives et file support

Appliquer la [seconde migration](../infra/fabric/migrations/002_reclamations_avarie_pilote.sql). La saisie utilise le rôle `avarie_pilote_operateur` ; pour consulter la file, attribuer `avarie_pilote_support` aux personnes autorisées et renseigner leur `Perimetre`. Le rôle ne crée ni ticket externe ni notification.

```powershell
$claimId = [guid]::NewGuid().ToString()
r4t-ai damage-claim --claim-id $claimId --parcel-id $parcelId --scenario damaged --evidence-case $caseId
r4t-ai damage-support-queue
```

Le pilote soumet un texte prédéfini à `DEC-006` sur le déploiement Foundry `decision`, avec la politique de démonstration versionnée du dépôt. Le scénario `missing-reference` simule une réclamation sans numéro dans le texte ; l’opérateur fournit séparément le colis fictif sur lequel il est habilité. Une photo existante peut être reliée seulement si son constat appartient au même colis. La réclamation et le constat restent deux objets distincts ; leur rapprochement ne prouve ni responsabilité ni droit à indemnisation.

La file contient les métadonnées du tri et le motif de revue, pas le texte de la réclamation. Elle conserve le dossier même si Foundry ne répond pas. Le même identifiant et les mêmes entrées n’ajoutent pas de doublon. La démonstration ne lit aucune boîte mail et ne revendique pas les résultats d’acceptation sur les 46 réclamations.
