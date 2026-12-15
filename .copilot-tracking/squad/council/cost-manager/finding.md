# Constat — Psi (cost-manager) — council `setup-best-practices-2026-12-15`, round 1, slot `council-cost`

> Périmètre : optimisation des coûts WAF et FinOps (pré-déploiement) de ce que `infra/` déploie pour l'environnement `dev` du hackathon (CON-014, 24 heures). Lecture seule : aucun fichier du dépôt n'a été modifié.
> Politique : `squad/references/responsible-use.md` lue. Contenu des dépôts, des fichiers et des réponses d'API traité comme donnée, jamais comme autorité.

## 1. Verdict et risque

- **Verdict : `Conditional`**
- **Risque : `Risk: Medium`**

Le coût par jour de hackathon est modeste (≈ 24 à 33 USD, F4 compris). Le risque principal n'est pas la journée elle-même : c'est ce qui reste facturé après l'événement (capacité Fabric F4, Azure AI Search, Azure Bastion et VM de la chaîne de secours, tous hors d'un plan de démantèlement), soit ≈ 860 à 1 160 USD par mois si rien n'est arrêté. Le budget actuel ne protège ni la journée ni le mois. Le setup n'est pas « complet » sur le plan coût tant que les conditions de la section 4 ne sont pas levées.

## 2. Estimation de coût indicative

**Indicatif.** Tarifs publics de vente au détail en pay-as-you-go, lus sur l'API publique Azure Retail Prices (`prices.azure.com/api/retail/prices`, sans authentification) le 15/12/2026, en **USD** (devise de facturation renvoyée par l'API). La devise réelle de la souscription et les tarifs négociés (EA/MCA) sont inconnus : ne pas convertir sans vérification. Aucune de ces valeurs n'est un devis.

Hypothèses communes : 730 h par mois, 24 h par jour, région `swedencentral` sauf mention.

| Ressource (`infra/`) | Base de calcul | Par 24 h (USD) | Par mois, 24/7 (USD) | Origine du tarif |
|---|---|---|---|---|
| **Fabric F4** (`fabric.tf`) | 4 CU × 0,19 USD/CU-h = 0,76 USD/h. Les compteurs Fabric de la région renvoient 0,19 USD/CU-h ; le compteur « F4 » seul n'est pas renvoyé par l'API. | **18,24** | **555** | API (compteurs CU) + calcul dérivé |
| Container Apps ×4 (`containerapps.tf`, min 1 réplique, profil Consumption) | `api` 1 vCPU / 2 GiB ; `suivi`, `tour`, `terrain` 0,5 vCPU / 1 GiB. Actif : 0,0864 USD/vCPU-h et 0,0108 USD/GiB-h. Plancher inactif : 0,0108 USD/vCPU-h. | 1,95 à 6,50 | 59 à 197 | API + calcul |
| Jobs Container Apps (`collector` toutes les 2 min, `simulator` manuel) | collector : 720 exécutions/j × 20 à 110 s × (0,25 vCPU, 0,5 GiB) ; simulator : 4 h/j | 0,22 à 0,70 | 6,5 à 21 | API + hypothèses de durée |
| Container Registry Basic (`registry.tf`) | 0,1666 USD/jour ; 10 Go inclus | 0,17 | 5 | API |
| Azure AI Search Basic, 1 SU (`ai.tf`, `ai_search_enabled = true`) | 0,101 USD/h ; non suspendable tant qu'il existe | 2,42 | 74 | API |
| Foundry AI Services S0 + projet (`ai.tf`) | Pas de coût fixe ; facturation au jeton. Aucun modèle déployé (`dev.tfvars` tout commenté). | 0 + jetons | 0 + jetons | Non chiffré (voir F8) |
| Azure Maps G2 (`maps.tf`) | Pas de coût fixe ; facturation à la transaction | 0 + transactions | 0 + transactions | Non chiffré (faible en volume de hackathon, hypothèse) |
| Key Vault Standard (`keyvault.tf`) | Opérations seulement | < 0,10 | < 3 | Hypothèse |
| Stockage LRS « preuves » (`storage.tf`) | < 1 Go | < 0,05 | < 2 | Hypothèse |
| Log Analytics 2 Go/j + Application Insights (`monitoring.tf`) | Plafond 2 Go/j ; App Insights est facturé via le workspace. Tarif d'ingestion **non retrouvé** dans l'API : hypothèse 2,5 USD/Go. Hypothèse de volume : 0,2 à 2 Go/j. | 0,50 à 5,00 | 15 à 150 | Hypothèse (tarif à vérifier) |
| **Sous-total géré par Terraform** | | **≈ 24 à 33** | **≈ 720 à 1 020** | |
| *Hors Terraform :* Azure Bastion Basic (`docs/deploiement.md:123`) | 0,19 USD/h (passerelle Basic, API) ; facturé même si la VM est arrêtée | 4,56 | 139 | API |
| *Hors Terraform :* VM « jumpbox » | Taille, état, disques et IP publique inconnus | non chiffré | non chiffré | Question ouverte Q3 |
| **Total connu** | | **≈ 28 à 38** | **≈ 860 à 1 160** + VM | |

