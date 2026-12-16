# Ontologie des colis — le « Palantir des colis »

> Source unique de vérité : [`src/r4t_ontology/ontology.json`](../src/r4t_ontology/ontology.json).
> Exports générés par [`tools/ontology_export.py`](../tools/ontology_export.py) : OWL/Turtle
> ([`docs/ontologie/r4t-colis.ttl`](ontologie/r4t-colis.ttl)), la section générée de cette page et
> des vues SQL de noms métier ([`tools/sql/vues-ontologie.sql`](../tools/sql/vues-ontologie.sql),
> **non exécutées**).

## 1. Objet

Comme dans Palantir Foundry, le cœur du démonstrateur est une **ontologie** : des types d'objets
(entités et événements) avec leurs propriétés, des types de liens, des **types d'actions** (écritures
gouvernées : préconditions, habilitations, effets de bord, audit) et des **fonctions** (logique de
code). Humains et agents IA n'agissent que par des actions, jamais sur les données brutes ; chaque
décision est elle-même une donnée, avec son lignage.

Notre apport au-delà de Palantir :

- **Liens probabilistes** : un imprévu « touche » un corridor avec p = 0,78 ; un colis est
  « probablement » à un dépôt ou à bord d'un camion avec p. La perception (texte, photo) est
  confiée à Microsoft-Decision-1.1, qui produit des variables calibrées ; chaque lien probabiliste
  nomme le moteur qui fixe p.
- **Décision, Question et Croyance** sont des types d'objets de premier rang (nature
  `epistemic`) : on sait ce qu'on croit, ce qu'on ignore, et qui a tranché sur quelle base.

L'ontologie est définie **une seule fois dans le code**, puis exportée vers l'ontologie
Fabric IQ (préversion). La spécification (CON-013) conseille une capacité F8 ; nous disposons
d'une F4 : l'export est donc un **pont**, pas une dépendance du démonstrateur.

Processus cible 18.0 : **Engagement** (trajet complet calculé et promis à l'enregistrement,
contrôle à la source) → **Enlèvement** (tournées mixtes enlèvement/livraison) → **Relais**
(passations camion-à-camion, dépôt relais facultatif comme Bourges ou Lyon) → **Remise négociée**
(le destinataire choisit avant le chargement).

## 2. Correspondance avec Palantir Foundry

