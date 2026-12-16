# Relation client et après-vente — P14 à P16

> Cible MOA/MOE 0.1. Lire le [socle commun](socle-commun.md). Une réponse bien rédigée ne constitue ni une résolution ni un paiement.

<a id="p14"></a>
## P14 — Suivi proactif et information client

**BG-P14-001 / MOA.** Donner une information utile avant la demande : dernier fait, incertitude, engagement et prochaine action. Pilote : responsable expérience client ; exploitation fournit les faits.

**Existant / écart.** Projection Tracking filtrée, profils fictifs et alerte après bouchon simulé exercés localement. Pas de canal externe ou de recette cloud de l'ensemble démontrés. Sources : FR-014 à 016/024/027, DEC-011/013/014, guide technique.

**Entrée → sortie.** Événement autorisé, ETA et engagement → vue actualisée et notification simulée utile aux seuls destinataires autorisés ; éventuel choix transmis à P10/P12.

**Parcours.** Vérifier identité/périmètre → projeter les faits sans exposer l'interne → afficher fraîcheur et incertitude → détecter un changement significatif sur référence stable → dédupliquer la notification → proposer une action faisable → recueillir le choix → tracer l'accusé. Sans ETA fiable, afficher le manque, pas « tout va bien ».

**États.** Information calculée → à diffuser → diffusée dans le canal simulé → consultée/acquittée si observable. Un clic n'est pas une résolution d'exception.

| Règle | Contenu |
|---|---|
| RG-P14-001 E | Afficher séparément dernier événement prouvé, estimation et engagement initial ; une nouvelle ETA n'efface pas un retard accumulé. |
| RG-P14-002 E | Position de plus de deux minutes : ne plus la présenter comme actuelle. Le seuil de retard de 15 minutes est celui proposé pour la démo, à valider avant généralisation. |
| RG-P14-003 E | Le client voit ses colis, pas les autres arrêts, l'identité du chauffeur ou l'historique brut de géolocalisation. |
| RG-P14-004 E/T | Un rappel n'attend pas le seuil de retard ; une diffusion répétée du même état n'entraîne pas des notifications identiques multiples. |

| Exigence | Règle → recette |
|---|---|
| FR-P14-001 : le suivi doit distinguer fait, estimation et engagement pour chaque dossier autorisé. | RG-P14-001/003 → AC-P14-001 |
| FR-P14-002 : le suivi doit marquer explicitement une position devenue obsolète. | RG-P14-002 → AC-P14-002 |
| FR-P14-003 : le système doit dédupliquer la diffusion d'un même changement à un même destinataire/canal. | RG-P14-004 → AC-P14-003 |

**MOE.** Projection Tracking alimentée par événements durables ; outbox pour diffusion, politique de destinataires et journaux minimisés. L'échec du canal est visible avec reprise sans doublon. L'IA reformule seulement des faits filtrés et ne choisit pas seule une nouvelle date.

**Recette.** AC-P14-001 : étant donné une ETA repoussée et un engagement initial, quand le client autorisé consulte, alors les deux références restent distinctes sans autres colis. AC-P14-002 : étant donné une position vieille de trois minutes, quand la vue s'affiche, alors elle est marquée ancienne. AC-P14-003 : étant donné dix relectures du même événement, quand la diffusion simulée s'exécute, alors une seule notification correspondante est enregistrée.

**Mesure / incrément.** Contacts « où est mon colis » / 100 colis ; notifications actionnables / notifications ; fraîcheur de projection. Démo : notification simulée avec cause, prochaine action et incertitude. Arbitrages A05 et mesure de bout en bout de la latence.

<a id="p15"></a>
## P15 — Réclamations et support

**BG-P15-001 / MOA.** Résoudre une demande ou transmettre un dossier exploitable avec responsable et échéance, sans obliger le client à reconstruire les preuves détenues par Box Radar. Pilote : responsable support ; agent instruit ; exploitation enquête ; finance décide P16.

**Existant / écart actualisé.** Au-delà des assistants `workflow.py`, `src/operations/claims.py` implémente l'instruction persistante d'une réclamation de retard : responsable, échéance, faits, revue par acteur distinct, communication simulée, confirmation du demandeur et clôture du seul volet factuel sous garde-fous. `tests/unit/test_claim_cases.py` exerce localement ce cycle et les projections autorisées. Ce périmètre ne couvre ni tous les motifs, ni un canal externe, ni une instruction financière achevée. **Codé et exercé localement ; parcours cloud non attesté ici.** Le corpus des 46 mails autorisés/étiquetés n'est pas évalué par ces cas synthétiques ; **AC-035 reste non évalué**, même si une classification réussit. Voir les [limites de mesure et la recette bornée](README.md#recette-bornée-pour-un-petit-parcours-complet).

