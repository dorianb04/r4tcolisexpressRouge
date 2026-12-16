# P23 — Stratégie réseau et CO₂ : comparateur de scénarios

> Version 0.1 — **Cible de conception à valider ; comparateur synthétique borné désormais codé**. Les exigences ci-dessous ne sont pas toutes livrées.
>
> BG-P23-001 : aider la direction à choisir un réseau qui tient les engagements avec moins de trajets inutiles, de coût et d'émissions estimées, sans déplacer le problème hors du calcul.

<a id="p23"></a>
## 1. MOA — Problème, valeur et frontières

**Pilote proposé :** direction réseau. Exploitation valide la faisabilité ; finance valide le périmètre de coût ; référent environnement valide la méthode ; produit choisit la démonstration. Un agent n'approuve jamais une stratégie.

**Constat actualisé.** `src/r4t_network` et `/network` comparent désormais trois scénarios figés sur 24 colis synthétiques et six dépôts, avec cinq paramètres bornés. Les tests dédiés exercent le calcul et les routes ; le raccordement aux portails existants local/dev est inclus dans le candidat publié `bce347f3477191a122b08b26b3e6ebd1e98ce706`. **Codé et exercé localement, pas de recette Azure attestée ici.** Ce n'est ni un optimiseur du réseau réel ni un bilan carbone certifié. L'estimation CO₂ du véhicule/départ dans l'Atelier est un autre exercice, persisté dans Fabric ; elle ne remplace pas ces trois scénarios. L'intérêt pour le jury reste une hypothèse de récit.

**Écart assumé à la cible.** Le comparateur public cloud n'importe aucune donnée métier et n'enregistre aucune décision : pas d'écriture SQL/Fabric ni d'historique de navigateur. L'exercice local seul peut consigner une décision fictive dans le navigateur, sans valeur d'approbation. La décision durable visée par FR-P23-005/AC-P23-005 n'est donc pas revendiquée comme réalisée en cloud. Les [états et limites de preuve](README.md#distinguer-codé-testé-déployé-et-vérifié) restent distincts des critères proposés ci-dessous.

**Décisions à éclairer :** faut-il mutualiser certains flux, passer par un dépôt intermédiaire, changer une fréquence ou proposer un relais ? Quels engagements deviennent impossibles ? Quel coût et quelles émissions sont déplacés vers un autre maillon ?

**Inclus dans un premier démonstrateur proposé :**

- même instantané de demande fictive, même horizon, mêmes obligations et mêmes règles pour tous les scénarios ;
- comparaison de la référence et de deux alternatives explicitement définies ;
- calcul transparent distance/coût/émissions par trajet, agrégation et explication des écarts ;
- contrôle des capacités et des fenêtres de service déclarées ; résultat conditionnel si une donnée de faisabilité manque ;
- décision humaine simulée enregistrée, sans modifier tournée, dépôt, commande ou contrat réel.

**Exclus :** bilan GES certifié, analyse de cycle de vie complète, fermeture effective d'un dépôt, optimum mondial du réseau, garantie de réduction réelle, achat de véhicules, commande transport, connexion imposée à un service externe et profilage des chauffeurs.

## 2. Déclencheur, acteurs et parcours

**Entrée → sortie.** Une question de stratégie et un jeu d'entrées versionné → scénarios comparables, faisables ou explicitement rejetés, indicateurs recalculables et décision humaine motivée.

1. L'analyste choisit horizon, demande, réseau de référence et périmètres coût/carbone.
2. Le système vérifie complétude, unités, géographie, versions et provenance ; il affiche les manques.
3. L'analyste fixe les contraintes non négociables : engagements, charge, horaires et nombre de ressources disponibles.
4. Le système calcule la référence avant toute alternative.
5. L'analyste construit des alternatives autorisées : mutualisation, transit par hub ou changement de fréquence.
6. Le calculateur reconstruit les trajets et contrôle leur faisabilité, sans réduire subrepticement la demande.
7. Le comparateur affiche les valeurs absolues, écarts, hypothèses et non-servis ; les scénarios rejetés restent visibles.
8. L'analyste examine les sensibilités et les compromis ; l'assistant peut expliquer les résultats calculés.
9. Le décideur retient, rejette ou demande une révision, avec justification.
10. Une proposition de mise en œuvre peut être transmise ultérieurement à P09/P19 ; **aucune application automatique** dans ce premier périmètre.

**États.** Brouillon → données à compléter/prêt à calculer → calcul en cours → calculé ou invalide → en revue → retenu/rejeté/à réviser → archivé. Un scénario retenu reste une étude ; son éventuelle exécution possède un autre cycle.

