# Palantir des colis — vision 18.0

> **En une phrase.** Savoir à tout instant où est chaque colis, qui en répond et avec quelle certitude. Piloter la flotte pour tenir les engagements : l'IA lit le terrain, le solveur décide du plan, l'humain arbitre les écarts.

Cette page fixe le cap retenu le 16/12/2026 et sert d'ossature au pitch. La spec (`specification.md`) reste le socle contractuel. Ce qui la dépasse est signalé **[au-delà de la spec]**. L'état de chaque brique est tenu dans le tableau § 7, et les actions dans `exploitation.md`.

## 1. Le problème, en chiffres

Les chiffres viennent de la base Fabric SQL, lue en lecture seule le 16/12. Les données sont synthétiques.

| Constat | Chiffre |
|---|---|
| Colis perdus | 283 sur 4 302 (6,6 %). Les 240 perdus en transit ont tous été déclarés environ 14 h après leur dernier signal |
| Deuxièmes présentations | 580 pour 1 240 premières |
| Colis actifs | 1 390 : 24,1 t et 389 m³ |
| Capacité de la flotte en une vague | 22 Renault Master : 22,9 t et 80 m³. **Le goulot est le volume (× 4,8), pas le poids (× 1,06)** |
| Enlevés et livrés dans la même région | 29 % des colis actifs, 31 % du volume |
| Colis plus gros qu'une camionnette (plus de 3,65 m³) | 34 colis, déjà dans le réseau |
| Tournées, chauffeurs, étapes en base | 0 : les tables existent mais sont vides |

Le modèle historique ne connaît qu'un **statut déclaré**. Il réagit quand ça casse.

## 2. Du statut à la croyance

Un colis n'a plus seulement un statut : il a une **croyance**. C'est une probabilité sur son lieu, son détenteur, son état et sa chance d'arriver à l'heure. Chaque signal la met à jour, et **le silence est lui-même un signal**. On ne « déclare » plus une perte : on voit l'incertitude monter, et on pose **une** question fermée à la bonne personne.

Le système pose les questions. L'humain est sollicité seulement quand sa réponse change une décision, et chaque réponse devient une étiquette qui sert à recalibrer les seuils. **[au-delà de la spec]**

## 3. Le processus 18.0

On interroge chaque étape classique : pourquoi existe-t-elle ? Est-elle encore nécessaire ?

| Classique | Pourquoi elle existait | 18.0 |
|---|---|---|
| Tri en entrepôt | On ne savait pas d'avance où et avec quoi partirait le colis | **Trajet complet calculé dès l'enregistrement.** L'entrepôt devient un relais possible, plus un passage obligé. Les 29 % de colis de la même région partent le jour même, sans quai |
| Tournées d'enlèvement et de livraison séparées | Simplicité de planification | **Tournées mixtes** : les m³ libérés par une livraison servent à l'enlèvement suivant, sur notre ressource la plus rare |
| Présenter, échouer, représenter | On ne consultait pas le destinataire | **Remise négociée** : le destinataire choisit son créneau ou un relais avant le chargement. On ne charge que ce qui sera remis **[au-delà de la spec]** |
| Lignes fixes entre plateformes | Réseau figé | **Routage colis par colis** via des relais entre camionnettes (Bourges, Lyon), à la manière de l'« Internet physique » (B. Montreuil, 2011). Les flux vont dans les deux sens, donc les relais se remplissent à l'aller comme au retour |
| Contrôle à l'arrivée en plateforme | Personne ne contrôlait en amont | **Contrôle à la source** : une photo à l'enregistrement, et ce qui ne peut pas voyager est refusé (AC-022) |
| Validation colis par colis | Pas de vue d'ensemble | **Le superviseur valide les écarts et les arbitrages** (DEC-003, DEC-005), pas chaque affectation |

**Engagement → Enlèvement (tournée mixte) → Relais (de camionnette en camionnette) → Remise négociée.**

## 4. L'architecture : les couches d'un Palantir

Comme Palantir Foundry, le cœur est une **ontologie** :
- des objets et des liens ;
- des **actions gouvernées**, avec préconditions, droits, effets de bord et traçabilité ;
- des **fonctions**, la logique métier en code.

Humains et agents n'agissent **que** par les actions, jamais sur les données brutes.

Notre ajout par rapport à Palantir, ce sont des **liens probabilistes** : un imprévu « touche » un trajet avec une probabilité de 0,78. Les décisions et les questions y sont des objets à part entière.

```mermaid
flowchart TB
  subgraph Perception
    SIG[Photos · voix · messages · textes d'imprévus · positions · silence] --> DEC[Microsoft-Decision-1.1<br>des dizaines de variables calibrées par requête]
  end
  subgraph Ontologie["Ontologie colis · jumeau probabiliste"]
    OBJ[Colis · Camion · Mission · Relais · Passation · Imprévu · Corridor…]
    CRO[Croyance par colis]
    DQ[Décisions et Questions]
  end
  subgraph Fonctions
    FN[r4t_rules · solveur de flotte · ETA · choix des questions]
  end
  subgraph Actions["Actions gouvernées · parcel_core"]
    ACT[PrendreEnCharge · Transférer en deux temps · Livrer<br>ValiderReplanification · ProposerCréneau]
  end
  DEC --> CRO
  OBJ <--> CRO
  CRO --> FN --> ACT
  AG[Agents Foundry] --> ACT
  H[Humains par persona] --> ACT
  ACT --> OBJ
  ACT --> DQ --> CAL[Calibration] --> DEC
  OBJ --> FIQ[Export vers l'ontologie Fabric IQ]
```

