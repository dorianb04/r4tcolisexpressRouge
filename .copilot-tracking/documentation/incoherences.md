# Incohérences du dépôt R4T Colis Express

Cet audit distingue les **contradictions vérifiées**, les **contrôles absents** et les **données manquantes**. Il porte sur le dépôt et le BACPAC fourni, pas sur une base déployée. Le document Word protégé et le comportement interne des exécutables n’ont pas pu être vérifiés.

## 1. Capacité du véhicule et compatibilité des colis

Source : [Documents_v2.zip](../../Documents_v2.zip), `Renault Master.md`.

| Constat | Conséquence et correction |
|---|---|
| L’exemple présente **1 m³ et 1 200 kg** comme compatibles avec une charge maximale annoncée de **1 040 kg**. | Le poids dépasse la limite de **160 kg**, soit **15,4 %**. Cet exemple doit aboutir à un refus pour surcharge. |
| La largeur intérieure annoncée est de **1,165 m**, mais la largeur entre passages de roues, présentée comme la zone la plus étroite du plancher, est de **1,380 m**. | Les mesures ou leurs libellés se contredisent. Faire confirmer les cotes et leur emplacement avant de les utiliser. |
| La hauteur intérieure utile n’est pas renseignée. | Une hauteur de porte ne suffit pas à vérifier qu’un colis tient à l’intérieur. Relever les dimensions utiles, les ouvertures et les obstacles. |
| La fiche annonce **3,65 m³** et **1 040 kg**, mais le modèle `Camions` ne contient ni ces capacités ni de liaison avec une configuration validée. | Le nom « Renault Master » ne suffit pas à appliquer ces valeurs à chaque camion. Rattacher chaque véhicule à une fiche de capacité validée. |
| Les règles de chargement distinguent les colis fragiles et non empilables, mais `Colis` ne possède pas ces attributs. Les orientations permises, la charge supportable et les contraintes d’arrimage ne sont pas renseignées. | Impossible d’automatiser la prévention de l’écrasement ou de garantir un placement avec les seules dimensions et le poids. Une information inconnue ne vaut pas autorisation. |
| Les générateurs SQL répartissent les colis entre camions sans contrôler le poids, le volume ni le placement. | Une affectation existante n’est pas un plan de chargement validé. |

### Ce que montrent les données fournies

Calculs sur les **4 302 colis** de `r4tcolisexpressDB20261214.bacpac`, dans [r4tHackathonDataBootstrap_v2.6.zip](../../r4tHackathonDataBootstrap_v2.6.zip). Les seuils de la fiche sont utilisés à titre de comparaison ; leur applicabilité à chaque véhicule n’est pas confirmée.

| Indicateur | Résultat | Interprétation |
|---|---:|---|
| Colis dont le volume individuel dépasse 3,65 m³ | **74** | Incompatibles avec cette capacité si chaque colis est indivisible et que ses dimensions sont celles de son emballage extérieur. |
| Parmi ces colis, colis `EnLivraison` avec un `CamionId` | **10** | Affectations incompatibles si la fiche s’applique aux véhicules concernés. |
| Camions dont le volume cumulé des colis référencés dépasse 3,65 m³ | **11 sur 22** | Alerte de planification, pas preuve d’une surcharge physique : le snapshot ne dit pas quels colis étaient simultanément à bord. |
| Colis dont le poids individuel dépasse 1 040 kg | **0** | Cela ne garantit pas que le poids cumulé d’une tournée soit conforme. |

Exemple : le colis **3198**, associé au camion **8**, mesure **199 × 195 × 187 cm**, soit **7,256535 m³**. Il dépasse à lui seul la capacité annoncée.

## 2. Règle de décision poids / volume

Le dictionnaire de données indique que `C08`, `C09` et `C10` sont les dimensions en centimètres et `C11` le poids en kilogrammes. `C08 × C09 × C10 / 1 000 000` donne le **volume d’encombrement en m³** d’un colis assimilé à un parallélépipède.

| Chargement illustratif | Décision avec les seuils de la fiche |
|---|---|
| 1 200 kg / 1 m³ | Refuser l’affectation : dépassement du poids. |
| 900 kg / 4 m³ | Refuser l’affectation : dépassement du volume. |
| 800 kg / 3 m³ | Les deux seuils sont respectés. Vérifier encore le passage aux portes, le placement, l’empilage et l’arrimage. |

- **Poids et volume sont des contraintes indépendantes.** Contrôler `poids à bord / charge utile disponible` et `volume à bord / volume utile` séparément. Un bon résultat sur un axe ne compense jamais un dépassement sur l’autre.
- **Vérifier chaque tronçon** : après un arrêt, la charge à bord est la charge précédente, moins les colis déchargés, plus les colis collectés. Ni le total journalier ni la seule charge au départ ne suffisent.
- **Identifier la contrainte dominante** : la densité moyenne du chargement est `poids total / volume total`. Pour la fiche, le point d’équilibre théorique est `1 040 / 3,65`, soit **environ 285 kg/m³**. Pour un mélange comparable, au-dessus de ce seuil le poids devient limitant en premier ; en dessous, c’est le volume. Ce ratio n’est ni une limite réglementaire ni une preuve de chargeabilité.
- **Ne pas confondre avec le poids volumétrique de facturation**. Aucun coefficient contractuel applicable n’a été identifié dans les sources accessibles ; ne pas en inventer un.

