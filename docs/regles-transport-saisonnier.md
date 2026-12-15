# Transport : préparation, chargement et politiques saisonnières

> Version : 0.1 — 15 décembre 2026
>
> Statut : proposition consolidée, à relire et valider par les responsables métier.
>
> Périmètre : France, avec adaptation territoriale et par flux.

## 1. Intention et articulation avec le projet

Préparer chaque soir les expéditions du lendemain, sélectionner les colis, optimiser ensemble le chargement et la tournée, puis expliquer les arbitrages.

Le principe directeur est la **confiance client sous budget maîtrisé** :

- En période sensible, préserver les promesses et prévenir les déceptions avant de maximiser le volume ou la marge.
- En période courante, optimiser la marge de la tournée sans abandonner les engagements ni reporter indéfiniment les colis peu rentables.
- Dans tous les cas, la sécurité reste une contrainte absolue.

Ce document consolide les échanges de cadrage ; il ne signifie pas que les règles sont implémentées ou approuvées.

Il complète la [spécification](specification.md), le [récit de démonstration](recit-demonstration.md) et le [RACI](raci.md), sans les remplacer. Le projet prévoit actuellement une tour de contrôle avec validation humaine des replanifications. La robotique, jusqu'ici présentée comme une perspective, constitue une extension proposée du périmètre.

**Recommandation pour le premier démonstrateur :** simuler la préparation et le chargement robotisés, sans piloter un véritable bras articulé.

## 2. Ce que l'on cherche réellement à optimiser

Le nombre de colis chargés ne mesure pas la satisfaction. Une remise réussie, à temps et sans dommage, a plus de valeur qu'une tentative supplémentaire vouée à l'échec.

| Politique | Objectifs, dans l'ordre après les contraintes de sécurité |
|---|---|
| Période sensible : Noël, Black Friday ou activation exceptionnelle | Préserver les engagements menacés ; prévenir les déceptions et les reports répétés ; maximiser les remises réussies dans les délais ; augmenter le volume ; réduire les coûts à service comparable. |
| Période courante | Préserver les engagements et appliquer les règles anti-oubli ; maximiser la marge contributive totale de la tournée ; à marge comparable, augmenter les remises réussies et réduire la durée. |

L'optimisation est hiérarchique : un gain de coût ou de volume ne compense pas une violation de sécurité. Un engagement impossible à tenir devient une exception explicite, jamais une contrainte que l'on prétend avoir satisfaite.

La marge contributive est définie comme :

> Recettes de transport des colis sélectionnés − coûts opérationnels de la tournée − coûts attendus d'échec et d'indemnisation, lorsque ces derniers sont estimables.

Les coûts partagés ne sont comptés qu'une fois. Le prix du transport n'est ni la valeur de la marchandise ni la marge du colis. Une donnée manquante n'est jamais remplacée silencieusement par zéro.

## 3. Règles communes

| ID | Règle |
|---|---|
| RG-01 — Disponibilité | Seuls les colis physiquement disponibles avant l'heure de clôture entrent dans le plan exécutable. Les commandes annoncées mais non reçues restent prévisionnelles. |
| RG-02 — Sécurité | Respecter les capacités vérifiées du véhicule : charge utile, dimensions, accès, répartition des masses, arrimage et compatibilités. Respecter les horaires, pauses et restrictions applicables. |
| RG-03 — Avaries | Ne pas charger un colis bloqué pour suspicion d'avarie avant décision autorisée. Distinguer anomalie suspectée, avarie confirmée et résolution décidée. Une photo d'emballage abîmé ne prouve ni un contenu cassé ni une responsabilité. |
| RG-04 — Promesses | Conserver séparément date souhaitée, date estimée et engagement accepté. Une attente « avant Noël » ne devient pas automatiquement une garantie contractuelle. |
| RG-05 — Anti-oubli | Augmenter la priorité à chaque report. Après deux reports imputables au transporteur, exiger un arbitrage humain avant tout nouveau report. Ce seuil est une proposition à valider. |
| RG-06 — Infaisabilité | Lorsque tout ne peut pas être livré, exposer les engagements menacés, les motifs et les alternatives réalisables. Ne pas masquer les retards ni surcharger le véhicule. |
| RG-07 — Équité | Ne pas prioriser selon le nombre d'abonnés, une menace de réclamation ou une influence sociale supposée. La valeur du cadeau n'est pas un critère de priorité. |
| RG-08 — Explicabilité | Pour chaque colis sélectionné ou différé, conserver les critères appliqués, le motif, la prochaine action et son responsable. |
| RG-09 — Traçabilité | Conserver la version de politique, les données utilisées, les propositions, les décisions humaines et les preuves d'exécution. |