- **Où vit l'ontologie.** Elle est définie une seule fois dans le code (`src/r4t_ontology/ontology.json`), puis exportée en OWL pour l'ontologie Fabric IQ, qui est en préversion. CON-013 rappelle que Microsoft conseille une capacité F8 et qu'on est en F4 : l'export sert de passerelle, pas de dépendance.
- **Les actions existent déjà en partie.** `parcel_core` a des transitions strictes, la passation en deux temps, des événements idempotents, des preuves et des manifestes de réception.

## 5. Le rôle exact de Microsoft-Decision-1.1

- **Une requête, plusieurs questions, un seul passage**, en environ 123 ms et sans générer de texte. Trois formats :
  - `choice` : laquelle des options ?
  - `score` : à quel niveau d'une échelle ?
  - `noul` : vrai ou faux ?
- **Les options sont fournies à chaque requête.** Ce peuvent donc être les objets réels du moment : les trajets actifs, les camionnettes.
- **Les probabilités sont calibrées**, ce qui rend les seuils 0,85 et 0,60 pilotables.
- **Il ne sert que pour le non-structuré** : texte libre, photo. Le structuré reste aux règles. Un LLM qui ferait le travail d'un `if` serait plus cher et moins fiable.

**Exemple : la matrice d'impact.** Un seul texte d'imprévu, souvent ambigu ou négatif, avec plusieurs faits, est évalué sur **tous les trajets et toutes les camionnettes** en une requête. Pour chaque trajet, on obtient la probabilité qu'il soit touché et la distribution du retard ; pour chaque camion, la probabilité qu'il soit indisponible. Le solveur consomme directement ce résultat. Voir `matrice-impact.md`.

## 6. Optimiser la flotte à l'instant t

Le niveau réseau décide, pour chaque camionnette, d'une mission : enlèvement, livraison, mixte, navette, relais, réserve ou repositionnement. Le niveau mission décide des colis embarqués, de leur ordre et de leur chargement. Une réparation en temps réel intervient à chaque imprévu.

**Décisions retenues :**
- **Objectif dans un ordre strict** : garde > pénalités contractuelles espérées en € > km > CO₂, plus une pénalité de stabilité.
- **Nos camionnettes font tout**, traction comprise, avec des relais entre entrepôts. Chaque chauffeur rentre ainsi dans l'amplitude légale.
- **Un camion déjà parti ne change de mission qu'à son prochain arrêt**, et chaque changement est un écart que le superviseur valide.
- **La valeur du m³ par trajet** : ce que rapporte, à l'instant t, un m³ de plus sur une liaison. C'est un chiffre d'arbitrage pour le dispatcher.
- **Simulation sur la variable la plus incertaine** : le plan si le fait est vrai, le plan s'il est faux, et l'enjeu en €. L'humain répond à **une** question fermée.

Voir `solveur-flotte.md`.

## 7. Ce qui est démontré et ce qui relève de la feuille de route

| Brique | État au 16/12, 11 h 45 |
|---|---|
| Échéance contractuelle et alertes de la tour | PR #11, en relecture |
| Alertes de garde | PR #14, en relecture. Repère 240/240 pertes 8 h plus tôt, mais avec 85,9 % de fausses alertes : la croyance doit les réduire |
| Scan au geste | PR #15, en relecture |
| Fil d'or de Léa et plan B rejouable | Fusionné (#13) |
| Matrice d'impact Decision-1.1 | En cours (`feat/matrice-impact`) |
| Croyance par colis et questions à valeur | En cours (`feat/croyance-colis`) |
| Solveur de flotte avec relais | En cours (`feat/solveur-flotte`) |
| Ontologie et export Fabric IQ | En cours (`feat/ontologie-colis`) |
| Remise négociée, empreinte visuelle, voix du chauffeur, calibration nocturne | Feuille de route |

**Le moment de la démo :**
1. On ouvre la fiche du colis de Léa : sa chaîne de garde, sa croyance, sa probabilité d'arriver à l'heure, les décisions prises et les questions posées.
2. Un texte d'imprévu arrive. La matrice d'impact montre les trajets touchés, avec leurs probabilités.
3. Le solveur propose un plan avec relais, plus la simulation vrai/faux sur la variable la plus incertaine.
4. Le dispatcher répond à la question et valide l'écart. Léa est prévenue.

## 8. Garde-fous

- Decision-1.1 n'est jamais seul décideur d'une décision lourde. Aucune surveillance ni aucun profilage de personnes (CON-012).
- Validation humaine pour DEC-003 et DEC-005, et pour toute indemnité au-delà de 20 € (DEC-002).
- Aucune donnée réelle (CON-003). Ce qui est simulé est affiché comme tel.
- La rejouabilité est garantie : mêmes entrées et même version de politique donnent la même décision.

## 9. Hypothèses principales

Chaque hypothèse est détaillée dans le document de sa brique :
- **Solveur :** vitesse, temps d'arrêt, amplitude, lieux de relais (HYP-F).
- **Matrice d'impact :** conversion des niveaux de retard en minutes (HYP-I).
- **Croyance :** modèle de survie du silence (HYP-B).

La « région » d'un colis est celle de l'entrepôt le plus proche à vol d'oiseau. La faisabilité des relais est à faire valider par les coachs.