**Décision à enregistrer :** `Refusé` si une limite validée est dépassée ; `À vérifier` si une donnée indispensable est inconnue, incohérente ou si la faisabilité physique n’est pas confirmée ; `Compatible` uniquement après validation de tous les contrôles.

## 3. Tournées, suivi, avaries et preuve de remise

Sources : modèle SQL du BACPAC, `Dictionnaire.md`, `GUIDE_PARTICIPANTS.md` et générateurs SQL de l’archive de données.

| Sujet | Constat et impact |
|---|---|
| Tournées et chauffeurs | Les tables `Chauffeurs`, `Tournees`, `EtapesTournee`, `ColisTournees`, `TentativesLivraison` et `PreuvesLivraison` existent mais ne sont pas alimentées dans le BACPAC. Le jeu initial ne permet pas de reconstituer la chaîne chauffeur → tournée → remise. |
| Cohérence des étapes | Les clés étrangères de `ColisTournees` vérifient l’existence des étapes, mais pas leur appartenance à la tournée de l’affectation. Le modèle peut associer une étape d’une autre tournée. |
| Disponibilité des ressources | Aucun contrôle de chevauchement des tournées d’un même camion ou chauffeur n’a été identifié dans le schéma. |
| Livraison et preuve | Le passage à `Livre` n’exige ni tentative réussie ni preuve liée. Un statut `Livre` ne prouve donc pas la remise. |
| Avaries | `ColisEndommage` est un résultat de tentative, pas un dossier d’avarie. Le modèle ne représente pas un constat fait au dépôt, une mise en attente ou un traitement indépendant de la livraison. |
| Localisation | `MettreAJourSuiviColis` efface la localisation si le camion et l’entrepôt sont omis. Ce comportement est documenté, mais un appel qui vise uniquement à changer le statut peut perdre cette information. |
| Historique | Le déclencheur peut créer un événement quand une colonne suivie est mise à jour même si sa valeur ne change pas. Un rejeu peut gonfler les comptages sans transfert réel. |
| Responsabilité | L’historique ne renseigne ni l’auteur du constat ni le détenteur métier à chaque transfert. Il ne permet pas à lui seul d’attribuer une responsabilité. |

## 4. SLA, remboursements et grands comptes