## 4. Priorités entre colis

| Priorité | Situation | Traitement proposé |
|---|---|---|
| P1 — Dernière possibilité de tenir la promesse | Engagement accepté qui sera manqué si le colis ne part pas maintenant ; nouvelle présentation déjà convenue après un échec et également menacée. | Chercher en premier une solution réalisable ; identifier les options de sauvetage et leur coût. |
| P2 — Déception difficile à rattraper | Date importante explicitement déclarée et confirmée comme réalisable : cadeau, événement ou besoin professionnel daté. | Favoriser une remise avant la date utile, sans transformer cette information en garantie contractuelle. |
| P3 — Attente prolongée | Colis déjà reporté, même peu rentable. | Faire croître sa priorité et appliquer le garde-fou RG-05. |
| P4 — Flux courant | Autres colis. | Regrouper géographiquement et optimiser selon la politique active. |

Un colis peut cumuler plusieurs critères. À priorité égale, départager par échéance la plus proche, ancienneté, puis regroupement permettant davantage de remises réussies.

Le garde-fou anti-oubli est indépendant du classement : un colis P3 arrivé à sa limite ne peut pas être différé automatiquement au motif qu'il reste derrière les P1/P2. Si ces objectifs entrent en conflit, l'exploitation arbitre.

Un colis en retard reste visible comme tel. L'accord sur une nouvelle date n'efface ni la promesse initiale ni l'historique des écarts.

## 5. Budget de préservation des engagements

### 5.1. Enveloppes proposées

Les pourcentages suivants sont des **hypothèses de départ pour le démonstrateur**, pas des références sectorielles ni des seuils approuvés.

| Situation | Surcoût maximal proposé | Autorisation |
|---|---|---|
| Période courante | +10 % du coût opérationnel de référence | Dans un budget préapprouvé par l'exploitation. |
| Période sensible activée | +25 % | Dans un budget saisonnier préapprouvé. |
| Sauvetage exceptionnel d'engagements P1/P2 | Jusqu'à +40 % | Validation explicite du responsable d'exploitation. |
| Au-delà de +40 % | Hors enveloppe | Arbitrage explicite de la direction ; aucune exécution automatique. |

Ces seuils s'appliquent au **plan du dépôt pour la journée**, pas séparément à chaque colis ou à chaque tournée. Tous les suppléments autorisés sont cumulés, y compris ceux des replanifications successives.

Chaque enveloppe est doublée d'un plafond de supplément en euros, à fixer avant activation. Le premier plafond atteint bloque toute dépense supplémentaire non autorisée ; une extension nécessite une nouvelle décision tracée.

L'existence d'une enveloppe ne donne pas une autonomie supplémentaire à l'agent : les validations humaines du projet restent applicables.

### 5.2. Référence et justification

Le plan de référence doit être réalisable et calculé sur le même lot de commandes, avec les mêmes contraintes de sécurité, ressources initiales et coûts unitaires documentés. Les colis différés et engagements manqués restent visibles dans les deux scénarios.

La référence est enregistrée avant comparaison. Elle ne peut pas être modifiée pour faire artificiellement entrer une option dans le budget. Lors d'un changement majeur du contexte, toute nouvelle référence doit être justifiée et approuvée ; elle ne remet pas à zéro les suppléments déjà engagés.