**Exceptions.** Distance absente, facteur incompatible, capacité inconnue, variante impossible, timeout Maps, demande modifiée, approbations concurrentes : conserver les entrées et afficher l'erreur ou l'incertitude. Ne pas substituer des valeurs favorables. En cas de changement d'entrée, invalider la comparabilité et recalculer tous les scénarios concernés.

## 3. Règles de gestion

Toutes les règles RG-P23 sont des **propositions T**, soumises à A06/A07/A08 du socle commun.

| ID | Règle |
|---|---|
| RG-P23-001 | Même demande et même horizon pour les scénarios comparés : identifiants, masses et échéances inchangés. Toute différence de demande est un autre exercice. |
| RG-P23-002 | Les contraintes de sécurité et de service sont des filtres de faisabilité ; elles ne peuvent être compensées par un score carbone favorable. |
| RG-P23-003 | Compter les trajets à vide, repositionnements et maillons supplémentaires dans le périmètre déclaré. Un passage au hub ne fait pas disparaître le dernier kilomètre. |
| RG-P23-004 | Chaque distance cite méthode, source et version. Une distance géodésique ou fictive peut servir à une simulation étiquetée, jamais être présentée comme trajet routier vérifié. |
| RG-P23-005 | Chaque facteur cite activité, valeur, unité, périmètre, géographie/période si applicables, source, version et statut sourcé ou synthétique. Un facteur manquant rend le poste non calculable, pas nul. |
| RG-P23-006 | Comparer des émissions de même périmètre : ne pas mélanger CO₂ et CO₂e, ni additionner un facteur « cycle carburant complet » avec sa composante déjà incluse. |
| RG-P23-007 | Calculer d'abord les émissions des trajets, puis allouer si nécessaire aux colis ; la somme allouée égale le total couvert, sans compter deux fois le trajet. |
| RG-P23-008 | Un véhicule moins rempli n'émet pas automatiquement proportionnellement moins. L'ajustement à la charge exige un modèle explicite ; pas de formule improvisée par un LLM. |
| RG-P23-009 | Sans coût complet, le résultat est « coût couvert par les hypothèses », pas marge réelle ; éviter le double comptage du carburant si déjà inclus dans le tarif kilométrique. |
| RG-P23-010 | Une amélioration d'intensité ne masque pas une hausse des émissions absolues, des retards ou des colis non servis. Afficher ces dimensions ensemble. |
| RG-P23-011 | Une variante non faisable ne peut être marquée recommandée. Une estimation conditionnelle reste distincte d'une faisabilité démontrée sur le modèle. |
| RG-P23-012 | La décision cite la version des entrées et des résultats. Toute modification d'une hypothèse impose une nouvelle révision avant approbation. |
| RG-P23-013 | Les gains restent des écarts simulés par rapport à une référence explicitée, pas des économies réalisées ni une allégation commerciale « verte ». |
| RG-P23-014 | La référence est configurable et conservée, pas volontairement dégradée pour embellir le résultat. Si une alternative est pire, le comparateur l'affiche sans la cacher. |

## 4. Données et méthode de calcul

### Objets logiques minimum

| Objet | Champs requis |
|---|---|
| Étude | ID/version, question, horizon/fuseau, périmètres coût/carbone, unités, auteur, statut fictif |
| Demande | Colis, origine/destination, masse/unité, volume, disponibilité, échéance, service, contraintes |
| Nœud réseau | Dépôt/relais/client fictif, coordonnées et provenance, horaires, capacités de traitement connues ou inconnues |
| Ressource | Véhicule/type, capacités fiables, disponibilité, famille de facteurs et coûts |
| Trajet | Origine/destination, départ/arrivée estimés, véhicule, kilomètres, source, charge par segment, retour/repositionnement |
| Facteur | ID/version, valeur décimale, unité, activité, périmètre, source/date, statut synthétique ou sourcé |
| Résultat | Entrées hachées/versionnées, contraintes violées, servis/non-servis, kilomètres, coût couvert, kgCO₂e, postes inconnus |
| Décision | Scénario/révision, décideur, justification, date, aucune commande implicite |

### Deux méthodes possibles, jamais mélangées sans justification

**Méthode initiale proposée : facteur par véhicule-kilomètre.**

`E_trajet [kgCO₂e] = distance [km] × facteur [kgCO₂e/véhicule-km]`

Le facteur s'applique à un véhicule effectuant le trajet. La charge n'est pas multipliée une seconde fois. À défaut de modèle de charge validé, le facteur constant et sa limite sont déclarés. Les retours à vide ont leurs propres trajets et restent comptés.

**Autre méthode future : facteur par tonne-kilomètre.**

`E_segment [kgCO₂e] = distance [km] × masse_transportée [t] × facteur [kgCO₂e/t-km]`