**Entrée → sortie.** Message entrant fictif autorisé, identité, colis et éventuelles pièces → réponse factuelle et résolution confirmée, ou instruction humaine complète. Une demande d'information n'est pas nécessairement une réclamation contractuelle.

**Parcours nominal.** Recevoir et conserver la référence du message → vérifier l'identité et le droit d'accès → accuser réception dans le canal simulé → rattacher au dossier existant ou ouvrir un numéro → classifier motif/urgence → vérifier recevabilité sans rejet juridique automatique → réunir faits et pièces → affecter l'enquête et l'échéance → préparer une réponse citée → faire décider si nécessaire → passer à P16/P12/P22 → attendre le résultat réel/simulé confirmé → communiquer → clôturer selon motif vérifiable. Contestation ou nouvel élément : réouverture liée, sans effacer la décision.

**États.** Reçu → identité/rattachement à confirmer → ouvert → attente client/attente interne/enquête → proposition → décision requise → résolution en exécution → réponse transmise → clos ; rouvert si contestation. Un changement d'attente conserve motif et responsable ; l'effet sur les délais reste à arbitrer.

| Règle | Contenu |
|---|---|
| RG-P15-001 T | Demandeur, destinataire de la réponse et bénéficiaire d'une indemnité peuvent être différents ; chacun doit être autorisé pour son action. |
| RG-P15-002 T | Dédupliquer les messages par identifiant de canal ; proposer, sans fusion aveugle, le rattachement de plusieurs messages/colis à un même incident. |
| RG-P15-003 E | Une contradiction fait l'objet d'une revue humaine, sans accusation de fraude. Faits, allégations et règles documentaires restent séparés. |
| RG-P15-004 E | Une promesse de remboursement exige la revue prévue ; le seuil de calcul DEC-002 au-delà de 20 € ne dispense pas de la garde avant réponse. Le seuil lui-même reste à valider contractuellement. |
| RG-P15-005 E/T | Aucune décision automatique de perte/avarie ; les pièces manquantes produisent une demande ciblée et un responsable, pas un refus automatique. |
| RG-P15-006 T | « Brouillon produit » et « réponse envoyée » ne ferment pas une action encore en attente ; la clôture cite son résultat ou le motif explicite d'abandon validé. |

| Exigence | Règle → recette |
|---|---|
| FR-P15-001 : le système doit ouvrir ou rattacher un dossier durable avant son instruction. | RG-P15-001/002 → AC-P15-001 |
| FR-P15-002 : le système doit produire une proposition distinguant faits sourcés et contradictions à examiner. | RG-P15-003/005 → AC-P15-002 |
| FR-P15-003 : le système doit bloquer une réponse portant une promesse financière non approuvée. | RG-P15-004 → AC-P15-003 |
| FR-P15-004 : le système doit refuser la clôture comme résolu tant que la résolution annoncée n'est pas confirmée. | RG-P15-006 → AC-P15-004 |

**MOE / données.** La cible décrit `ClaimCase`, messages et pièces privées, liens ParcelRef, motif, éligibilité à instruire, tâches, échéances, décisions et historique. L'incrément de retard réutilise la demande existante et les modèles persistants `ClaimInstruction`/`ClaimCommand` de `src/parcel_core/database.py` ; il ne réalise pas tout ce modèle de support multicanal. L'adaptateur de canal ne doit pas nécessiter l'accès à une boîte réelle pour la démo : import explicite de messages fictifs autorisés possible. Les 46 mails historiques ne sont pas remplacés par des exemples synthétiques présentés comme leur évaluation.

**MOE / interfaces et défaillances.** Lire les preuves par un fournisseur métier autorisé, jamais celles injectées sans contrôle dans la requête ; réutiliser `/ai` pour les seuls assistants si disponible. P16 prend en charge les indemnités, P12 les retours, P22 les écarts. Message ingéré mais IA indisponible : dossier en instruction humaine. Envoi échoué : conserver « non transmis ». Concurrence d'agents humains : version attendue, pas écrasement du dernier avis.

**Recette.** AC-P15-001 : étant donné un message importé deux fois avec le même ID, quand l'import s'exécute, alors un seul message durable est lié au dossier. AC-P15-002 : étant donné « colis cassé » et une preuve de non-prise en charge, quand la proposition est produite, alors la contradiction est exposée sans accusation. AC-P15-003 : étant donné un brouillon promettant un remboursement sans décision autorisée, quand la transmission est demandée, alors elle est bloquée. AC-P15-004 : étant donné un retour promis mais non reçu, quand la clôture comme résolu est demandée, alors elle est refusée.