Si le coût de référence est nul, manquant ou inexploitable, ne pas calculer un pourcentage trompeur : soumettre un devis en euros à validation explicite.

Chaque dépense supplémentaire doit améliorer concrètement les remises prioritaires : renfort disponible, véhicule adapté, départ additionnel, sous-traitance ou détour utile. Charger davantage sans meilleure perspective de remise ne suffit pas.

Comparer les options selon leur coût additionnel, les engagements préservés, les colis restant menacés et les incertitudes. Ne pas inventer une valeur financière du « bad buzz » pour justifier une dépense.

### 5.3. Exemple fictif

Pour un coût de référence de 1 000 € en période Noël :

- Un plan à 1 200 € préservant 18 engagements menacés entre dans l'enveloppe de +25 %, sous réserve du plafond en euros et des validations applicables.
- Un plan à 1 350 € exige la validation du responsable d'exploitation.
- Un plan à 1 500 € exige un arbitrage de direction.

Même approuvée financièrement, une option reste interdite si elle enfreint une contrainte de sécurité.

## 6. Préparation et chargement du lendemain

1. **Constituer le lot.** Vérifier disponibilité, adresse, échéances, poids, dimensions, fragilité, empilabilité, consignes et blocages.
2. **Calculer un plan conjoint.** Sélectionner les colis, la tournée et les emplacements ensemble. Une tournée impossible à charger n'est pas valide.
3. **Organiser le chargement.** Garder les premiers arrêts accessibles, protéger les fragiles et répartir les masses. Charger dans l'ordre inverse des arrêts est une préférence, pas une règle supérieure à la sécurité.
4. **Contrôler l'exécution.** Identifier le colis, vérifier la prise et l'emplacement, enregistrer la preuve horodatée de chargement.
5. **Traiter les écarts.** Colis inconnu, prise incertaine ou obstacle : arrêter l'action concernée et solliciter l'intervention appropriée.
6. **Vérifier avant départ.** Comparer le plan et le chargement réel ; toute absence ou substitution impose un nouveau contrôle de faisabilité.

L'application propose un plan logistique ; elle ne remplace pas les dispositifs de sécurité du robot. Les capacités réelles du robot et du véhicule doivent être vérifiées avant toute exécution physique.

## 7. Calendrier de vigilance pour la France

Ce calendrier est une base métier, pas un classement statistique des pics. L'intensité dépend des volumes, des expéditeurs, des produits et des territoires effectivement servis. Les dates mobiles et commerciales sont actualisées chaque année.

### 7.1. Rendez-vous commerciaux et dates utiles