Le facteur doit convenir à cette méthode et à son périmètre. Ne pas utiliser cette formule avec un facteur véhicule-km. Un segment vide nécessite alors un traitement explicite cohérent avec la source du facteur ; il ne devient pas zéro par défaut. Cette seconde méthode n'est pas nécessaire au MVP.

**Périmètre.** Le MVP propose les émissions de transport couvertes par les trajets déclarés. Entrepôts, fabrication des véhicules, emballages ou déplacement du destinataire jusqu'au relais sont indiqués comme inclus/exclus/inconnus. Exclure le déplacement client peut invalider une conclusion sur l'avantage global d'un relais : afficher cette limite, pas « meilleur pour la planète ».

### Agrégats et comparaison

- Émissions absolues : somme des postes calculables ; si un poste requis manque, marquer le total incomplet et ne pas le classer comme zéro.
- Intensité par colis : émissions couvertes / nombre de colis servis sur le même horizon ; si aucun, résultat non défini. Afficher les non-servis à côté.
- Économie simulée : `E_référence − E_variante` ; signe négatif = hausse.
- Pourcentage : `(E_référence − E_variante) / E_référence × 100` seulement si référence strictement positive et périmètres comparables.
- Service : servis à l'échéance / demande totale ; afficher identifiants et motifs des non-servis, retards et cas non évaluables.
- Charge : contrôler masse et volume sur chaque segment ; un taux volumique ne prouve ni placement 3D ni compatibilité d'arrimage.
- Coût couvert : coûts fixes déclenchés + trajets × coût/km + manutentions additionnelles explicitement déclarées ; taxes et périmètres homogènes.

L'allocation indicative d'un total trajet aux colis par masse peut être proposée si la règle est explicite et les arrondis réconciliés. **Une allocation n'est pas l'émission marginale causée par chaque colis.** Un faible kgCO₂e/colis ne permet pas de supprimer les totaux absolus.

## 5. Exigences et traçabilité de recette

| Exigence | Règles → recette |
|---|---|
| FR-P23-001 : le comparateur doit vérifier l'identité de la demande et de l'horizon avant comparaison. | RG-P23-001/014 → AC-P23-001 |
| FR-P23-002 : le calculateur doit rejeter comme non faisable un scénario violant une contrainte dure connue. | RG-P23-002/011 → AC-P23-002 |
| FR-P23-003 : le calculateur doit produire les émissions par trajet avec unité, facteur et provenance, y compris trajets vides déclarés. | RG-P23-003/004/005/006/008 → AC-P23-003 |
| FR-P23-004 : le comparateur doit afficher les émissions absolues et l'intensité avec le service rendu et les limites de périmètre. | RG-P23-007/009/010/013 → AC-P23-004 |
| FR-P23-005 : le système doit enregistrer une décision humaine sur une révision figée sans modifier les opérations. | RG-P23-012 → AC-P23-005 |
| FR-P23-006 : le comparateur doit signaler un poste requis non calculable et empêcher une recommandation carbone fondée sur un total incomplet. | RG-P23-005/011 → AC-P23-006 |

| Critère | Étant donné / Quand / Alors |
|---|---|
| AC-P23-001 | Étant donné une référence de 24 colis et une variante de 20, quand la comparaison à demande constante est demandée, alors elle est refusée comme non comparable. |
| AC-P23-002 | Étant donné un véhicule de capacité fictive 1 000 kg et un segment de 1 100 kg, quand la variante est évaluée, alors elle est non faisable et non recommandable. |
| AC-P23-003 | Étant donné 100 km aller et 100 km retour vide, avec facteur **synthétique de recette** de 0,3 kgCO₂e/véhicule-km, quand le total est calculé, alors il vaut 60 kgCO₂e, pas 30. Ce facteur n'est pas un facteur réel Renault Master. |
| AC-P23-004 | Étant donné une variante moins émettrice par colis mais plus émettrice au total, quand les résultats sont affichés, alors les deux écarts et le nombre servi sont visibles sans gain global affirmé. |
| AC-P23-005 | Étant donné une décision sur la révision 1, quand le facteur change en révision 2, alors la décision de révision 1 reste conservée et ne vaut pas approbation de la révision 2. |
| AC-P23-006 | Étant donné un trajet requis sans facteur compatible, quand la comparaison est calculée, alors le total est incomplet et la variante ne reçoit pas de recommandation carbone. |

**Cas limites supplémentaires requis avant recette du calculateur :** référence zéro (aucun pourcentage), absence de colis servis (intensité non définie), unité g/km convertie explicitement en kg/km, facteur négatif rejeté, retours omis détectés selon le plan, période différente non comparable et arrondis d'allocation réconciliés.

## 6. MOE — Architecture minimale proposée

Ne pas ajouter d'infrastructure lourde avant d'avoir validé le calcul et le récit.