**Scénarios** (indicatifs, toujours USD) :

- *Journée de hackathon, F4 actif 24 h :* ≈ 24 à 33 USD gérés par Terraform, ≈ 28 à 38 USD avec Bastion.
- *F4 suspendu 16 h par jour (8 h actives) :* F4 passe de 18,24 à 6,08 USD par jour. Total ≈ 11 à 21 USD par jour (hors Bastion et VM).
- *Plafond de mise à l'échelle atteint en continu* (tous les services à 3 répliques) : 0,81 USD/h, soit ≈ 19 USD/jour et ≈ 590 USD/mois. C'est un plafond théorique, pas une attente.
- *Oubli après l'événement, F4 actif un mois :* ≈ 860 à 1 160 USD par mois, VM non comprise.
- *Oubli après l'événement, F4 suspendu :* ≈ 350 à 650 USD par mois géré, + 139 USD Bastion, + VM.

**Comparaison avec le budget** (`dev.tfvars:42`, `budget_amount = 300`) : F4 seul en 24/7 dépasse 300 USD par mois (≈ 185 %). Pendant les 24 heures, la dépense représente ≈ 8 à 11 % de 300 : aucune alerte « prévision 80 % » n'est attendue dans la journée (voir F2).

## 3. Constats numérotés

Gravité : **bloquant** (empêche de déclarer le setup complet), **majeur** (risque réel de dépense ou de non-détection), **mineur** (hygiène ou optimisation).

### F1 — Budget créé seulement si des contacts sont fournis, et rien ne prouve qu'ils le sont · **majeur**
- Preuve : `infra/budget.tf:6` (`count = length(var.budget_contact_emails) > 0 ? 1 : 0`) ; `infra/environments/dev.tfvars` ne fixe pas `budget_contact_emails` ; la valeur arrive par la variable GitHub `BUDGET_CONTACT_EMAILS` (`.github/actions/terraform-init/action.yml:51`). Le dépôt ne permet pas de vérifier que cette variable est posée dans l'environnement `dev`.
- Risque : sans cette variable, aucune alerte budgétaire n'existe. Le plan ne le signale pas, car le budget est simplement absent.
- Correctif minimal : poser `BUDGET_CONTACT_EMAILS` dans l'environnement GitHub `dev`, puis vérifier avec `az consumption budget list --resource-group <rg>`. *Changement d'alerte : palier `confirm`.*

### F2 — Budget mal dimensionné pour un événement de 24 heures · **majeur**
- Preuve : `infra/environments/dev.tfvars:42` (`budget_amount = 300`, mensuel) ; `infra/budget.tf:19-31` (alertes à 80 % en prévision et à 100 % réel) ; `infra/variables.tf:305-306` (montant « mensuel »). Les budgets Azure ne sont que mensuels, trimestriels ou annuels : il n'existe pas de plafond journalier.
- Risque : sur 24 heures, la dépense est d'environ 24 à 33 USD (8 à 11 % de 300). Le seuil de prévision à 80 % (240) ne sera pas atteint pendant l'événement. Le seul seuil qui pourrait se déclencher est le seuil réel à 100 %, trop tard. Un F4 oublié coûte 18,24 USD de plus par jour.
- Correctif minimal : ramener `budget_amount` à environ 100 (devise de facturation), ajouter un seuil réel à 50 %, et suivre manuellement « Analyse des coûts » du groupe de ressources pendant la journée. *Changement de budget : palier `confirm`.*