| Événement / période | Risque | Optimisation prioritaire |
|---|---|---|
| Soldes d'hiver — janvier/février, selon le calendrier applicable | Commandes et retours de Noël simultanés. | Réserver des capacités aller et retour ; désengorger les quais ; éviter l'accumulation de retard. |
| Saint-Valentin — 14 février | Cadeaux tardifs, fragiles ou périssables. | Date utile, intégrité, conditions de transport adaptées et remise réalisable ; arrêter les promesses devenues intenables. |
| Fête des grands-mères — mars | Cadeaux à échéance. | Protéger les dates déclarées et prévenir assez tôt pour permettre une alternative. |
| Pâques — date variable | Cadeaux, chocolats et week-end prolongé. | Anticiper fermetures, exposition à la chaleur et fragilité selon les produits. |
| French Days de printemps — dates organisateurs | Afflux promotionnel concentré. | Prévisions expéditeurs, lissage des enlèvements, réservation de capacité et délais réalistes. |
| Fête des mères et fête des pères — mai/juin | Déception liée à une occasion non rattrapable. | Remises avant la date utile, emballage intact et alternatives proposées en amont. |
| Soldes d'été — généralement juin/juillet, selon le territoire | Pic et départs en vacances. | Croiser capacité, absences et saturation des relais ; sécuriser les changements de lieu. |
| Prime Day, ventes flash et opérations d'enseignes — dates variables | Pic soudain, parfois concentré chez quelques comptes. | Prévisions et répartition des enlèvements sans dégrader les engagements envers les autres clients. |
| Vacances d'été — juillet/août | Absences, fermetures et effectifs réduits. | Réussite au premier passage, horaires des relais et adaptation aux zones touristiques. |
| Rentrée scolaire et étudiante — août/septembre | Besoins datés, déménagements et colis volumineux. | Échéances confirmées, nouvelles adresses et capacité adaptée. |
| French Days de rentrée — dates organisateurs | Nouvelle vague sur un éventuel stock de retard. | Capacité par zone et traitement des colis déjà en attente. |
| Halloween — 31 octobre | Articles perdant leur utilité après la fête. | Dates utiles déclarées et limites de promesse explicites. |
| Singles' Day — 11 novembre | Promotions, flux internationaux et jour férié français. | Délais transfrontaliers, formalités applicables et calendriers locaux. |
| Black Friday / Black Week — fin novembre | Afflux massif et promesses excessives. | Maîtriser les délais dès la commande, dimensionner toute la chaîne et surveiller le stock restant à traiter. |
| Cyber Monday — après le Black Friday | Deuxième vague avant absorption de la première. | Capacité résiduelle réelle et protection des commandes anciennes. |
| Saint-Nicolas — 6 décembre, notamment dans l'Est | Date cadeau importante localement. | Priorisation territoriale pertinente, sans généralisation nationale. |
| Noël — semaines précédant le 25 décembre | Déception forte, avaries, retards et relais saturés. | Promesses tenues, limitation des reports, intégrité et information précoce ; volume ensuite. |
| Après-Noël et Nouvel An — fin décembre/début janvier | Retours, échanges, fermetures et cadeaux tardifs. | Reprises traçables, capacité dédiée et dates réalistes ; ne pas promettre un remboursement que le transporteur ne maîtrise pas. |

Selon les flux servis, ajouter Ramadan et Aïd, Hanoucca, Nouvel An lunaire, fêtes locales, mariages, salons et manifestations professionnelles. Utiliser une échéance déclarée ou un besoin logistique connu, jamais une religion ou une origine supposée.

### 7.2. Fragilités opérationnelles

| Situation | Optimisation prioritaire |
|---|---|
| Jours fériés et ponts, notamment en mai et à l'Ascension | Calendriers d'ouverture réels, enlèvements anticipés et capacité de rattrapage. Un jour férié ne signifie pas une fermeture uniforme de tous les acteurs. |
| Vacances scolaires, grands départs et retours | Temps de trajet par axe/horaire, zones scolaires, disponibilité des destinataires et marges de sécurité. |
| Neige, verglas, tempêtes et inondations | Sécurité ; suspension des trajets dangereux ; recalcul des engagements et information ciblée. |
| Canicule | Conditions de travail, exposition des marchandises, stationnement et moyens adaptés aux produits sensibles. |
| Grèves, blocages et pénuries de carburant | Alternatives réellement disponibles, engagements menacés et information ciblée. |
| Tour de France, marathons, festivals, marchés de Noël et événements locaux | Accès, horaires autorisés, stationnement et modalités de remise convenues. |
| Restrictions de circulation et d'accès | Compatibilité véhicule/itinéraire, arrêtés temporaires, restrictions poids lourds et règles locales applicables. Ne pas les appliquer indistinctement aux camionnettes. |
| Particularités territoriales | Jours fériés locaux, calendriers commerciaux spécifiques, traversées vers la Corse, liaisons ultramarines et formalités applicables. |

### 7.3. Activation des politiques

Ne pas se limiter à un bouton « Noël ». Combiner, selon le contexte :