| Composant proposé | Responsabilité et réutilisation |
|---|---|
| Import d'instantané | Lire JSON/CSV fictif validé ; futur adaptateur autorisé aux référentiels existants. Ne modifie pas les tables métier. |
| Validation | Schémas typés, unités, références, cohérence demande/horizon et données manquantes. |
| Évaluateur déterministe | Calcul des trajets déclarés, capacité par segment, fenêtres connues, coûts et émissions. Fonction pure, sans dépendance au LLM. |
| Générateur de variantes | Premier périmètre : scénarios explicitement fournis ou petite énumération bornée. Aucun solveur industriel imposé ; ne pas appeler cette recherche un optimum. |
| Stockage d'étude | Versionner entrées, facteurs, résultats et décision ; conserver la provenance et le statut fictif. |
| Vue comparative | Tableau et carte indicative, contraintes violées, détail des calculs et limites ; aucune couleur seule pour faisabilité. |
| Assistant facultatif | Résumer les seuls résultats calculés et citer les hypothèses ; aucun nouveau chiffre et aucune commande. |

Réutiliser le code de distances Maps **seulement si son accès est réellement autorisé et vérifié**. Pour une démonstration locale indépendante, fournir une matrice de distances fictive versionnée, visible comme telle. En cas d'échec Maps, afficher l'échec et demander un choix explicite de jeu fictif ; aucun repli silencieux.

Contrats logiques de la cible : `ScenarioInput`, `ScenarioEvaluation`, `ScenarioComparison`, `ScenarioDecision`. Leur présence dans cette conception n'établit pas une livraison intégrale. Le périmètre codé utilise l'hôte portail existant : `/network` et GET/POST `/network-demo/comparison`, publics et exclusivement synthétiques en `local`/`dev`, absents dans les autres environnements. Aucun hôte IA ou métier n'est remplacé ; aucun endpoint de persistance de décision n'est ajouté.

## 7. Scénario de démonstration proposé

**Jeu cible initial :** six dépôts issus du référentiel, deux véhicules fictifs de capacités validées pour la simulation, 24 colis synthétiques, huit points et un horizon commun de 48 heures. L'incrément codé utilise son jeu figé versionné et visible dans le comparateur ; il ne prétend pas rendre tous ces choix configurables. Ces nombres bornent la proposition de démo, pas l'entreprise.

| Variante | Hypothèse à tester, pas résultat préannoncé |
|---|---|
| S0 — Référence | Départs et retours du plan fictif actuel explicitement saisis ; même niveau de service exigé. |
| S1 — Mutualisation | Regrouper deux flux compatibles ; ajouter attente, manutention et trajets de rabattement. Peut devenir non faisable si une échéance est manquée. |
| S2 — Transit par hub | Réutiliser un dépôt intermédiaire ; compter tous les segments et les ressources nécessaires. Peut être plus long ou plus émetteur. |
| S3 — Sensibilité facultative | Modifier facteur, détour ou charge sur un intervalle déclaré et observer si la préférence change. Ne pas masquer les hypothèses défavorables. |

**Fil narratif :** « Ce départ semble mieux rempli ; tient-il encore les engagements, coûte-t-il moins et réduit-il les émissions sur le même service ? » Le résultat peut être de conserver la référence. Le jury voit le raisonnement et ses limites, pas un chiffre vert fabriqué.

**Démonstration bornée du code actuel :** comparer référence, mutualisation et hub ; réduire la capacité à 900 kg et montrer que les variantes non admissibles deviennent **Non comparables**, sans gain comparatif affiché. Les distances et facteurs restent synthétiques ; aucune décision métier n'est enregistrée en cloud. La rédaction IA reste optionnelle : aucun nouvel agent Foundry n'est requis.

## 8. Mesure, risques et conditions de lancement

**KPI de démonstration :** kgCO₂e couverts, kilomètres totaux et à vide, coût couvert, colis à l'échéance/total, nombre de contraintes violées, couverture des postes calculables. Aucune cible de réduction chiffrée avant calcul. Pour mesurer un gain réel, il faudrait ensuite un plan exécuté, des données observées, un périmètre validé et une comparaison contrôlée.

**Risques principaux :** référence artificiellement défavorable, report de kilomètres vers le client, demande non servie invisible, facteurs incompatibles, surpromesse d'optimisation, coûts incomplets et confusion simulation/réalité. Chaque risque possède une règle RG-P23 et un contrôle de recette ci-dessus.

**Décisions encore nécessaires pour dépasser la simulation bornée :** horizon définitif, hypothèses de trajets réels, périmètre et facteurs d'émission validés, contraintes de service, coût couvert et délégation de décision. Leur présence dans cette fiche ne les approuve pas et **ne déclenche pas** de nouvelles implémentations. La recette en ligne porte sur le petit périmètre annoncé, pas sur la stratégie industrielle complète.