**Mesure / incrément borné.** Délai de première action et de résolution ; dossiers rouverts / dossiers clos ; résolutions confirmées / clôtures ; classification correcte sur corpus humain distinct du corpus d'entraînement. Parcours codé à recetter en ligne : **réclamation de retard fictive avec dossier, instruction, revue distincte et réponse factuelle confirmée**, sans paiement. Si la résolution n'est pas confirmée, montrer la transmission humaine avec pièces manquantes, responsable et échéance ; ne pas afficher le dossier comme résolu. Arbitrages A01/A03/A04/A05, délais de relance et règles de réouverture. AC-011 historique n'est pas attesté ici ; AC-035 n'est pas évalué par `replay_claims`.

<a id="p16"></a>
## P16 — Indemnisation, avoirs et sinistres

**BG-P16-001 / MOA.** Proposer puis exécuter une réparation autorisée, calculable et rapprochable, sans confondre transport, marchandise et geste commercial. Pilote : finance/sinistres ; support constitue ; expertise contrat tranche les cas ambigus.

**Existant / écart actualisé.** DEC-001/002/008 et AC-014 à 018 posent des exemples, avec hypothèses. `src/operations/claim_advisory.py` produit désormais un **avis consultatif** lié au dossier, distinguant faits serveur, entrées hypothétiques, données manquantes et règle appliquée ; `tests/unit/test_claim_advisory.py` couvre cet incrément exercé localement. L'exposition pédagogique SLA du chargement reste distincte. Un avis incomplet ou conditionnel n'est ni une éligibilité opposable, ni un accord, ni un ordre, ni un paiement. **Avis codé ; circuit financier complet absent et recette cloud non attestée ici.** La clôture factuelle P15 ne clôt pas ce volet financier.

**Entrée → sortie.** Dossier P15, faits datés, contrat/barème applicables, profil client, prix et bénéficiaire autorisé → proposition justifiée, approbation ou refus motivé, puis exécution simulée rapprochée P21.

**Parcours.** Identifier le régime → vérifier données et recevabilité → déterminer dates et exclusions avec preuve → calculer par règle versionnée → distinguer remboursement transport/sinistre/geste → vérifier cumul et antécédents → faire approuver selon délégation → transmettre l'ordre simulé → rapprocher accusé et montant → informer P15. Données insuffisantes ou contestation : instruction humaine, jamais montant zéro présenté comme refus.

**États.** À instruire → calculable/incomplet → calculé → à approuver → approuvé/refusé motivé → exécution en attente → exécuté → rapproché. Une décision corrigée produit une opération compensatrice, pas suppression.

| Règle | Contenu |
|---|---|
| RG-P16-001 E | Calcul déterministe selon version applicable et faits prouvés ; aucune exclusion SLA déduite du seul incident. |
| RG-P16-002 E/A | Taux, plafonds, délais, non-cumul et seuil de 20 € sont à confirmer dans leur champ contractuel ; ne pas généraliser les exemples C2C/B2C. |
| RG-P16-003 T | Unité monétaire, base et arrondi sont explicites ; aucun double paiement pour la même décision et le même poste. |
| RG-P16-004 T | Calcul, décision, ordre et paiement/avoir confirmé sont distincts ; un résultat conditionnel ne crée aucun droit acquis. |

| Exigence | Règle → recette |
|---|---|
| FR-P16-001 : le moteur doit restituer les données et la règle expliquant le montant ou l'impossibilité de calcul. | RG-P16-001/002 → AC-P16-001 |
| FR-P16-002 : le système doit empêcher une seconde exécution de la même décision financière. | RG-P16-003 → AC-P16-002 |
| FR-P16-003 : le système doit conserver l'état « en attente d'exécution » avant confirmation financière. | RG-P16-004 → AC-P16-003 |

**MOE.** Moteur contrat/calendrier, décision et approbation séparées ; Money décimal ; lien vers facture/avoir P21, pas de coordonnées bancaires dans les prompts. Règles manquantes = « à instruire ». Aucun branchement réel au paiement dans le premier incrément.

**Recette.** AC-P16-001 : étant donné un prix de transport absent, quand le calcul est demandé, alors il est non calculable avec le champ manquant, pas 0 €. AC-P16-002 : étant donné un ordre simulé déjà exécuté, quand le même ordre est rejoué, alors aucun second montant n'est enregistré. AC-P16-003 : étant donné une approbation sans confirmation de l'exécutant financier, quand le dossier est consulté, alors il n'est pas affiché payé.

**Mesure / incrément.** Calculs corrigés / calculs revus ; délai de décision ; écarts montant approuvé/exécuté. Démo bornée actuelle : **avis incomplet ou conditionnel explicitement étiqueté**, sans approbation financière ni registre de paiements présenté comme réalisé. L'approbation, l'exécution et le rapprochement de la cible ci-dessus ne sont pas revendiqués comme implémentés. Arbitrages A01/A03/A04.