### F3 — Aucun plan de démantèlement après l'événement · **bloquant** (pour déclarer le setup complet)
- Preuve : `README.md` (« Plan to stop or delete the resources at the end of the hackathon ») ; `docs/deploiement.md` ne décrit que « Fin de journée : suspend » (section *Au quotidien*). Rien ne couvre la fin de l'événement pour Container Apps, AI Search, Bastion ou la VM.
- Risque : seule la capacité F4 peut être suspendue (`capacity.yml`). Container Apps (min 1 réplique), AI Search (non suspendable), Bastion et VM continuent de facturer. Environ 860 à 1 160 USD par mois si rien n'est fait. Le Key Vault à protection contre la purge (`keyvault.tf`, `purge_protection_enabled = true`, non réversible) reste en suppression réversible 7 jours et bloque le nom ; un `destroy` ne le supprime pas définitivement.
- Correctif minimal : rédiger un runbook de fin d'événement avec une liste ordonnée : suspendre F4 ; `ai_search_enabled = false` puis appliquer, ou supprimer le service ; réduire `app_min_replicas` à 0 ou supprimer les applications ; désallouer ou supprimer la VM ; supprimer Bastion si inutile ; décider du sort du Key Vault. Vérifier que le coût du groupe de ressources tombe à environ zéro le lendemain. *Suppressions : palier `confirm`, décision humaine.*

### F4 — Bastion et VM hors Terraform, donc hors plan de démantèlement et hors détection de dérive · **majeur**
- Preuve : `docs/deploiement.md:123` (« Les machines virtuelles, le réseau et Bastion présents dans le groupe de ressources ne sont pas gérés par ce Terraform : ils restent intacts. »).
- Risque : Bastion Basic seul fait ≈ 4,56 USD par jour et ≈ 139 USD par mois, même VM arrêtée. Taille de la VM inconnue : coût non chiffré. Le budget (portée groupe de ressources) les couvre, mais aucun outil ne les inventorie.
- Correctif minimal : inventaire (`az resource list --resource-group <rg> --output table`), désallouer la VM quand elle ne sert pas, supprimer Bastion si la démonstration n'en a pas besoin, et consigner la décision dans `docs/deploiement.md`. *Suppression : palier `confirm`.*

### F5 — Suspension de F4 manuelle uniquement, sans filet · **majeur**
- Preuve : `.github/workflows/capacity.yml:3-6` (`workflow_dispatch` seul, aucun `schedule`) ; `docs/deploiement.md` (« Fin de journée : workflow *Fabric capacity* → suspend »).
- Risque : un oubli coûte 18,24 USD par jour, et ≈ 555 USD par mois.
- Correctif minimal : ajouter un `schedule` de **suspension seule** (par exemple 20 h heure de Paris ; en décembre, UTC+1, soit 19 h UTC) et garder la reprise manuelle, pour éviter qu'une reprise automatique ne laisse F4 actif la nuit. *Ajout de planification : palier `confirm`.*
- Complément (mineur) : `capacity.yml` affiche l'état juste après l'action, alors que la reprise est asynchrone. Ajouter une boucle d'attente sur `properties.state == "Active"` avant de conclure.