Le [brief participants](../../Hackathon202612-BriefParticipants.pdf), p. 1, dit que le support doit rapprocher **les conditions de SLA, la politique de remboursement et les informations du système de suivi**. Il demande donc de réunir ces trois sources, mais ne fixe pas lui-même les délais ni les barèmes. La [page d’accueil R4T](https://www.r4tcolisexpress.com/) distingue particuliers et entreprises, sans publier de conditions SLA ou de segment « grand compte » identifié sur cette page.

| Point à vérifier | Ce que contient le dépôt | Conséquence pour la décision |
|---|---|---|
| **Démarrage du SLA par envoi** | Il existe des dates de suivi (`HistoriqueColis.C28`), mais ni horodatage dédié au démarrage du SLA ni règle fournie pour le dériver. `CreerColis` crée un premier événement `Enregistre` ; le simulateur B2B distingue explicitement cet enregistrement de la prise en charge. Le guide utilise « Pris en charge » comme **commentaire facultatif** sur un passage à `EnTransit`, pas comme événement contractuel structuré. `ColisTournees.C20` date une affectation ; `Tournees.C38` date le départ réel de la tournée, pas la prise en charge du colis. | Pour mesurer un délai à partir du démarrage, identifier l’événement qui déclenche le SLA selon le contrat, puis retrouver son horodatage et conserver la référence à cet événement. Ne pas prendre par défaut la création du colis, le premier `EnTransit` ou le départ du camion. |
| **Échéance promise au client** | `EtapesTournee.C27` est une heure d’arrivée **prévue** à une étape, pas un engagement client. | Un retard sur la tournée et un dépassement contractuel sont deux choses distinctes. Ne pas utiliser l’heure prévue de l’étape à la place de l’échéance promise. |
| **Contrat, offre et exceptions** | Le schéma accessible ne contient pas de contrat versionné lié à l’envoi ni d’offre définissant le déclencheur du SLA, le calendrier, le fuseau, l’événement de fin et les exceptions. Les délais des générateurs SQL sont des scénarios simulés, pas des SLA. | Si aucune échéance contractuelle n’est fournie et que le début du SLA ne peut pas être établi, le résultat est `SLA indéterminé`. Ne pas inventer un délai standard. |
| **Grands comptes** | `2_ColisB2B.sql` prévoit **50 expéditeurs d’entreprise** et `3_ColisB2C.sql` réutilise ces expéditeurs. `Expediteurs` contient un identifiant, un nom et des coordonnées, mais **pas de type de compte, de référence de contrat ou de segment « grand compte »**. Le guide indique que `CreerExpediteur` peut créer une entreprise ou un particulier sans enregistrer cette distinction. | Les entreprises ne sont pas absentes ; c’est la **qualification contractuelle des comptes** qui manque. Impossible de compter les grands comptes de façon fiable ou de leur appliquer une règle dédiée sur la seule base du nom ou du caractère B2B. |
| **Remboursement et indemnisation** | Aucune grille exploitable associant l’envoi à la version applicable de la politique, aux frais facturés, à la valeur déclarée et aux justificatifs requis n’a été trouvée dans les sources accessibles. Les conventions fournies ont des périmètres distincts. | Un SLA dépassé ne veut pas dire « remboursement dû ». Distinguer remboursement des frais de transport, indemnisation d’une avarie et éventuel geste commercial ; transmettre au support si la règle ou les preuves manquent. |

**Données à obtenir avant d’automatiser :** un identifiant de compte stable et son segment validé ; le contrat et l’offre applicables à chaque envoi, avec dates d’effet ; l’événement déclencheur et son horodatage effectif ; l’échéance promise ou les paramètres pour la calculer ; les exceptions documentées ; la politique de remboursement applicable et ses justificatifs. Si un même compte a plusieurs offres ou contrats, le rattachement doit se faire **au niveau de l’envoi**, pas seulement du compte.

**Règle pour le démonstrateur :** comparer l’échéance contractuelle à l’événement de clôture prévu par le contrat, ou à l’heure d’évaluation si le colis est toujours ouvert. Afficher `SLA indéterminé` si les données nécessaires manquent, puis traiter l’éligibilité au remboursement séparément. Pour le KPI, afficher aussi le nombre d’envois indéterminés afin de ne pas les compter comme conformes. Une réponse client peut communiquer le dernier état confirmé et la prochaine action sans promettre de remboursement.

## 5. Écarts entre le brief, la documentation et les données

| Référence | Écart ou limite |
|---|---|
| [Brief participants](../../Hackathon202612-BriefParticipants.pdf), p. 4 | Il demande de compléter le modèle avec les chauffeurs et les tournées, mais les tables existent déjà dans le BACPAC. Il faut surtout les alimenter et compléter les contrôles métier. |
| [README](../../README.md) et générateurs SQL | Les **4 302 colis et 14 776 événements** annoncés correspondent au BACPAC. Les générateurs fournis créent **3 300 colis** : ils ne reproduisent pas seuls le snapshot. |
| Période des données | Le BACPAC couvre du **1er septembre au 14 décembre 2026** ; **5 459 événements** précèdent le 10 décembre. Ce n’est pas une erreur en soi, mais tout indicateur « Blizzard » doit définir et filtrer sa période. Le script `6_ColisExport.sql`, contrairement aux générateurs B2B, B2C et C2C, conserve les horodatages générés à l’exécution plutôt que de rejouer une période fixe. |
| Courriels destinataires | `CreerColis` et les générateurs utilisent une boîte commune, alors que le BACPAC contient **3 081 valeurs de courriel distinctes**. Les modes d’alimentation ne sont pas équivalents ; pour le démonstrateur, utiliser uniquement un canal de test maîtrisé. |
| [README](../../README.md), étape 3 | Il mentionne un DACPAC, alors que l’archive fournie contient un BACPAC mais pas de `.dacpac`. |
| Conventions dans [Documents_v2.zip](../../Documents_v2.zip) | Les textes relatifs au transport routier international, au transport aérien et aux opérations postales n’ont pas le même champ d’application. Le pays de destination seul ne suffit pas à choisir un régime d’indemnisation. |

## 6. Écarts de configuration technique

| Référence | Constat et correction |
|---|---|
| [`infra/variables.tf`](../../infra/variables.tf) et [`infra/providers.tf`](../../infra/providers.tf) | `subscription_id` est documenté comme la souscription cible mais n’est transmis explicitement qu’à `azapi`. Les ressources Azure étant créées via `azurerm`, aligner ce provider sur la souscription demandée au lieu de dépendre du contexte d’authentification. |
| [`infra/providers.tf`](../../infra/providers.tf) et [`.gitignore`](../../.gitignore) | `azuread` est utilisé sans déclaration ni version dans `required_providers`. Le fichier de verrouillage Terraform est ignoré, ce qui réduit la reproductibilité, notamment pour ce provider non épinglé. |
| [r4tColisExpressApp.zip](../../r4tColisExpressApp.zip), `appsettings.json` | La configuration de connexion vise une base précise, tandis que Terraform crée une base par environnement. Paramétrer la connexion pour le déploiement cible. |
