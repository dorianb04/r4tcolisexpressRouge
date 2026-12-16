# Récit de la démonstration — « Opération Blizzard »

> Storyboard de la démonstration finale (décision D-011). Il fusionne le brouillon de l'équipe (fil rouge, parcours du colis, questions du client) avec le récit proposé dans la spécification (`docs/specification.md`).
> Statut : **validé le 15/12/2026** (héroïne, fil rouge, robotique en perspective, suivi en temps réel). Durée de référence : 5 minutes, à ajuster au format confirmé par les coachs.

## Principe

**Le récit est aussi notre test de bout en bout.** Chaque scène s'appuie sur des critères d'acceptation de la spécification. Aucun chiffre n'est saisi à la main, et les personnages sont fictifs.

## Le fil rouge (brouillon de l'équipe)

1. **Problématique**
2. **Solution**
3. **Implémentation via Copilot**

Ces trois actes sont encadrés d'une **accroche** et d'un **impact**.

## L'héroïne

**« Le colis de Léa ».** Jeanne, à Tours, envoie à sa petite-fille Léa, à Lyon, son cadeau de Noël : un gros colis de 50 × 40 × 30 cm. Ces personnages sont fictifs et le colis est créé dans notre environnement avec les procédures existantes.

Pourquoi ce choix :

- **Un enjeu humain immédiat :** le cadeau doit arriver avant Noël.
- **Une vraie tension métier :** c'est un gros colis, donc le contrat ne garantit qu'un délai de 15 jours ouvrés, soit une livraison début janvier, alors que Léa attend le 24 décembre. C'est exactement l'écart entre le contrat et la promesse que les données ont révélé (74 % de gros colis).
- **Un colis comme fil conducteur :** son dossier de preuve relie Jeanne, le dépôt, le chauffeur, le superviseur, Léa et le support.

## Le motif visuel : la ligne de vie du colis, montrée trois fois

Le schéma du brouillon de l'équipe revient dans chaque acte : d'abord gris et plein de questions, puis prouvé à chaque étape, puis annoté par les agents qui l'ont construit. Revoir la même image transformée est ce que le jury retiendra.

**Acte 1 — Ce que Box Radar ne voit pas**

```mermaid
flowchart LR
  A["👵 Jeanne<br/>expéditrice"] --> B["📦 Colis"]
  B -->|"Étiquette ?"| C["🏬 Stockage ?"]
  C -->|"Tri ?"| D["🚚 Camion ?"]
  D -->|"Où va-t-il ?"| E["🎁 Léa<br/>destinataire"]
  E -.->|"Où est mon colis ? Dans quel état ? Qui appeler ?"| S["☎️ Support"]
```

**Acte 2 — Ce que Box Radar voit, prouve et décide**

```mermaid
flowchart LR
  A["👵 Jeanne"] --> B["📦 Colis<br/>✅ étiquette scannée"]
  B --> C["🏬 Dépôt<br/>✅ entrée prouvée"]
  C --> D["🚚 Camion<br/>✅ tournée faisable"]
  D -->|"❄️ imprévu : tournée replanifiée"| E["🎁 Léa<br/>📩 prévenue de la nouvelle date<br/>✅ choisit un point relais"]
  T["🧭 Tour de contrôle des décisions<br/>📍 voit chaque camion en direct"] -.-> C
  T -.-> D
  T -.-> E
```

**Acte 3 — Qui l'a construit :** la même image, chaque étape annotée de l'exigence, du critère d'acceptation et de l'agent qui l'ont produite.

## Les questions du brouillon, et ce que la solution y répond

| Question | Aujourd'hui | Dans la solution | Exigences |
|---|---|---|---|
| Comment j'associe une étiquette à un objet ? | Étiquette imprimée, puis plus rien | Le scan de l'étiquette ouvre la chaîne de garde du colis | FR-001 |
| Comment sont stockés mes colis ? | Personne ne voit les colis qui attendent | Entrées prouvées ; alerte si un colis n'est pas enlevé sous 24 heures | FR-004 |
| Comment je mets mon colis dans mon camion ? | Aucune tournée enregistrée | Tournée faisable : 1 040 kg, 3,65 m³, gabarit des portes | FR-006 |
| Où va mon camion ? | Inconnu | Tournée suivie, imprévus intégrés, date prévisionnelle recalculée | FR-010 à FR-013 |
| 📍 Où est mon colis ? | Il faut écrire au support | Page de suivi : dernier événement prouvé, date prévisionnelle, date contractuelle, et une notification dès que la date change. La position en direct reste l'outil de la tour de contrôle ; une vue destinataire viendra dans un second temps | FR-014, FR-016 |
| 🔎 Dans quel état est mon colis ? | Personne ne peut le dire | Dossier de preuve : scans, photos, décisions | FR-022 |
| ☎️ Comment je contacte le service client ? | Mail sans réponse possible | **On inverse la question : vous n'avez plus besoin de nous contacter, nous vous prévenons avant.** Si un humain est nécessaire, il reçoit le dossier complet. | FR-016, FR-019 |

