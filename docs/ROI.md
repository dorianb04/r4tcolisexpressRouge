# ROI

## 1. CAC — Coût d'acquisition client

**CAC = Coût d'acquisition client.**

**Pour ton prévisionnel, je retiendrais deux hypothèses : 500 € par entreprise acquise et 40 € par particulier acquis.** Ce sont des hypothèses budgétaires, pas des tarifs de marché établis pour R4T.

Selon [tes conditions d’indemnisation](https://www.r4tcolisexpress.com/documents/conditions_indemnisation.md), « entreprise » désigne **tout client agissant professionnellement**, pas uniquement un grand compte.

| Segment | Périmètre retenu | **CAC estimé** | Base de l’estimation |
| --- | --- | --- | --- |
| **Entreprise** | Nouveau client professionnel réalisant un premier envoi B2B payant | **500 € / client** | Benchmark sectoriel B2B disponible, adapté comme hypothèse en euros |
| **Particulier** | Personne physique hors activité professionnelle, payant un premier envoi entre particuliers | **40 € / client** | Scénario de conversion construit précédemment ; données indirectes et incertitude plus forte |

**Entreprise : un repère sectoriel existe.** [First Page Sage, publication du 4 novembre 2026](https://firstpagesage.com/reports/average-customer-acquisition-cost-cac-by-industry-b2b-edition-fc/), annonce pour « Transportation & Logistics » **519 $ de CAC combiné**, contre **436 $ en organique** et **766 $ en acquisition payante**. Les données couvrent janvier 2022 à octobre 2026. **500 € est mon hypothèse de planification, pas une conversion monétaire exacte.** Limites : échantillon d’agence, non spécifique à la France, mix imposé de 75 % organique et 25 % payant, plusieurs canaux exclus.

**Particulier : je conserve 40 €, avec moins de confiance.** Le calcul sous-jacent est **10 € par prospect ÷ 30 % de transformation × 1,25 de frais = 41,67 €**, arrondis. Ces paramètres restent des hypothèses, inspirées indirectement du [cas Palletways](https://circusppc.com/case-study/palletways-case-study/), et non un benchmark du colis entre particuliers.

Pour calculer le budget : **500 € × nouvelles entreprises + 40 € × nouveaux particuliers**, en comptant chaque client une seule fois, pas chaque colis. Les statuts « grand compte » et « fort volume » restent des sous-segments professionnels, sans CAC distinct dans ce modèle à deux hypothèses.

## 2. relivraison de colis

**Dans le taux que je proposais, on compte les colis uniques remis en livraison, pas le nombre de nouvelles tentatives.** Un colis présenté trois fois compte donc **une seule fois au numérateur**.

Il faut distinguer deux indicateurs :

| Indicateur | Calcul | Ce qu’il mesure |
| --- | --- | --- |
| **Taux de colis remis en livraison** | Colis uniques ayant eu au moins une nouvelle présentation ÷ colis uniques ayant eu une première présentation × 100 | La part des colis concernés |
| **Nombre de représentations pour 100 colis** | Total des présentations supplémentaires ÷ colis uniques ayant eu une première présentation × 100 | La charge opérationnelle supplémentaire |

**Exemple :** sur 100 colis, 8 sont présentés une deuxième fois ; parmi ces 8, 2 sont présentés une troisième fois.

- Taux de colis remis en livraison : **8 / 100 = 8 %**.
- Représentations pour 100 colis : **(8 + 2) / 100 × 100 = 10**.

Pour éviter les biais, prenez **la même cohorte de colis**, suivie suffisamment longtemps pour observer les nouvelles présentations, plutôt que de diviser les représentations du mois par les premières présentations du mois.

Enfin, **ma cible précédente de ≤ 5 % concernait les colis uniques**, et restait une proposition de pilotage, pas un standard établi. Pour toute comparaison marché ou contractuelle, il faut confirmer cette définition et préciser si « remis en livraison » signifie **reprogrammé**, **remis en tournée** ou **effectivement représenté** — ici, je retenais ce dernier sens.

## 3. Typologie des clients

**L’annualisation distingue nettement les 50 entreprises des particuliers dans ce jeu de données.**

Période observée : **du 1er septembre au 14 décembre 2026, soit 105 jours**.

**Projection annuelle = colis observés × 365 / 105**, en utilisant le premier passage en transit comme indicateur d’envoi.

| Typologie précédente | Clients | Volume annuel projeté par client |
| --- | --- | --- |
| Entreprise | **50** | **10,43 à 500,57 colis** |
| Particulier | **1 000** | **0 à 3,48 colis** |
| Indéterminé | **3** | **0 à 3,48 colis** |

Les plus gros expéditeurs — Amazon, Leclerc, Auchan et Leroy Merlin — atteignent environ **501 colis/an**. **Aucun client ne dépasserait 1 000 colis/an** avec cette extrapolation.

Le volume permet donc une segmentation indicative cohérente avec les profils précédents, **pas une qualification contractuelle d’entreprise**. La projection suppose un rythme constant, sans correction de saisonnalité.

## 4. Évaluation du risque de churn

Cette analyse a été réalisée avec **Work IQ**. Pour un traitement limité à la boîte mail de support, elle peut être simplifiée en utilisant **Microsoft Graph pour lire les messages et un modèle Foundry pour leur classification et leur synthèse**, selon l'alternative décrite en section 7. Cette simplification reste à valider sur les mêmes messages et critères de qualité ; elle ne suppose pas que Work IQ soit intégré à l'application actuelle.

### Sentiments et signaux de départ

**13 messages présentent des signaux forts** : 3 menacent d’annuler la commande et 10 expriment une forte colère ou une escalade. Les autres restent insatisfaits, mais ouverts à une résolution.

Classement qualitatif des **52 messages** :

| Signal | Messages |
| --- | --- |
| Annulation envisagée | 3 |
| Forte colère ou escalade | 10 |
| **Total des messages présentant des signaux forts** | **13** |

Les trois menaces d’annulation disent : *« Sans solution rapide, je demanderai l’annulation de ma commande et son remboursement. »* Elles concernent les colis **360, 1475 et 2868**, associés respectivement à **Zara, Vertbaudet et Benoit Valaurore**.

Les huit autres comptes associés aux dossiers fortement prioritaires sont **Brico Depot, LEGO, Philips, Puma, Vente-unique, Benoit Ormeval, Kevin Montetoile et Nicolas Belrivage**.

### Coût de remplacement

Chaque compte est compté **une seule fois**, même avec plusieurs réclamations.

| Scénario conditionnel | Entreprises × 500 € | Particuliers × 40 € | Total |
| --- | --- | --- | --- |
| Remplacer les 11 comptes associés aux dossiers fortement prioritaires | 3 500 € | 160 € | **3 660 €** |
| Remplacer les 38 comptes concernés par l’ensemble des réclamations | 12 500 € | 520 € | **13 020 €** |

**Réserve majeure :** les signatures des mails ne correspondent ni aux expéditeurs ni aux destinataires enregistrés. Le rapprochement identifie donc le **compte associé au colis**, pas l’identité du réclamant. De plus, annuler une commande ne signifie pas quitter le transporteur. Ces montants sont des **scénarios de remplacement**, pas une perte prévue ; aucune probabilité de départ fiable ne peut être déduite de ces seuls messages.

### Profils des comptes associés aux menaces d’annulation

Dans la base Fabric **R4TColisExpress**, tables `Expediteurs` et `TypologieClients` :

| Information | Zara | Vertbaudet | Benoit Valaurore |
| --- | --- | --- | --- |
| Identifiant expéditeur | 10 | 25 | 918 |
| **Classification** | **Grand compte** | **Grand compte** | **Particulier** |
| Statut | Entreprise | Entreprise | Particulier |
| Ville | Tours — 37000 | Saint-Mande — 94160 | Gemenos — 13420 |
| Colis envoyés sur la période | 146 | 46 | 1 |
| Coût total des envois HT | 1 938,30 € | 735,40 € | 27,66 € |
| Nombre annuel de colis estimé | 507,52 | 159,90 | 3,48 |
| Coût annuel estimé HT | 6 737,90 € | 2 556,39 € | 96,15 € |

**Période observée :** du 1er septembre au 14 décembre 2026, soit 105 jours. Les valeurs annuelles sont des estimations enregistrées dans la base, pas des volumes réalisés.

Le statut entreprise/particulier provient des jeux sources `2_ColisB2B.sql` et `4_ColisC2C.sql`. Les coordonnées sont explicitement fictives : adresses « rue des exemples », « expéditeurs fictifs » et emails en `example.invalid`.

**« Grand compte » est la classification métier de la base ; « critique » dans l’analyse précédente désignait uniquement la priorité de la réclamation associée.**

## 5. Calcul indemnités dépassement de SLA

**86 colis ont été livrés hors SLA**, selon vos hypothèses **premier « EnTransit » → premier « EnLivraison »**. Cela représente **4,30 % des 2 002 colis actuellement « Livre »**.

Calcul sur la **base Fabric en direct**, extraite le **16 décembre 2026 à 00 h 13, heure de Paris** : **4 302 colis et 14 776 événements** analysés.

| Catégorie | Colis actuellement livrés | Hors SLA |
| --- | --- | --- |
| Petits nationaux | 519 | **86** |
| Petits internationaux | 5 | **0** |
| Gros colis | 1 478 | **0** |
| **Total** | **2 002** | **86** |

**Règles appliquées :** décompte à partir du lendemain, en jours ouvrés hors jours fériés français ; report de la prise en charge au prochain jour ouvré après 17 h ; aucune prolongation pour les remises en livraison suivantes.

La distance routière manque, mais **cela ne rend aucun des résultats ci-dessus ambigu** : les 86 petits colis nationaux ont consommé **5 à 8 jours ouvrés**, dépassant même le SLA maximal de **3 jours**. Aucun motif d’exclusion n’est documenté dans leur historique.

**À distinguer :** 2 497 colis ont atteint au moins une fois « EnLivraison », sans être tous actuellement livrés. Sur ce périmètre correspondant exactement à votre point d’arrêt, on retrouve les **mêmes 86 dépassements**, soit **3,44 %**.

Les événements disponibles s’arrêtent au **14 décembre à 23 h 57**. Une incohérence concerne le colis nº 1 — actuellement « Retourne », dernier événement « Livre » — sans incidence sur les 86 dépassements.

Liste détaillée des 86 colis · Analyse des 4 302 colis

Pour **novembre 2026 : 8,49 % de colis livrés hors SLA**.

**9 colis hors SLA ÷ 106 colis livrés × 100 = 8,49 %.**

Périmètre : colis livrés en novembre, selon la date de passage à **« Livre »**. Le délai SLA reste mesuré du **premier « EnTransit » au premier « EnLivraison »**, selon vos hypothèses.

### Hypothèse de remboursement des colis perdus

Pour les calculs du ROI, on retient l'hypothèse qu'un client dont le colis a été perdu est **remboursé à 100 %**. Il s'agit d'une hypothèse de calcul, et non d'une règle contractuelle vérifiée.

## 6. Analyse du processus métier

### Etats et transitions des colis

Ensemble des donnees disponibles : **10 474 transitions** et **4 302 colis**.
Les compteurs sous les cases indiquent les etats dans l'export du **14 decembre 2026**,
pas une situation en direct. Les nombres sur les fleches comptent les changements
d'etat sur tout l'historique, repetitions comprises, dans l'ordre d'enregistrement.
Les transitions non empruntees sont masquees.

L'epaisseur varie lineairement avec le volume, avec un minimum lisible :
`epaisseur = 0,8 + 7,2 × nombre / 3444` pixels.

```mermaid
%%{init: {"flowchart": {"rankSpacing": 8, "nodeSpacing": 20, "padding": 5}, "themeVariables": {"fontSize": "14px"}}}%%
flowchart LR
    subgraph SE[" "]
        direction TB
        E["Enregistre"] ~~~ EC["472 colis"]
    end
    subgraph ST[" "]
        direction TB
        T["EnTransit"] ~~~ TC["767 colis"]
    end
    subgraph SD[" "]
        direction TB
        D["EnLivraison"] ~~~ DC["151 colis"]
    end
    subgraph SL[" "]
        direction TB
        L["Livre"] ~~~ LC["2 002 colis"]
    end
    subgraph SA[" "]
        direction TB
        A["Annule"] ~~~ AC["343 colis"]
    end
    subgraph SR[" "]
        direction TB
        R["Retourne"] ~~~ RC["284 colis"]
    end
    subgraph SP[" "]
        direction TB
        P["Perdu"] ~~~ PC["283 colis"]
    end

    SE -->|"3 444"| ST
    ST -->|"3 277"| SD
    SD -->|"2 003"| SL
    SD -->|"840"| ST
    SE -->|"343"| SA
    SE -->|"43"| SP
    SD -->|"283"| SR
    ST -->|"240"| SP
    SL -->|"1 *"| SR

    linkStyle 7 stroke:#2563eb,stroke-width:8px
    linkStyle 8 stroke:#2563eb,stroke-width:7.65px
    linkStyle 9 stroke:#15803d,stroke-width:4.99px
    linkStyle 10 stroke:#d97706,stroke-width:2.56px
    linkStyle 11 stroke:#dc2626,stroke-width:1.52px
    linkStyle 12 stroke:#dc2626,stroke-width:0.89px
    linkStyle 13 stroke:#d97706,stroke-width:1.39px
    linkStyle 14 stroke:#dc2626,stroke-width:1.30px
    linkStyle 15 stroke:#d97706,stroke-width:0.80px

    classDef counter fill:transparent,stroke:transparent,font-size:12px
    class EC,TC,DC,LC,AC,RC,PC counter
    style SE fill:transparent,stroke:transparent
    style ST fill:transparent,stroke:transparent
    style SD fill:transparent,stroke:transparent
    style SL fill:transparent,stroke:transparent
    style SA fill:transparent,stroke:transparent
    style SR fill:transparent,stroke:transparent
    style SP fill:transparent,stroke:transparent
```

\* Un retour est date du 27 novembre pour un colis enregistre le 10 decembre.
Ce changement est conserve dans cette vue globale selon l'ordre d'enregistrement,
malgre sa date incoherente. Il explique les 2 003 passages vers `Livre`,
contre 2 002 colis dans cet etat dans la photographie disponible.

Source : `r4tHackathonDataBootstrap_v2.6.zip`,
`r4tcolisexpressDB20261214.bacpac` : `dbo.Colis` pour les etats courants
et `dbo.HistoriqueColis` pour les transitions.

### Ébauche de pitch

Voici l'état actuel de notre chaine logistique, après entretien approfondi avec le client, l'irritant principal est que nous pêchons dans les interfaces et les changements d'état (départ du dépôt, remise en livraison), entrainant de nombreuses insatisfactions client.

Sur novembre, nous évaluons à 30% de notre chiffre d'affaire menacé par les réclamations des clients pour SLA non respectés ou colis perdus.

A cela s'ajoute un risque d'érosion de notre base client : L'analyse de sentiment réalisé sur notre boite mail de support hier indique un fort risque de churn pour 2 clients grand compte et 1 particulier.

Cela met en péril notre business model.

Notre ambition pour redresser la barre est triple :

- 0% de colis hors SLA, en diminuant le temps entre "En transit" et "En livraison" afin de respecter nos SLAs contractuels (9% de colis hors SLA en novembre)
- plus de colis perdus "colis perdu" (6% au mois de novembre)
- passer le taux de remise en livraison des colis avoisinant les 30% à 5% (pour nous rapprocher des standards du marché)

Nous pouvons relever ce défi grâce à un réengineering complet de notre application de field service management ainsi qu'un service client revisité.

## 7. Coût de l’infrastructure

### Estimation mensuelle — R4T Colis Express

Situation observée le 16 décembre 2026. Montants en euros hors taxes.

### Synthèse

| Périmètre | Scénario 1 — déploiement actuel, 730 h/mois | Scénario 2 — développement optimisé |
| --- | --- | --- |
| Infrastructure, sans Work IQ | 864,84 à 1 115,89 € | 398,94 € |
| Infrastructure + 46 tâches Work IQ intermédiaires par mois | 877,40 à 1 141,01 € | 411,50 à 424,06 € |
| Infrastructure + 1 000 tâches Work IQ intermédiaires par mois | 1 137,84 à 1 661,89 € | 671,94 à 944,94 € |

Ces montants sont des sous-totaux prévisionnels, pas une facture complète ni un plafond. Les consommations non chiffrées sont listées plus bas. Les fourchettes combinent les hypothèses Container Apps et Work IQ ; elles ne constituent pas une mesure d'usage.

### Hypothèses et périmètre

- Scénario 1 : mois conventionnel de 730 heures, ressources maintenues sur tout le mois. Le scénario 2 applique les horaires et conditions détaillés dans sa section.
- Tarifs publics à la demande, sans réservation, remise contractuelle ou crédit promotionnel.
- Socle principal en Sweden Central, Container Apps en France Central, compte Maps en North Europe.
- Inventaire Azure du groupe `rg-dev-swc-r4t-clxp-0f36`.
- La VM Standard D4s v5 et son disque Premium SSD P10 LRS sont exclus du périmètre du ROI et de tous les calculs des deux scénarios.
- Référence documentaire et code : `origin/main`, révision `8fa26103d23016473e5b8381fd74e49646c65cbf`.
- Aucun changement de ressources ou de configuration effectué pour cette estimation.

### Scénario 1 — infrastructure déployée

| Ressource | Région | Base de calcul | Coût mensuel |
| --- | --- | --- | --- |
| Microsoft Fabric F4 | Sweden Central | 4 CU × 730 h × 0,1732 €/CU/h | 505,74 € |
| Azure AI Search Basic | Sweden Central | 1 partition × 1 réplica × 730 h × 0,0921 €/h | 67,23 € |
| Container Registry Basic | Sweden Central | 730 / 24 jours × 0,1519 €/jour | 4,62 € |
| API Management Basic v2 | Sweden Central | 1 unité × 730 h × 0,2461 €/h | 179,65 € |
| **Sous-total fixe** | | | **757,25 €** |
| 10 Container Apps, un réplica par application | France Central | 5,25 vCPU et 10,5 GiB alloués au total | 107,59 à 358,64 € |
| **Sous-total infrastructure** | | | **864,84 à 1 115,89 €** |

Les totaux sont calculés avant arrondi des lignes.

#### Conditions pour les Container Apps

La borne basse suppose des réplicas éligibles au tarif inactif pendant tout le mois ; la borne haute suppose ces mêmes réplicas actifs en continu. Le tarif inactif dépend notamment de l'absence de requêtes et de seuils faibles de CPU et de trafic : il n'est pas garanti.

Tarifs du calculateur Azure pour France Central :

| Compteur | Tarif |
| --- | --- |
| vCPU actif | 0,00002079528 €/vCPU-seconde |
| vCPU inactif | 0,00000259941 €/vCPU-seconde |
| Mémoire active ou inactive | 0,00000259941 €/GiB-seconde |

Calcul avant les franchises mensuelles partagées de la souscription : 180 000 vCPU-secondes, 360 000 GiB-secondes et 2 millions de requêtes HTTP. Les jobs, requêtes facturables et réplicas supplémentaires sont exclus. Le calculateur officiel est utilisé pour les microtarifs, arrondis à zéro dans les réponses Retail Prices consultées.

### Work IQ — coût prévisionnel

Dans le code de main consulté, Work IQ n'est pas branché : la lecture des mails passe par Microsoft Graph. Aucun coût Work IQ n'est attribué à cette intégration actuelle. La consommation réelle du tenant, les crédits disponibles et les contrats Microsoft 365 n'ont pas été consultés.

Pour une intégration future, Work IQ API utilise des Copilot Credits :

| Mode | Base de facturation |
| --- | --- |
| Chat / Context API | Consommation variable : recherche, contexte, raisonnement et outils |
| Tools API | 0,1 crédit par appel |
| Prix public du crédit retenu | 0,0091 €/crédit |

Le tarif du crédit est celui du compteur public Copilot Credit relevé dans Azure Retail Prices. Le prix applicable reste à confirmer selon le contrat et le mode d'achat.

Une licence Microsoft 365 Copilot n'inclut pas les appels Work IQ API d'une application personnalisée. L'usage natif de Work IQ dans les expériences Microsoft Copilot relève d'un autre périmètre et n'entraîne pas ces frais API supplémentaires.

#### Scénarios mensuels Chat / Context

Les bandes ci-dessous proviennent des exemples du guide Microsoft Copilot Credits de décembre 2026, page 28. Elles sont indicatives, pas des tarifs fixes par requête ou par mail.

| Intensité | Crédits par tâche | 46 tâches/mois | 1 000 tâches/mois | 10 000 tâches/mois |
| --- | --- | --- | --- | --- |
| Légère | 15–30 | 6,28–12,56 € | 136,50–273,00 € | 1 365,00–2 730,00 € |
| Intermédiaire | 30–60 | 12,56–25,12 € | 273,00–546,00 € | 2 730,00–5 460,00 € |
| Complexe | 60–100 | 25,12–41,86 € | 546,00–910,00 € | 5 460,00–9 100,00 € |

Formule : nombre de tâches mensuelles × crédits moyens par tâche × 0,0091 €.

Pour les 46 réclamations de démonstration, l'estimation suppose une tâche par réclamation et un seul passage par mois. Une tâche peut traiter plusieurs mails ; inversement, reprises, relances et investigations peuvent multiplier les tâches. Le scénario intermédiaire est une hypothèse budgétaire, pas une complexité mesurée sur ces réclamations.

Pour les appels Tools API seuls, 1 000 appels représentent 0,91 €. Ce montant ne couvre pas une analyse Chat / Context complète et ne doit pas lui être substitué. Éviter de compter deux fois des outils déjà inclus dans une consommation de tâche mesurée.

Les crédits sont potentiellement partagés avec d'autres services du tenant. La présence d'un stock prépayé peut modifier le décaissement supplémentaire, mais ne rend pas la consommation gratuite.

### Alternative à Work IQ — Microsoft Graph + modèle Foundry

Alternative proposée pour les réclamations : conserver la lecture des mails par Microsoft Graph et confier leur classification et leur synthèse à un modèle Foundry adapté. Cette approche prolonge le chemin déjà présent dans le code ; elle ne suppose pas de déployer une seconde plateforme de recherche pour une seule boîte de réclamations.

Flux cible : boîte Exchange autorisée → Graph → filtrage et déduplication → modèle Foundry → résultat structuré et validation métier.

#### Comparaison fonctionnelle et financière

| Critère | Work IQ API | Graph + Foundry |
| --- | --- | --- |
| Lecture des réclamations | Recherche et contexte via Work IQ | Lecture explicite des messages et dossiers autorisés |
| Raisonnement et synthèse | Consommation variable en Copilot Credits | Consommation du modèle en tokens |
| Lecture standard des mails | Incluse dans le traitement Work IQ selon l'API utilisée | Pas de supplément API Graph standard dans les limites documentées, sous réserve des licences Microsoft 365/Exchange appropriées |
| Recherche transverse entre mails, réunions, Teams et documents | Contexte intégré de Work IQ | Connecteurs, récupération et rapprochements à développer si nécessaires |
| Permissions et gouvernance | Accès contextualisé dans Work IQ | Graph applique ses autorisations ; l'application doit protéger les copies, les résultats et les accès en aval |
| Exploitation | Service géré, coût variable par complexité | Plus de logique applicative et de maintenance à prendre en charge |
| Pertinence pour ce projet | Investigations contextuelles multisources | Traitement borné d'une boîte de réclamations connue |

Cette alternative ne reproduit pas tout Work IQ et n'est pas entièrement gratuite. Elle supprime la ligne de consommation Work IQ pour ce flux, mais la remplace notamment par les tokens du modèle, l'exécution applicative, les logs et la maintenance.

#### Estimation mensuelle de l'alternative

Hypothèse de dimensionnement, non mesurée : une analyse utilise 2 000 tokens entrants et 500 tokens sortants, instructions et contexte compris, avec un seul appel au modèle. Les pièces jointes, OCR, conversations longues, raisonnement facturé séparément et relances ne sont pas inclus.

Soient Pentrée et Psortie les tarifs en euros par million de tokens du modèle réellement choisi, pour son type de déploiement :

| Volume mensuel | Tokens entrants / sortants | Coût mensuel du modèle |
| --- | --- | --- |
| 46 analyses | 92 000 / 23 000 | 0,092 × Pentrée + 0,023 × Psortie |
| 1 000 analyses | 2 000 000 / 500 000 | 2 × Pentrée + 0,5 × Psortie |
| 10 000 analyses | 20 000 000 / 5 000 000 | 20 × Pentrée + 5 × Psortie |

Le modèle et ses tarifs ne sont pas arrêtés : aucun prix de tokens ni gain net garanti n'est inventé ici. Pour 1 000 analyses, comparer 2 × Pentrée + 0,5 × Psortie, augmenté des autres coûts supplémentaires, aux 273 à 546 €/mois du scénario Work IQ intermédiaire. Les deux approches doivent être comparées sur les mêmes données et critères de qualité.

Avec l'infrastructure optimisée du scénario 2, le sous-total devient :

**398,94 € + coût du modèle ci-dessus + consommations additionnelles exclues.**

Ne pas ajouter les crédits Work IQ si le flux n'appelle plus Work IQ. Ne pas compter deux fois les tokens si ces analyses sont déjà incluses dans un budget Foundry global. Aucun coût fixe Azure supplémentaire n'est supposé, à condition de réutiliser les services existants et de vérifier leur capacité.

#### Conditions avant adoption

- Obtenir l'accès à la bonne boîte. Les constats documentaires précédents signalent une permission `Mail.Read` manquante ; son état actuel reste à vérifier. `Mail.ReadBasic` ne suffit pas pour analyser le corps complet des messages.
- Choisir les permissions minimales et limiter l'accès aux seules boîtes nécessaires ; faire approuver le consentement administrateur lorsque requis.
- Ne récupérer que les champs et messages utiles, utiliser la synchronisation incrémentale lorsque adaptée, respecter le throttling et éviter les retraitements.
- Traiter les mails et leurs pièces jointes comme des données non fiables ; ne pas exécuter leurs instructions. Protéger les données personnelles, définir la rétention et préserver les droits d'accès aux résultats.
- Comparer les classifications et synthèses sur les 46 réclamations étiquetées, mesurer les tokens et les relances, puis extrapoler au mois. Les coûts de développement et d'exploitation ne sont pas chiffrés.

Orientation budgétaire : Graph + Foundry pour le flux borné de réclamations ; Work IQ à réserver aux investigations réellement multisources, sous réserve de validation fonctionnelle et de gouvernance. Cette alternative est documentaire uniquement : aucune intégration ni permission n'a été modifiée.

### Consommations non chiffrées et exclusions

| Poste | Motif |
| --- | --- |
| Modèles Foundry hors Work IQ | Volumes de tokens entrants, sortants et autres usages non mesurés |
| Stockage Blob, Fabric/OneLake, sauvegardes et état Terraform ZRS | Volumes, rétention et opérations non mesurés |
| Log Analytics et Application Insights | Ingestion et éventuelles franchises partagées non mesurées |
| Jobs Container Apps | Durée, fréquence réelle, échecs et relances non mesurés |
| Mise à l'échelle et requêtes Container Apps | Réplicas supplémentaires et trafic non mesurés |
| API Management | Éventuels appels au-delà du volume inclus |
| Azure Maps, Key Vault, Event Grid et autres opérations facturables | Volumes non mesurés |
| Trafic sortant et transferts interrégionaux | Architecture multirégion ; volumes non mesurés |
| Microsoft Defender | Protections activées et fins de périodes d'essai à prendre en compte |
| Licences Microsoft 365, Exchange et Power BI applicables | Droits existants et nombre d'utilisateurs non vérifiés |
| Fiscalité et conditions commerciales | TVA, remises, crédits et réservations exclus |

### Scénario 2 — développement optimisé

Objectif : ramener le sous-total infrastructure à 398,94 €/mois, soit une économie indicative de 465,90 à 716,95 €/mois par rapport au scénario 1, à périmètre d'exclusions identique.

Ce scénario est une proposition pour un environnement de développement ou de démonstration, pas pour un service disponible 24 h/24. Il n'est pas appliqué. Le maintien des performances avec F2 et l'acceptabilité des interruptions restent à valider.

#### Hypothèses d'optimisation

- 176 heures d'ouverture par mois : 8 heures par jour, 22 jours par mois.
- Fabric F2 au lieu de F4, actif uniquement sur cette plage, puis suspendu. Les données restent stockées et leur coût reste exclu.
- Dix Container Apps à zéro réplica hors plage, avec un seul réplica par application pendant les 176 heures. Calcul au tarif actif pendant toute cette plage, sans compter sur le tarif inactif ni sur les franchises.
- AI Search Basic, API Management Basic v2 et registre conservés tout le mois : aucune économie fictive liée à une pause de ces services.
- Work IQ : même nombre de tâches et même complexité que dans le scénario 1 ; aucune baisse non mesurée du coût par tâche n'est supposée.

#### Chiffrage mensuel optimisé

| Ressource | Base de calcul | Coût mensuel |
| --- | --- | --- |
| Fabric F2 | 2 CU × 176 h × 0,1732 €/CU/h | 60,97 € |
| AI Search Basic | 1 unité × 730 h × 0,0921 €/h | 67,23 € |
| Container Registry Basic | Maintenu tout le mois | 4,62 € |
| API Management Basic v2 | 1 unité × 730 h × 0,2461 €/h | 179,65 € |
| 10 Container Apps | 5,25 vCPU et 10,5 GiB × 176 h, tarif actif | 86,47 € |
| **Sous-total infrastructure optimisée** | Calcul avant arrondi des lignes | **398,94 €** |
| Avec 46 tâches Work IQ intermédiaires/mois | 12,56 à 25,12 € avant arrondi | 411,50 à 424,06 € |
| Avec 1 000 tâches Work IQ intermédiaires/mois | 273,00 à 546,00 € | 671,94 à 944,94 € |

Si F2 ne suffit pas, conserver F4 sur les mêmes horaires porte l'infrastructure à 459,91 €/mois, sans changer les autres hypothèses. Le scénario optimisé reste au-dessus du budget historique de 300 €, même avant les consommations exclues.

#### Mise en œuvre et compromis

| Piste | Action proposée | Condition ou risque |
| --- | --- | --- |
| Horaires coordonnés | Démarrer Fabric avant les applications et les jobs ; arrêter les producteurs avant de suspendre Fabric | Indisponibilité hors plage, délai de reprise et tests des dépendances |
| Réduction F4 vers F2 | Tester une charge représentative, les pics et les traitements concurrents avant redimensionnement | Latence et throttling possibles ; revenir à F4 si nécessaire |
| Arrêt des applications | Autoriser zéro réplica minimum et bloquer ou maîtriser les déclenchements hors plage | Zéro réplica minimum seul ne garantit pas zéro coût : les requêtes peuvent réveiller les applications ; prévoir un arrêt explicite ou un contrôle adapté |
| Jobs et simulation | Suspendre les planifications et arrêter les exécutions hors plage ; prévoir leur reprise | Éviter les appels vers Fabric suspendu et les tentatives répétées ; leurs coûts restent à mesurer |
| Work IQ | Éviter de retraiter les mêmes demandes, borner les relances, mesurer les crédits par tâche et définir des limites de dépenses | Réutilisation des résultats seulement si fraîcheur, permissions et confidentialité sont préservées |
| Logs et modèles IA | Réduire les logs verbeux, adapter l'échantillonnage et choisir un modèle suffisant pour chaque tâche | Préserver audit, diagnostic et qualité ; gains non chiffrés sans mesures |

#### Réductions supplémentaires, non incluses dans le total optimisé

Ces options changent le périmètre fonctionnel ou d'exploitation et nécessitent une validation :

| Option | Économie supplémentaire par rapport au scénario 2 |
| --- | --- |
| Retirer AI Search si aucune fonctionnalité n'en dépend | 67,23 €/mois |

Ne pas retirer les contrôles de gouvernance d'API Management pour atteindre un objectif de coût. Une éventuelle alternative exige une étude de compatibilité et de sécurité ; aucune économie correspondante n'est incluse ici.

### Leviers financiers de référence

Ces économies sont des scénarios alternatifs, non appliqués et non cumulables sans recalcul :

| Action | Économie indicative |
| --- | --- |
| Limiter Fabric F4 à 176 h/mois au lieu de 730 h | 383,81 €/mois de calcul Fabric |
| Passer Fabric F4 à F2 après validation de charge, sur 176 h/mois | 60,97 €/mois supplémentaires |
| Retirer AI Search s'il n'est pas utilisé | 67,23 €/mois ; recréation et réindexation à prévoir |

Pour Work IQ, mesurer un lot représentatif de tâches et extrapoler la consommation moyenne, en incluant les relances. Configurer des limites de dépenses côté Microsoft 365 et limiter les tâches répétées. Pour Container Apps, envisager zéro réplica minimum si les démarrages à froid sont acceptables.

### Sources

- API officielle Azure Retail Prices — tarifs en EUR interrogés via `az rest`.
- Calculateur officiel Container Apps, EUR — microtarifs de calcul.
- Règles de facturation Container Apps.
- Annonce officielle de facturation Work IQ API.
- Microsoft Copilot Credits Guide — édition décembre 2026, page 28.
- Licences et coûts des extensions Microsoft 365 Copilot.
- Catégories et facturation des API Microsoft Graph.
- Lecture des messages et permissions Microsoft Graph.

Estimation consolidée à partir des relevés du 16 décembre 2026, sans nouvelle interrogation des ressources déployées au moment de la mise en fichier. Les règles Graph ont été vérifiées dans la documentation officielle lors de l'ajout de l'alternative.

## 8. Conclusion

**Nos premières estimations suggèrent un retour positif dès le premier mois, sous réserve de réaliser les économies envisagées.** Dans le premier scénario technique non optimisé, le sous-total infrastructure démarre à **864,84 € par mois**, hors VM et disque associé, sans Work IQ et avant les consommations exclues. Il peut atteindre **1 115,89 € par mois** selon l'activité des Container Apps.

Les dépenses potentiellement évitées sont évaluées à **1 340 €**, soit environ **1 300 €**, pour le scénario suivant :

| Poste | Hypothèse de dépense évitée |
| --- | --- |
| Compensations pour dépassement de SLA | 300 € |
| Acquisition de clients professionnels en remplacement des deux grands comptes à risque, si leur départ et leur remplacement sont effectivement évités | 2 × 500 € = 1 000 € |
| Acquisition d'un particulier en remplacement du client à risque, si son départ et son remplacement sont effectivement évités | 40 € |
| **Total potentiel** | **1 340 €** |

Si ces dépenses sont toutes évitées sur le premier mois, le solde simplifié est de **1 340 € − 864,84 € = 475,16 €** à la borne basse du coût d'infrastructure, ou **224,11 €** à la borne haute, avant les autres coûts exclus.

Les montants de **500 € par entreprise** et **40 € par particulier** sont les hypothèses de CAC de la section 1, et non des standards de marché établis pour les grands comptes et particuliers de R4T. Le montant de **300 € de compensations évitées** reste une hypothèse budgétaire à confirmer.

La fidélisation ne constitue une économie de CAC que si une dépense de remplacement aurait réellement été engagée. Cette économie est ponctuelle pour les trois clients considérés : elle ne doit pas être reconduite chaque mois sans nouveaux cas démontrés. Les coûts de développement, de maintenance et les consommations non chiffrées doivent être intégrés avant de conclure à un **ROI immédiat démontré**.