- **Cadeau à date fixe :** remise avant l'échéance confirmée, sans dommage.
- **Pic commercial :** promesses compatibles avec la capacité et maîtrise du retard accumulé.
- **Absences / fermetures :** bon lieu et bon créneau pour réussir le premier passage.
- **Perturbation :** protection des personnes et marchandises, puis rétablissement d'un service prévisible.
- **Retours :** reprise traçable et réception dans le délai annoncé.

Chaque événement porte ses dates, territoire, flux concernés, échéances utiles, capacité, limites de promesse, alternatives et responsable de validation.

Le calendrier déclenche une anticipation ; un déséquilibre observé entre charge et capacité peut aussi déclencher une alerte hors calendrier. L'exploitation valide l'activation et la sortie du mode sensible. Les seuils de saturation et de retour à la normale restent à définir.

En cas de superposition, conserver l'ordre de priorité métier, sans additionner les pourcentages budgétaires. Une politique activée ne modifie pas une tournée déjà validée sans revalidation.

## 8. Information client, exceptions et replanification

Dès qu'un engagement devient menacé, préparer une information fondée sur les faits :

- Ce qui est connu et ce qui reste incertain.
- L'impact sur la date annoncée.
- La prochaine action, son responsable et la date de prochaine mise à jour.
- Les alternatives effectivement disponibles : autre créneau, relais ou retrait.

Faire accepter les changements de date ou de lieu lorsque cet accord est requis ; ne jamais présenter une proposition comme déjà acceptée.

Le superviseur valide les replanifications selon le cadrage actuel. L'agent calcule et explique, sans appliquer seul une exception ou engager une dépense hors autorisation.

Les collaborateurs, chauffeurs, sous-traitants, relais, expéditeurs et destinataires n'accèdent qu'aux informations utiles à leur rôle et à leurs colis. Les usages chauffeur se font à l'arrêt ; la performance des personnes n'est pas un critère d'optimisation.

Pour la démonstration, utiliser exclusivement des données fictives et ne pas envoyer de notifications vers des personnes réelles, conformément à la spécification.

## 9. Données nécessaires et limites connues

| Données | Utilisation / réserve |
|---|---|
| Disponibilité physique, scan et localisation | Ne pas planifier un colis absent ou introuvable. |
| Dimensions, poids et caractéristiques vérifiées du véhicule | Vérifier le chargement réel ; ne pas utiliser de valeurs contradictoires sans arbitrage. |
| Fragilité, empilabilité et consignes | Prévenir les dommages ; attributs à compléter si absents. |
| Adresses, accès, créneaux, horaires et capacité des relais | Estimer une remise réalisable sans garantir arbitrairement la présence du destinataire. |
| Dates souhaitées, estimées et engagements acceptés | Prioriser sans inventer de promesse. |
| Reports, tentatives et constats d'état | Appliquer l'anti-oubli, identifier les blocages et tracer la chaîne de garde. |
| Prix du transport et coûts opérationnels | Calculer marge et surcoût. La spécification actuelle signale notamment l'absence de prix de transport dans la base. |
| Ressources, calendriers et perturbations | Vérifier la faisabilité des renforts et itinéraires. |

Si une donnée indispensable manque, signaler le blocage et demander sa résolution. Les données synthétiques peuvent illustrer les scénarios, pas démontrer une précision prédictive ou un gain opérationnel réel.

## 10. Mesure et scénarios d'acceptation proposés

### Indicateurs

- Taux de promesses initiales tenues, distinct du respect des dates révisées.
- Taux de remise réussie au premier passage et motifs d'échec.
- Nombre et ancienneté des colis différés ; nombre de reports successifs.
- Avaries rapportées aux volumes transportés.
- Délai d'information entre détection du risque et notification.
- Réclamations rapportées au nombre de colis, satisfaction déclarée et taux de réponse à cette mesure.
- Coût opérationnel, supplément cumulé et marge estimée/réalisée lorsqu'elle est calculable.

Comparer les résultats par période, territoire et type de flux. Le volume chargé et l'absence de bad buzz ne prouvent pas la satisfaction. Les cibles chiffrées restent à valider.