Le **service client transverse** du brouillon devient la tour de contrôle des décisions : elle suit tout le parcours en continu. Le service client ne disparaît pas, il ne traite plus que ce qui mérite un humain.

## Le déroulé minute par minute

| Temps | Acte | Ce qu'on dit | Ce qu'on montre | Preuves |
|---|---|---|---|---|
| 0:00 – 0:30 | **Accroche** | « Le 14 décembre, 46 clients ont écrit à Box Radar. Personne ne pouvait simplement leur répondre. » Puis : « Voici le colis de Léa. » | Les mails, l'adresse « ne pas répondre » | Boîte mail du client |
| 0:30 – 1:30 | **1. Problématique** | Le contrat promet début janvier, Léa attend le 24 décembre. Box Radar ne voit rien : 276 colis attendent leur enlèvement depuis plus de 24 heures, certains depuis 17 jours ; aucune preuve de passage ; des réclamations impossibles à trancher. | Ligne de vie grise ; les trois questions du client mènent toutes au support | Données de la base |
| 1:30 – 3:30 | **2. Solution** | Le moment « Uber » : sur la carte de la tour de contrôle, tous les camions roulent en direct. Le blizzard arrive, en direct : les tournées touchées passent à l'orange, le système propose une replanification qui redessine les itinéraires et recalcule les heures d'arrivée, et le superviseur valide. La famille de Léa reçoit sa nouvelle date et choisit un point relais. L'IA sait aussi dire non : une réponse qui promettait un remboursement est bloquée, une réclamation incohérente part chez un humain. | Ligne de vie verte ; carte de la tour de contrôle ; page de suivi ; dossier de preuve | AC-009, AC-010, AC-012, AC-013, AC-031 |
| 3:30 – 4:30 | **3. Implémentation via Copilot** | Le métier écrit les décisions, les agents écrivent le code, les tests disent la vérité. L'imprévu est rejoué comme un changement de spécification : agents relancés, tests au vert, décision consignée. | Ligne de vie annotée ; quelques secondes d'accéléré de l'historique des agents ; journal des décisions | FAB-001 à FAB-004 |
| 4:30 – 5:00 | **Impact** | Les chiffres mesurés, une phrase de perspective, puis la phrase de clôture. | Tableau des indicateurs | Indicateurs de la spécification |

**Phrase de perspective (robotique) :** « Demain, qu'un colis soit trié par un humain ou par un robot, il produira le même événement de preuve : notre tour de contrôle est prête. »

**Phrase de clôture :** « Le cadeau de Léa est arrivé, et personne n'a eu besoin d'appeler. Nous n'avons pas écrit une ligne de code : nous avons écrit des décisions, pour Box Radar et pour nos agents. »

## Moment interactif (facultatif)

Un code QR à l'écran ouvre la page de suivi du colis de Léa. Un membre du jury joue la destinataire : il reçoit sur son téléphone la nouvelle date annoncée après le blizzard, puis choisit lui-même le point relais. Pendant ce temps, la salle voit la carte de la tour de contrôle prendre en compte son choix. Cela demande une page accessible depuis un téléphone et un plan B si le réseau ne suit pas.

## Plans B

- **Aucun imprévu pendant la démonstration :** on rejoue l'imprévu reçu plus tôt depuis sa trace, puis on en déclenche un avec notre simulateur, en le disant.
- **Réseau ou service indisponible :** une capture vidéo du fil d'or complet, enregistrée la veille de la restitution.
- **Rejeu hors ligne du colis de Léa :** `python tools/scenario_lea.py --replay docs/demo/lea-fil-dor.json --pace 1` rejoue l'imprévu et tout le fil d'or depuis leur trace, sans réseau ni appel de modèle ; chronologie à projeter dans [`demo/lea-fil-dor.md`](demo/lea-fil-dor.md), mode d'emploi dans [`demo/README.md`](demo/README.md).

## Ce qu'on ne montre pas

- **La robotique humanoïde :** hors du brief et impossible à démontrer en 24 heures. Elle reste une phrase de perspective.
- **Aucune donnée réelle et aucun personnage réel.**

## Répétitions

- Trois rôles : le narrateur, le pilote de la démonstration, le gardien du chronomètre.
- Au moins deux répétitions complètes, chronométrées, dont une avec le plan B.
- Le fil d'or doit passer ses critères d'acceptation avant chaque répétition.