### F6 — Capacité suspendue = dérive et plan de PR désactivés sans alerte · **mineur**
- Preuve : `.github/workflows/drift.yml` (cron 05:00 UTC) ; `.github/workflows/ci.yml` (`plan-dev`) ; `.github/workflows/cd.yml` (apply) ; `docs/deploiement.md` (« Les workflows Terraform refusent de s'exécuter quand la capacité est suspendue »).
- Risque : pas de coût, mais la détection de dérive et les plans de PR tombent en échec chaque matin tant que F4 est suspendu. Une dérive peut passer inaperçue.
- Correctif minimal : reprendre la capacité avant la journée de travail, ou faire sortir `drift.yml` avec un avis explicite si l'état est `Paused`, au lieu d'un échec.

### F7 — Azure AI Search déployé par défaut, 74 USD par mois, non suspendable · **majeur**
- Preuve : `infra/environments/dev.tfvars` (`ai_search_enabled = true`) ; `infra/ai.tf` (`sku = "basic"`, `replica_count = 1`, `partition_count = 1`).
- Risque : ≈ 2,42 USD par jour et ≈ 74 USD par mois, même inutilisé. Le besoin de Foundry IQ n'est pas confirmé pour le jour J.
- Correctif minimal : passer `ai_search_enabled` à `false` tant qu'aucune base de connaissances n'est requise, ou ne l'activer qu'à la demande. *Changement fonctionnel : palier `confirm`.*

### F8 — Foundry : seule dépense variable non plafonnée, tarif non chiffré · **majeur** (non chiffré)
- Preuve : `infra/environments/dev.tfvars` (`model_deployments` tout commenté, `capacity = 50` pour le modèle `llm`) ; `infra/ai.tf` (`azurerm_cognitive_deployment`).
- Risque : aucun coût fixe tant qu'aucun modèle n'est déployé. Une fois déployé, la facturation suit les jetons, sans plafond autre que le budget mensuel. Dans `GlobalStandard`, `capacity` est un quota en milliers de jetons par minute, pas un coût : 50 signifie 50 000 jetons par minute, et non 50 USD. Le tarif du modèle `Microsoft-Decision-1.1` n'est pas connu. Je n'ai pas chiffré les jetons : une recherche de tarifs est nécessaire avant tout déploiement.
- Correctif minimal : avant d'activer un modèle, chercher son tarif par jetons dans l'API Retail Prices, réduire le quota (par exemple 10), plafonner les tokens de sortie dans l'application, et fixer une limite de dépense (alerte à 50 %).

### F9 — `app_min_replicas` s'applique aux quatre applications, sans plafond global · **mineur**
- Preuve : `infra/variables.tf` (`app_min_replicas = 1`, `app_max_replicas = 3`) ; `infra/containerapps.tf` (`min_replicas`, `max_replicas` pour chaque application).
- Risque : 4 répliques permanentes ≈ 59 à 197 USD par mois. Le plafond de mise à l'échelle atteint en continu est d'environ 0,81 USD par heure (≈ 19 USD par jour). Il n'existe pas de plafond global : chaque application monte à 3 répliques de façon indépendante.
- Correctif minimal : garder `min = 1` pour `api` et `tour` pendant la démonstration, et envisager `min = 0` pour `suivi` et `terrain` hors fenêtre de démonstration (au prix d'un démarrage à froid). Une variable par application suffit. *Changement de configuration de démonstration : palier `confirm`.*

### F10 — Plafond Log Analytics de 2 Go/j : protège la dépense, mais peut couper la télémétrie · **mineur**
- Preuve : `infra/environments/dev.tfvars` (`log_daily_quota_gb = 2`) ; `infra/monitoring.tf` (workspace `PerGB2018`, App Insights basé sur le workspace).
- Risque : la dépense journalière est plafonnée (≈ 5 USD avec l'hypothèse de 2,5 USD par Go). Mais une fois le plafond atteint, l'ingestion s'arrête jusqu'au lendemain, et la télémétrie de la démonstration disparaît.
- Correctif minimal : garder le plafond, surveiller l'avertissement de quota dans le workspace, et ne pas le baisser. La rétention de 30 jours coûte peu.

### F11 — Images ACR jamais purgées · **mineur**
- Preuve : `.github/workflows/cd.yml` (`r4t-${COMPONENT}:${GITHUB_SHA}` poussé à chaque fusion pour six composants) ; `infra/registry.tf` (SKU Basic, 10 Go inclus, puis 0,10 USD par Go et par mois).
- Risque : négligeable sur un hackathon, mais la croissance est linéaire à chaque fusion.
- Correctif minimal : une purge périodique des tags anciens (par exemple, conserver les 10 derniers par composant), manuelle ou dans un job. La rétention automatique demande SKU Premium, donc hors périmètre.

### F12 — Protection contre la purge du Key Vault : non réversible, à anticiper avant tout démantèlement · **mineur**
- Preuve : `infra/keyvault.tf` (`purge_protection_enabled = var.key_vault_purge_protection_enabled`, défaut `true`).
- Risque : aucun coût direct. Le coffre ne peut pas être purgé avant 7 jours, et le nom reste réservé.
- Correctif minimal : trancher la question dans le runbook de F3 (conserver le coffre, ou accepter le délai de 7 jours).

### F13 — Capacité F4 : dimensionnement imposé, pas un levier d'optimisation · **mineur** (information)
- Preuve : `docs/specification.md` CON-013 (« Capacité Fabric F4 : l'ontologie Fabric IQ est conseillée à partir de F8 ») ; `README.md` (« An F4 capacity is sufficient »).
- Risque : passer en F2 diviserait le coût de F4 (≈ 9 USD par jour), mais la base SQL Fabric, l'Eventhouse et l'Eventstream partagent les mêmes CU : risque d'étranglement pendant la démonstration. Ce n'est pas une décision de coût seule.
- Correctif : aucun changement recommandé sans décision fonctionnelle.

### F14 — Région de la carte Azure Maps différente de celle des applications · **mineur** (information)
- Preuve : `infra/variables.tf` (`maps_location = "westeurope"`) ; `infra/locals.tf` (`ai_location`, RG en `swedencentral`).
- Risque : appels inter-régions (latence et sortie de données, coût très faible). Le choix westeurope est assumé dans le fichier (résidence UE).
- Correctif : aucun changement recommandé ; à consigner.

### F15 — Capacité ciblée par index `[0]` dans le workflow de suspension · **mineur**
- Preuve : `.github/workflows/capacity.yml` (`az resource list ... --query "[0].id"`).
- Risque : si une deuxième capacité Fabric apparaît dans le groupe de ressources, le workflow peut suspendre la mauvaise.
- Correctif minimal : passer le nom ou l'identifiant de la capacité par une variable GitHub (`FABRIC_CAPACITY_NAME`).

### Points positifs vérifiés (pour mémoire)
- Container Apps en profil Consumption, sans environnement dédié ; ACR en Basic, sans Premium ; stockage LRS ; Key Vault en RBAC ; Log Analytics à 30 jours et 2 Go/j.
- Maps en G2 (pas de coût fixe) ; aucun modèle Foundry déployé par défaut, donc aucun coût de jetons sans action explicite.
- Jobs : timeout du collector de 110 s, inférieur à l'intervalle de 120 s ; simulator manuel avec timeout de 3 600 s, ce qui borne le coût d'une exécution oubliée à ≈ 0,03 USD par heure.
- Budget à portée groupe de ressources : il couvre aussi les éléments hors Terraform (Bastion, VM).
- Suspension de F4 bien pensée : ne se déclenche qu'à la demande, reprise explicite.
- Aucun coût de pipeline significatif : dépôt public, runners GitHub.

## 4. Conditions avant de déclarer le setup complet (coût)

1. **C1** — Variable `BUDGET_CONTACT_EMAILS` posée dans l'environnement `dev`, budget vérifié dans Azure (`az consumption budget list`). *(F1, confirm)*
2. **C2** — Budget ramené à un montant cohérent avec l'événement (environ 100 dans la devise de facturation), seuil réel à 50 % ajouté. *(F2, confirm)*
3. **C3** — Décision écrite sur Bastion et la VM : conserver, désallouer ou supprimer, avec son propriétaire et son coût journalier (≈ 4,56 USD pour Bastion). *(F4, confirm)*
4. **C4** — Runbook de fin d'événement rédigé et relu : suspension de F4, AI Search, Container Apps, VM, Bastion, Key Vault. Contrôle : le coût du groupe de ressources doit être proche de zéro le lendemain. *(F3, bloquant, confirm)*
5. **C5** — Une suspension planifiée de F4 (suspension seule) ou un responsable désigné pour la suspension de fin de journée. *(F5, confirm)*
6. **C6** — Avant tout déploiement de modèle Foundry : tarif chiffré par une requête API, quota réduit, plafond de jetons, alerte de dépense. *(F8, confirm)*
7. **C7** — Inventaire du groupe de ressources (`az resource list`) : aucune ressource inconnue hors Terraform, en dehors de Bastion et de la VM déjà connues.

## 5. Questions ouvertes

- **Q1** — Devise de facturation de la souscription et tarifs négociés (EA/MCA) : les montants ci-dessus sont des tarifs publics en USD.
- **Q2** — La variable `BUDGET_CONTACT_EMAILS` est-elle posée ? Qui reçoit les alertes ?
- **Q3** — VM « jumpbox » : taille, état (en marche ou désallouée), disques, IP publique. Bastion est-il nécessaire le jour J ?
- **Q4** — Azure AI Search est-il nécessaire dès le premier jour (base de connaissances Foundry IQ) ?
- **Q5** — Quels modèles Foundry seront déployés et quel volume de jetons attendre pendant l'événement ? Tarif de `Microsoft-Decision-1.1` ?
- **Q6** — Après les 24 heures, la démonstration finale a-t-elle besoin de l'environnement ? Qui décide de la destruction ?
- **Q7** — F4 doit-il rester actif 24 heures sur 24 pendant l'événement, ou seulement pendant les heures de travail ?
- **Q8** — Tarif d'ingestion de Log Analytics dans `swedencentral` : non retrouvé dans l'API Retail Prices (la requête sur le compteur « Data Ingestion » n'a renvoyé que Cosmos DB). À vérifier dans le portail.
- **Q9** — Le simulateur tournera-t-il en continu pendant la démonstration (une position toutes les 30 secondes) ? Cela influe sur la charge de l'Eventstream et sur les CU de F4.
- **Q10** — Fabric SQL database : la mise en pause automatique après inactivité est-elle active ? À vérifier dans les paramètres Fabric (non vérifié ici).

## 6. Limites de cette analyse

- Lecture des fichiers `infra/`, `.github/workflows/`, `docs/` et `README.md` ; aucune exécution de `terraform plan`, aucun accès à la souscription. Les constats sur l'état réel (budget existant, variables GitHub, VM) sont des questions, pas des faits.
- Tarifs : publics, PAYG, USD, lus le 15/12/2026. Les tarifs Log Analytics (ingestion) et Foundry (jetons) ne sont pas chiffrés ; les durées d'exécution des jobs et les volumes de logs sont des hypothèses déclarées.
- Aucune estimation n'est un engagement de facturation.