### Scénarios

| Cas | Résultat attendu |
|---|---|
| Deux plans respectent les mêmes engagements et garde-fous : 80 remises pour 180 € de marge, ou 65 pour 260 €. | En période sensible, préférer 80 remises si les autres critères de service sont équivalents ; en période courante, préférer la marge supérieure. |
| Un colis peu rentable a déjà subi deux reports imputables au transporteur. | Aucun troisième report sans arbitrage humain tracé. |
| Un plan tient dans le budget mais dépasse la charge utile. | Rejeter le plan. |
| Un colis est bloqué pour contrôle d'avarie. | Ne pas le charger avant décision autorisée. |
| En mode sensible, une option coûte +35 %. | Exiger la validation explicite du responsable et vérifier le plafond en euros. |
| Plusieurs petits suppléments dépassent ensemble l'enveloppe quotidienne. | Bloquer le nouvel engagement de dépense jusqu'à autorisation ; ne pas réinitialiser le cumul par tournée. |
| Le prix ou le coût de référence manque. | Ne pas inventer une marge ou un pourcentage ; demander les données ou un arbitrage explicite en euros. |
| Un destinataire refuse le relais proposé. | Ne pas enregistrer un accord fictif ; maintenir le dossier ouvert et rechercher une autre solution. |
| La date initiale est manquée puis renégociée. | Conserver l'écart initial dans l'historique et les indicateurs. |

Ces scénarios sont des critères proposés, pas des tests déjà exécutés.

## 11. Décisions restant à valider

| Décision | Proposition / état |
|---|---|
| Périmètre robotique | Simulation pour le démonstrateur ; extension à approuver par le produit et la technique. |
| Ordre P1 à P4 et départage | Proposition de la section 4, à valider par le métier. |
| Seuil anti-oubli | Deux reports imputables au transporteur ; durée maximale d'attente et définition des motifs encore à fixer. |
| Budgets | +10 %, +25 %, +40 % proposés ; plafonds en euros et délégations nominatives à approuver. |
| Référence économique | Méthode de calcul et sources de coûts à valider avec exploitation/finance. |
| Calendrier sensible | Dates, périmètres et procédure annuelle de mise à jour à désigner. |
| Activation exceptionnelle | Seuils de saturation et conditions de sortie à fixer. |
| Promesses et information | Heures limites, canaux et délais de prochaine mise à jour à fixer. |
| Sécurité physique | Capacités véhicule/robot et données contradictoires à vérifier avant toute exécution réelle. |
| Cibles de résultat | Objectifs chiffrés de service, coût et satisfaction à fixer avant évaluation. |

Selon le RACI proposé : le produit porte les priorités et le périmètre ; Nicolas porte le moteur métier et l'optimiseur ; Nora porte le registre des paramètres et la gouvernance ; Marion porte les interfaces ; Dorian porte le socle technique. Les responsabilités d'exploitation et de finance évoquées ici restent à attribuer nominativement.

## 12. Sources et entretien

Sources de contexte consultées le 15 décembre 2026 :

- [FEVAD — Étude des achats de Noël 2026](https://www.fevad.com/etude-noel-2026-intentions-achat/) : contexte commercial, pas justification des seuils budgétaires.
- [Service Public — Jours fériés et ponts dans le secteur privé](https://entreprendre.service-public.gouv.fr/vosdroits/F2405) : calendrier et règles générales à compléter par l'organisation réelle.
- [Bison Futé — Régime général des restrictions de circulation](https://www1.bison-fute.gouv.fr/regime-general,10852,langen.html) : restrictions à vérifier selon véhicule, itinéraire et arrêtés applicables.

Les dates de soldes, opérations commerciales, calendriers locaux et restrictions doivent être vérifiées dans les publications officielles ou celles des organisateurs pour l'année concernée. Aucune date limite universelle de livraison avant Noël n'est supposée.