| Palantir Foundry | Ontologie R4T | Où |
|---|---|---|
| Object type | `object_types` (propriétés typées, unité, source de vérité) | `ontology.json` |
| Property backed by a dataset | `sql` : `schéma.table.colonne` (tables historiques `dbo.*` ou du démonstrateur `dbo.r4t_*`) | `sources` |
| Derived property / Function-backed property | `engine` : identifiant d'une fonction | `functions` |
| Link type | `link_types` (cardinalité, `probabilistic`, moteur) | `ontology.json` |
| — (pas d'équivalent) | Lien probabiliste réifié (`r4t:LienProbabiliste`, `r4t:probability`) | export Turtle |
| Action type (rules, submission criteria, side effects) | `action_types` : route ou commande, personas, rôles, préconditions, règles, effets, audit | `operations`, `mobility`, `ai` |
| Functions on objects | `functions` : modules `r4t_rules`, `r4t_ai.decisions`, `r4t_notify`, `r4t_network`, `parcel_core.journey` | `src/` |
| Writeback dataset / action log | `r4t_event`, `r4t_claim_command`, `r4t_quality_command`, `r4t_outbox` | Fabric SQL |

## 3. Ce qui est réel, ce qui est proposé

- **Réel (`existing`)** : chaque action existante cite une route présente dans
  `infra/api/*.openapi.json` (préfixe d'API sans le chemin de service) ou une fonction importable ;
  chaque fonction existante cite un module et un appelable vérifiés par les tests. Les passations en
  deux temps (`release` puis `receive`/`load`), les transitions strictes, l'idempotence des
  événements (`event_id`), les preuves à usage unique et les manifestes de réception sont ceux de
  `src/operations` et `src/parcel_core`.
- **Proposé (`proposed`)** : Arrêt, Trajet, Relais, Corridor, Décision (objet unifié), Question,
  Croyance, et les actions EngagerColis, ValiderReplanification (DEC-005, flotte entière avec
  relais), ProposerCreneau (DEC-010 avant chargement), ConfirmerRelais, PoserQuestion,
  RepondreQuestion, ReviserCroyance. Aucune n'a de route : elles ne prétendent pas exister.
- **Prévu (`planned`)** : les fonctions `r4t_ai.impact` (branche `feat/matrice-impact`),
  `r4t_belief` (`feat/croyance-colis`) et `r4t_fleet` (`feat/solveur-flotte`).
- Seules les actions de `src/operations` et `src/mobility` écrivent ; les routes `ai` sont des
  **avis** (aucune écriture métier, journal d'audit IA seulement).
- Aucune donnée personnelle : nom, adresse, e-mail et téléphone de l'expéditeur et du destinataire
  sont exclus (colonnes listées dans `excluded_personal_data`). Le destinataire est un rôle
  pseudonyme par colis.

## 4. Importer dans l'ontologie Fabric IQ

Procédure documentée par Microsoft Learn, [Import and export ontologies (preview)](https://learn.microsoft.com/fabric/iq/ontology/how-to-import-export) :

1. Prérequis : un espace de travail sur une capacité Fabric, les paramètres de locataire
   **Users can create ontology (preview) items** et **Users can create Fabric items** activés.
2. Créer un élément **ontologie (préversion) vide** : l'import n'est possible que dans une
   ontologie vide.
3. Ouvrir l'élément, choisir **Import ontology**, puis **Browse** et sélectionner
   `docs/ontologie/r4t-colis.ttl` (formats acceptés : `.ttl`, `.rdf`, `.owl`), puis
   **Start import**.
4. Relire le **résumé d'import** avant de le fermer (il ne peut pas être rouvert) et télécharger le
   journal (JSON ou CSV) : statut *Preserved*, *Fixed automatically* ou *Not supported*.
5. Lier ensuite chaque type d'entité à ses données (tables du lakehouse ou de la base SQL Fabric) ;
   les vues de `tools/sql/vues-ontologie.sql` donnent des noms métier aux colonnes codées.

Correspondances appliquées par Fabric à l'import : `owl:Class` → type d'entité ;
`owl:DatatypeProperty` avec `rdfs:domain` → propriété ; `owl:ObjectProperty` avec domaine et
portée → relation ; `rdfs:label` → nom affiché (seul le libellé de la langue par défaut est
conservé : nos libellés sont donc des littéraux français sans balise de langue) ; `rdfs:comment` →
description ; `rdfs:subClassOf` simple → héritage (Réclamation hérite d'Exception, chaque lien
probabiliste réifié hérite de `LienProbabiliste`). La réification RDF native et les propriétés
d'annotation n'ont pas d'équivalent : c'est pourquoi chaque lien probabiliste est **aussi** exporté
comme un type d'entité (`Lien…`, porteur de `r4t:probability`) relié à sa source et à sa cible, et
les actions et fonctions sont portées par des annotations (`r4t:actionType`, `r4t:function`,
`r4t:engine`, `r4t:sourceOfTruth`) que Fabric conserve au mieux comme métadonnées.

## 5. Régénérer et vérifier

```powershell
python tools/ontology_export.py          # réécrit le Turtle, cette section et les vues SQL
python tools/ontology_export.py --check  # échoue si un fichier généré est périmé
python -m pytest tests/unit/test_ontology.py
```

Les tests vérifient que l'ontologie est cohérente (extrémités des liens, types de propriétés,
tables et colonnes déclarées, colonnes `dbo.r4t_*` présentes dans le modèle SQLAlchemy de
`parcel_core.database`), que chaque action existante pointe vers une route OpenAPI ou un code
importable, que chaque fonction existante est importable, que l'export est déterministe et que le
Turtle contient chaque classe.

## 6. Limites

- Les effets « notifications » des actions suivent le routage réel de la file sortante
  (`r4t_notify.adapters.route_outbox_item` : `parcel.changed` deliver/fail → tentative,
  `delay.*` → contrôle d'arrivée, `route.approved` → replanification) ; ce routage n'est pas
  encore branché sur un worker : les messages restent simulés.
- Les liaisons de données vers Fabric IQ ne sont pas exportées : seules les définitions le sont ;
  la liaison se fait dans Fabric, aidée par les vues SQL (non exécutées).
- Les colonnes des tables historiques (`dbo.Colis`, `dbo.Camions`…) sont déclarées à partir du code
  existant et de la spécification, pas d'une lecture de la base.
- Les annotations d'actions et de fonctions risquent d'être ignorées par l'import en préversion ;
  la vérité reste le JSON.
- La capacité F4 limite l'usage de Fabric IQ (F8 conseillée) : l'ontologie est utilisable par le
  code du démonstrateur sans Fabric IQ.

## 7. Contenu généré

<!-- DEBUT GENERE : tools/ontology_export.py — ne pas modifier à la main -->

Version 0.1.0 : **26** types d'objets, **56** types de liens (dont **7** probabilistes), **40** types d'actions (**33** existants, **7** proposés), **29** fonctions (dont **3** prévues).

### Diagramme de classes

Flèche pleine : lien déterministe ; flèche pointillée : lien probabiliste (p). Stéréotype `<<proposed>>` : type pas encore adossé à une table.

```mermaid
classDiagram
  direction LR
  class Colis {
    <<existing>>
    string identifiant
    integer id_source
    decimal longueur
    decimal largeur
    decimal hauteur
    decimal poids
    string statut_source
    string etape
    string etat_controle
    string detenteur_confirme
    datetime eta_reference
    datetime echeance_contractuelle
    string categorie_sla
    string risque_depassement
    string rupture_garde
    integer version
  }
  class Expediteur {
    <<existing>>
    integer identifiant
    string code_postal_enlevement
    string ville_enlevement
    string pays_enlevement
    string typologie
    integer volume_annuel_estime
  }
  class Destinataire {
    <<existing>>
    integer identifiant
    string canal_prefere
    boolean contact_autorise
  }
  class Commune {
    <<existing>>
    string code_postal
    string nom
    string pays
  }
  class Entrepot {
    <<existing>>
    integer identifiant
    string nom
    string adresse
    string code_postal
    string ville
    string pays
    string code_demonstrateur
    boolean est_relais
  }
  class Camion {
    <<existing>>
    string identifiant
    string nom
    string immatriculation
    integer entrepot_rattachement
  }
  class Mission {
    <<existing>>
    string identifiant
    string camion
    integer duree_prevue
    string source_itineraire
    datetime demarree_le
    datetime terminee_le
    datetime retenue_jusqua
    decimal progression
    integer retard_cumule
    json geometrie
    integer version
  }
  class Arret {
    <<proposed>>
    string identifiant
    integer rang
    string nature
    datetime heure_estimee
    datetime creneau_debut
    datetime creneau_fin
  }
  class Trajet {
    <<proposed>>
    string identifiant
    integer rang
    datetime depart_prevu
    datetime arrivee_prevue
    probability probabilite
  }
  class Relais {
    <<proposed>>
    string identifiant
    datetime heure_prevue
    integer nombre_colis
    boolean confirme
  }
  class Passation {
    <<existing>>
    string identifiant
    string garde_sortante
    string garde_entrante
    string tournee
    datetime recue_le
  }
  class Evenement {
    <<existing>>
    string identifiant
    string action
    string acteur
    datetime survenu_le
    datetime enregistre_le
    json donnees
    string commentaire
  }
  class Position {
    <<existing>>
    string identifiant
    integer sequence
    decimal latitude
    decimal longitude
    datetime survenue_le
    datetime eta
    boolean simulee
  }
  class Preuve {
    <<existing>>
    string identifiant
    string empreinte
    string type_media
    string usage
    string utilisee_par
    string auteur
    datetime creee_le
  }
  class Blocage {
    <<existing>>
    string identifiant
    string motif
    string origine
    boolean actif
    datetime cree_le
  }
  class Exception {
    <<existing>>
    string identifiant
    string nature
    string statut
    string responsable
    string prochaine_action
    datetime echeance
    datetime creee_le
  }
  class Reclamation {
    <<existing>>
    string statut_instruction
    string instructeur
    string approuvee_par
    string reponse_publiee
    integer version
    string motif_classe
    probability probabilite_motif
  }
  class Indemnite {
    <<existing>>
    string identifiant
    decimal montant
    json avis
    string calcule_par
    datetime calcule_le
  }
  class Manifeste {
    <<existing>>
    string identifiant
    datetime fenetre_debut
    datetime fenetre_fin
    json attendus
    datetime clos_le
    json constat
    integer version
  }
  class DossierQualite {
    <<existing>>
    string identifiant
    string statut
    string responsable
    string constat
    string perimetre
    json cycle
    datetime echeance
    integer version
  }
  class Imprevu {
    <<existing>>
    string identifiant
    json contenu
    datetime recu_le
    string type
    string gravite
    probability confiance
  }
  class Corridor {
    <<proposed>>
    string identifiant
    decimal distance
    integer duree_nominale
  }
  class Notification {
    <<existing>>
    string cle_idempotence
    string declencheur
    string canal
    boolean simulee
    datetime planifiee_le
  }
  class Decision {
    <<proposed>>
    string identifiant
    string code
    string acteur
    string mode
    probability probabilite
    json resultat
    json preuves
    datetime enregistree_le
  }
  class Question {
    <<proposed>>
    string identifiant
    string enonce
    string adressee_a
    datetime echeance
    string statut
    string reponse
  }
  class Croyance {
    <<proposed>>
    string identifiant
    string variable
    string valeur
    probability probabilite
    boolean calibree
    datetime evaluee_le
  }
  Exception <|-- Reclamation
  Colis "N" --> "1" Expediteur : expédié par
  Colis "N" --> "1" Destinataire : destiné à
  Colis "N" --> "1" Commune : à livrer dans
  Expediteur "N" --> "1" Commune : enlèvement dans
  Entrepot "N" --> "1" Commune : situé dans
  Colis "N" --> "1" Entrepot : rattaché à
  Camion "N" --> "1" Entrepot : rattaché à
  Colis "N" --> "1" Camion : à bord de
  Colis "N" --> "1" Mission : affecté à
  Mission "N" --> "1" Camion : effectuée par
  Mission "1" --> "N" Arret : comporte · proposé
  Arret "N" --> "1" Commune : dessert · proposé
  Arret "N" --> "1" Entrepot : au dépôt · proposé
  Colis "1" --> "N" Trajet : suit · proposé
  Trajet "N" --> "1" Entrepot : depuis · proposé
  Trajet "N" --> "1" Entrepot : vers · proposé
  Trajet "N" ..> "N" Mission : probablement assuré par · p · proposé
  Relais "N" --> "1" Entrepot : a lieu à · proposé
  Relais "N" --> "1" Camion : camion cédant · proposé
  Relais "N" --> "1" Camion : camion preneur · proposé
  Relais "N" --> "N" Colis : échange · proposé
  Relais "1" --> "N" Passation : matérialisé par · proposé
  Passation "N" --> "1" Colis : concerne
  Passation "N" --> "1" Camion : vers le camion
  Passation "N" --> "1" Entrepot : vers le dépôt
  Passation "N" --> "1" Mission : pour la mission
  Evenement "N" --> "1" Colis : concerne
  Position "N" --> "1" Mission : position de
  Preuve "N" --> "1" Colis : prouve
  Preuve "1" --> "1" Evenement : justifie
  Blocage "N" --> "1" Colis : bloque
  Exception "N" --> "1" Colis : porte sur
  Reclamation "1" --> "N" Indemnite : donne lieu à
  Manifeste "N" --> "1" Entrepot : au dépôt
  Manifeste "N" --> "N" Colis : attend
  DossierQualite "N" --> "1" Colis : porte sur
  Imprevu "N" ..> "N" Entrepot : concerne probablement · p
  Imprevu "N" ..> "N" Corridor : touche · p · proposé
  Imprevu "N" ..> "N" Mission : affecte · p · proposé
  Imprevu "N" ..> "N" Colis : menace · p · proposé
  Corridor "N" --> "1" Entrepot : depuis · proposé
  Corridor "N" --> "1" Entrepot : vers · proposé
  Mission "N" --> "N" Corridor : emprunte · proposé
  Colis "N" ..> "N" Entrepot : probablement au dépôt · p · proposé
  Colis "N" ..> "N" Camion : probablement à bord de · p · proposé
  Notification "N" --> "1" Destinataire : informe
  Notification "N" --> "1" Expediteur : informe
  Notification "N" --> "1" Evenement : déclenchée par
  Decision "N" --> "1" Colis : porte sur · proposé
  Decision "1" --> "1" Question : tranche · proposé
  Decision "N" --> "N" Croyance : fondée sur · proposé
  Decision "1" --> "N" Evenement : produit · proposé
  Question "N" --> "1" Colis : porte sur · proposé
  Question "N" --> "1" Imprevu : soulevée par · proposé
  Croyance "N" --> "1" Colis : porte sur · proposé
  Croyance "N" --> "N" Preuve : alimentée par · proposé
```

### Types d'objets

| Type | Statut | Nature | Source de vérité |
|---|---|---|---|
| Colis | existing | entity | `dbo.r4t_parcel`, `dbo.Colis`, *progressionColis*, *appliquerContratPriseEnCharge*, *categoriserColis*, *evaluerRisqueRetard*, *detecterRupturesGarde* |
| Expéditeur | existing | entity | `dbo.Expediteurs`, `dbo.TypologieClients` |
| Destinataire | existing | entity | `dbo.Colis`, *choisirCanal* |
| Commune | existing | entity | `dbo.Colis`, `dbo.Expediteurs`, `dbo.Entrepots` |
| Entrepôt | existing | entity | `dbo.Entrepots`, `dbo.r4t_parcel`, `dbo.r4t_receipt_manifest`, *resoudreFlotte* |
| Camion | existing | entity | `dbo.Camions`, `dbo.r4t_route` |
| Mission (tournée) | existing | entity | `dbo.r4t_route` |
| Arrêt | proposed | entity | *resoudreFlotte*, *proposerOptionsRemise* |
| Trajet planifié | proposed | entity | *resoudreFlotte*, *reviserCroyance* |
| Relais | proposed | event | *resoudreFlotte* |
| Passation de garde | existing | event | `dbo.r4t_transfer` |
| Événement de colis | existing | event | `dbo.r4t_event`, `dbo.HistoriqueColis`, *lireMotifEchec* |
| Position du camion | existing | event | `dbo.r4t_position` |
| Preuve | existing | entity | `dbo.r4t_proof` |
| Blocage | existing | entity | `dbo.r4t_constraint` |
| Exception | existing | entity | `dbo.r4t_exception` |
| Réclamation | existing | entity | `dbo.r4t_claim_instruction`, *trierMessageClient* |
| Indemnité | existing | entity | `dbo.r4t_claim_advisory`, *evaluerIndemnite* |
| Manifeste de réception | existing | entity | `dbo.r4t_receipt_manifest` |
| Dossier qualité | existing | entity | `dbo.r4t_quality_case` |
| Imprévu | existing | event | `dbo.r4t_incident`, *qualifierImprevu* |
| Corridor | proposed | entity | *matriceImpact*, *evaluerScenarioReseau* |
| Notification | existing | event | `dbo.r4t_outbox`, *planifierNotificationsTentative*, *choisirCanal* |
| Décision | proposed | epistemic | `dbo.r4t_claim_command`, `dbo.r4t_quality_command`, `dbo.r4t_proposal`, *routerConfiance* |
| Question | proposed | epistemic | — |
| Croyance | proposed | epistemic | *reviserCroyance* |

### Types d'actions

| Action | Statut | Route ou code | Personas | Règles et fonctions | Décisions |
|---|---|---|---|---|---|
| Réceptionner un colis | existing | `operations` POST `/parcels/{parcel_id}/commands` `receive` | Agent de quai / atelier, Responsable d'atelier / dépôt, Tour de contrôle | destinationReception, appliquerContratPriseEnCharge, calculerDateLimite | DEC-001 |
| Contrôler un colis | existing | `operations` POST `/parcels/{parcel_id}/commands` `inspect` | Agent de quai / atelier, Responsable d'atelier / dépôt, Tour de contrôle | inspecterEmballage | DEC-009 |
| Libérer un colis (sortie) | existing | `operations` POST `/parcels/{parcel_id}/commands` `release` | Responsable d'atelier / dépôt, Tour de contrôle | — | — |
| Charger un colis | existing | `operations` POST `/parcels/{parcel_id}/commands` `load` | Chauffeur, Tour de contrôle | — | — |
| Livrer un colis | existing | `operations` POST `/parcels/{parcel_id}/commands` `deliver` | Chauffeur, Tour de contrôle | — | DEC-009 |
| Déclarer un échec de remise | existing | `operations` POST `/parcels/{parcel_id}/commands` `fail` | Chauffeur, Tour de contrôle | lireMotifEchec | DEC-008, DEC-010 |
| Réceptionner un retour | existing | `operations` POST `/parcels/{parcel_id}/commands` `return` | Agent de quai / atelier, Responsable d'atelier / dépôt, Tour de contrôle | — | — |
| Déposer une preuve | existing | `operations` POST `/parcels/{parcel_id}/proofs` | Chauffeur, Agent de quai / atelier, Tour de contrôle | — | — |
| Faire analyser une photo de colis | existing | `operations` POST `/parcels/{parcel_id}/proofs/{proof_id}/assessment` | Agent de quai / atelier, Tour de contrôle | inspecterEmballage, routerConfiance | DEC-009 |
| Rappeler des colis | existing | `operations` POST `/recalls` | Tour de contrôle, Automate (tâche planifiée) | — | — |
| Autoriser un retour | existing | `operations` POST `/parcels/{parcel_id}/return-instruction` | Tour de contrôle | — | — |
| Réconcilier les retards | existing | `operations` POST `/reconcile` | Automate (tâche planifiée), Tour de contrôle | — | DEC-013 |
| Demander une indemnisation de retard | existing | `operations` POST `/parcels/{parcel_id}/delay-claim` | Expéditeur, Destinataire | fondementRetard | DEC-001 |
| Instruire une réclamation | existing | `operations` POST `/claims/{case_id}/commands` | Support, Tour de contrôle | — | DEC-012 |
| Approuver la réponse à une réclamation | existing | `operations` POST `/claims/{case_id}/commands` `approve` | Tour de contrôle | garderReponse | DEC-007, DEC-012 |
| Confirmer la résolution | existing | `operations` POST `/parcels/{parcel_id}/delay-claim/confirmation` | Expéditeur, Destinataire | — | — |
| Calculer un avis d'indemnité | existing | `operations` POST `/claims/{case_id}/advisories` | Support, Tour de contrôle | calculerDateLimite, evaluerIndemnite | DEC-001, DEC-002 |
| Ouvrir un manifeste de réception | existing | `operations` POST `/receipts/manifests` | Responsable d'atelier / dépôt, Tour de contrôle | — | — |
| Clore un manifeste de réception | existing | `operations` POST `/receipts/manifests/{manifest_id}/close` | Responsable d'atelier / dépôt, Tour de contrôle | — | — |
| Ouvrir un dossier qualité | existing | `operations` POST `/quality/cases` | Support, Tour de contrôle | — | — |
| Piloter un dossier qualité | existing | `operations` POST `/quality/cases/{case_id}/commands` | Support, Tour de contrôle | — | — |
| Planifier une mission | existing | `mobility` POST `/routes` | Tour de contrôle | — | DEC-003 |
| Démarrer une mission | existing | `mobility` POST `/routes/{tour}/start` | Tour de contrôle, Automate (tâche planifiée) | — | — |
| Faire avancer une mission (position) | existing | `mobility` POST `/routes/{tour}/tick` | Automate (tâche planifiée), Tour de contrôle | — | DEC-013 |
| Simuler une perturbation | existing | `mobility` POST `/routes/{tour}/delay` | Tour de contrôle | — | — |
| Proposer un nouvel itinéraire | existing | `mobility` POST `/routes/{tour}/proposals` | Tour de contrôle | — | DEC-005 |
| Approuver un itinéraire proposé | existing | `mobility` POST `/proposals/{proposal_id}/approve` | Tour de contrôle | — | DEC-005 |
| Faire qualifier un imprévu (IA) | existing | `ai` POST `/incidents/qualify` | Tour de contrôle, Agent IA (Foundry, conseil seulement) | qualifierImprevu, routerConfiance | DEC-004 |
| Expliquer un imprévu (agent) | existing | `ai` POST `/incidents/{incident_id}/explain` | Tour de contrôle, Agent IA (Foundry, conseil seulement) | — | DEC-005 |
| Classer un message client (IA) | existing | `ai` POST `/claims/classify` | Support, Agent IA (Foundry, conseil seulement) | trierMessageClient, routerConfiance | DEC-006 |
| Rédiger un brouillon de réponse (agent) | existing | `ai` POST `/parcels/{parcel_id}/support-draft` | Support, Agent IA (Foundry, conseil seulement) | — | DEC-012 |
| Garder une réponse avant envoi (IA) | existing | `ai` POST `/parcels/{parcel_id}/guard` | Support, Agent IA (Foundry, conseil seulement) | garderReponse | DEC-007, DEC-012 |
| Enregistrer le choix du destinataire | existing | `r4t_notify.options:record_choice` | Destinataire | proposerOptionsRemise | DEC-010 |
| Engager un colis (trajet promis) | proposed | à construire | Expéditeur, Automate (tâche planifiée) | calculerDateLimite, resoudreFlotte | DEC-001, DEC-003 |
| Valider une replanification de flotte | proposed | à construire | Tour de contrôle | matriceImpact, resoudreFlotte, reviserCroyance | DEC-005 |
| Proposer un créneau au destinataire | proposed | à construire | Tour de contrôle, Automate (tâche planifiée) | proposerOptionsRemise, resoudreFlotte | DEC-010, DEC-011 |
| Confirmer un relais camion-à-camion | proposed | à construire | Chauffeur, Partenaire / relais | — | — |
| Poser une question | proposed | à construire | Tour de contrôle, Support, Agent IA (Foundry, conseil seulement) | routerConfiance | — |
| Répondre à une question | proposed | à construire | Tour de contrôle, Support, Responsable d'atelier / dépôt | — | — |
| Réviser une croyance | proposed | à construire | Automate (tâche planifiée), Agent IA (Foundry, conseil seulement) | reviserCroyance, inspecterEmballage | — |

### Fonctions

| Fonction | Statut | Module | Décisions |
|---|---|---|---|
| Date limite contractuelle | existing | `r4t_rules.deadline.compute_deadline` | DEC-001 |
| Catégorie SLA | existing | `r4t_rules.deadline.categorize` | DEC-001 |
| Indemnité de retard | existing | `r4t_rules.indemnity.evaluate_indemnity` | DEC-002 |
| Exposition financière | existing | `r4t_rules.indemnity.estimate_exposure` | DEC-002 |
| Risque de dépassement (FR-013) | existing | `r4t_rules.alerts.assess_deadline_risks` | DEC-001 |
| Colis non enlevés (FR-004) | existing | `r4t_rules.alerts.unpicked_parcels` | — |
| Conformité SLA mensuelle (FR-023) | existing | `r4t_rules.compliance.monthly_compliance` | DEC-001, DEC-002 |
| Qualifier un imprévu | existing | `r4t_ai.decisions.DecisionService.qualify_incident` | DEC-004 |
| Trier un message client | existing | `r4t_ai.decisions.DecisionService.classify_claim` | DEC-006 |
| Garde avant envoi | existing | `r4t_ai.decisions.DecisionService.guard_reply` | DEC-007, DEC-012 |
| Perception d'une photo de colis | existing | `r4t_ai.decisions.DecisionService.inspect_packaging` | DEC-009 |
| Aiguillage par confiance | existing | `r4t_ai.decisions.route_confidence` | DEC-004, DEC-006 |
| Motif d'échec en texte libre | existing | `r4t_notify.events.outcome_from_legacy_comment` | DEC-008 |
| Notifications après tentative | existing | `r4t_notify.rules.plan_attempt` | DEC-011 |
| Notifications de changement d'arrivée | existing | `r4t_notify.rules.plan_eta_change` | DEC-011 |
| Notifications de prévision | existing | `r4t_notify.rules.plan_forecast_change` | DEC-011 |
| Options proposées au destinataire | existing | `r4t_notify.options.propose_options` | DEC-010 |
| Choix du canal (liste blanche) | existing | `r4t_notify.recipients.choose_channel` | DEC-011 |
| Évaluer un scénario de réseau | existing | `r4t_network.calculator.evaluate` | — |
| Comparer des scénarios de réseau | existing | `r4t_network.calculator.compare` | — |
| Dépôt de réception attendu | existing | `parcel_core.journey.receipt_destination` | — |
| Progression du colis | existing | `parcel_core.journey.progress` | — |
| Fondement d'un retard | existing | `parcel_core.journey.delay_basis` | DEC-001 |
| DEC-001 appliquée à la prise en charge | existing | `parcel_core.contract.apply_at_pickup` | DEC-001 |
| Ruptures de garde « où est le colis ? » | existing | `r4t_rules.custody.custody_gaps` | — |
| Alertes de la tour de contrôle | existing | `parcel_core.contract.tower_alerts` | DEC-001 |
| Matrice d'impact | planned | `r4t_ai.impact` (branche `feat/matrice-impact`) | DEC-004, DEC-005 |
| Révision des croyances | planned | `r4t_belief` (branche `feat/croyance-colis`) | — |
| Solveur de flotte avec relais | planned | `r4t_fleet` (branche `feat/solveur-flotte`) | DEC-003, DEC-005, DEC-013 |

<!-- FIN GENERE -->
