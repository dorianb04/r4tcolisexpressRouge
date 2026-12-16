# Démonstration : le fil d'or « Le colis de Léa » et son plan B

> Répétition **hors ligne** du fil d'or d'« Opération Blizzard » ([récit](../recit-demonstration.md)), au niveau des moteurs. Généré par [`tools/scenario_lea.py`](../../tools/scenario_lea.py) à partir des faits fictifs de [`tools/scenario_lea/`](../../tools/scenario_lea/).

## Fichiers

| Fichier | Contenu |
|---|---|
| [`lea-fil-dor.md`](lea-fil-dor.md) | Chronologie prête à projeter (diapositive du plan B) : une ligne par étape, avec l'heure, le rôle de l'acteur, la décision, la version de la règle ou du modèle et la preuve, puis l'encadré « Ce que montre ce dossier ». |
| [`lea-fil-dor.json`](lea-fil-dor.json) | Dossier de preuve complet du colis `DEMO-LEA-0001` (FR-022) : événements à deux horodatages, preuves (empreintes SHA-256), décisions (décideur, version, confiance, seuil, résultat, validation humaine), messages simulés, positions simulées, et la trace qui permet de tout rejouer. |
| [`palantir/croyance-zara-360.json`](palantir/croyance-zara-360.json) | Croyance v1 (où est le colis, qui le détient, avec quelle certitude) du colis n° 360 du grand compte Zara, cité dans sa menace de résiliation : événements réels de l'historique puis silence simulé jusqu'au 17/12, anomalie croissante et question au quai de l'entrepôt 6. Généré par [`tools/demo_croyance.py`](../../tools/demo_croyance.py) ; méthode : [croyance colis](../croyance-colis.md). |
| [`palantir/croyance-sans-nouvelles.json`](palantir/croyance-sans-nouvelles.json) | Colis Zara n° 710 muet après une remise non confirmée (simulée) : incertitude à +1 h, +3 h, +5 h, question au quai de Lyon, puis réponse « oui, étagère B » qui rétablit la certitude. |

Ces fichiers sont générés : ne pas les modifier à la main.

## Lancer

Depuis la racine du dépôt, avec un environnement Python 3.12 qui contient `tests/requirements.txt` et chaque `src/*/requirements.txt` (comme la CI) :

```powershell
python tools/scenario_lea.py           # régénère les deux fichiers
python tools/scenario_lea.py --check   # code 1 s'ils sont obsolètes
python -m pytest tests/unit/test_scenario_lea.py -q
```

Horloge figée et identifiants fixes : deux exécutions donnent des fichiers identiques, octet pour octet.

## Ce que cela prouve

- Les **vrais moteurs** du dépôt enchaînent les huit étapes pour le colis de Léa : date limite (`r4t_rules`, mercredi 6 janvier 2027 alors que Léa attend le 24 décembre), risque de dépassement et respect du SLA, notification simulée, options et choix du point relais (`r4t_notify`), seuils de qualification DEC-004 et garde DEC-007 (`r4t_ai.decisions`).
- **Chaque étape produit sa preuve**, et chaque décision est journalisée avec son décideur, sa version, sa confiance, son seuil et son résultat (NFR-008).
- L'imprévu reçu **deux fois** n'est enregistré **qu'une fois** ; la replanification n'est appliquée qu'après l'approbation d'une **version précise**.
- Les messages partent seulement vers `@example.invalid`, par le canal simulé ; une adresse hors liste blanche est bloquée ; aucun message ne cite le camion, la tournée, un chauffeur ou une position (NFR-006, NFR-007).
- Les positions sont **marquées simulées** et la tournée complète se **rejoue à l'identique** depuis la trace (AC-033).

## Ce que cela ne prouve pas

- **Aucun nuage, aucun réseau, aucune base** : un test le vérifie en coupant les sockets.
- **Aucun appel de modèle** : les probabilités de DEC-004 et DEC-007 sont des **fixtures rédigées pour la répétition** ([`model-answers.json`](../../tools/scenario_lea/model-answers.json)), pas des sorties réelles de Microsoft-Decision-1.1. Elles passent par le vrai code de `r4t_ai.decisions` grâce à un transport de rejeu qui n'ouvre aucune connexion.
- **Pas l'optimiseur** : l'affectation de la tournée et les deux propositions de replanification sont des substituts déterministes, signalés comme tels. La nouvelle date suit une hypothèse du scénario (livraison le jour ouvré qui suit l'arrivée à Lyon).
- **Pas l'itinéraire réel** : la polyligne Tours – Lyon est simplifiée ; seule la distance de 446,6 km vient d'Azure Maps.
- **L'adresse réelle codée en dur par `dbo.CreerColis` n'est pas recopiée** (NFR-006) : l'exemple de blocage utilise un substitut hors liste blanche, bloqué de la même façon.

## Plan B pendant le pitch

1. `python tools/scenario_lea.py --check` : le dossier commité est à jour.
2. `python tools/scenario_lea.py --replay docs/demo/lea-fil-dor.json --pace 1` : **rejouer l'imprévu depuis sa trace**, une ligne par seconde, positions comprises ; la commande se termine par « Rejeu identique ».
3. `python tools/scenario_lea.py --inbox docs/demo/lea-fil-dor.json` : la boîte simulée de Léa (nouvelle date, options, confirmation du point relais).
4. Projeter [`lea-fil-dor.md`](lea-fil-dor.md) : chronologie et encadré « Ce que montre ce dossier ».
5. Si le poste lui-même fait défaut : la vidéo du fil d'or enregistrée la veille (second plan B du récit).

Le dire au jury : « Nous rejouons l'imprévu reçu plus tôt, depuis sa trace : rien n'est appelé en direct. »

## Ce scénario et AC-028

Depuis l'amendement du 16/12, AC-028 porte sur le colis n° 360 du grand compte Zara (Tours → Le Plessis-Robinson). Ce scénario reste une répétition entre particuliers (C2C) au niveau des moteurs : il n'est plus le scénario d'acceptation. Ses tests s'appellent `test_lea_scenario_…` ; ils sont reliés directement aux exigences qu'ils vérifient (`tests/traceability-map.json`), sans compter dans les indicateurs et sans être reliés à un critère d'acceptation. Un fil d'or de bout en bout dans le démonstrateur, pour Zara comme pour Léa, demande encore :

- le colis de Léa créé dans le démonstrateur, avec un contact `@example.invalid` dans la couche d'enrichissement (`dbo.CreerColis` fixe une adresse réelle) ;
- les mêmes moteurs branchés dans le démonstrateur : prise en charge par l'API colis, tournée par l'optimiseur, imprévu par le collecteur (`parcel_core.worker.ingest_incidents`), qualification par le vrai modèle avec son journal d'audit, replanification approuvée par le service de mobilité, notification par l'Outbox, page de suivi et carte de la tour de contrôle ;
- un message « colis disponible au point relais », absent des gabarits de `r4t_notify` v1 ;
- un test d'acceptation de bout en bout dans le démonstrateur, qui produit ce même dossier.

## Tour de contrôle « Palantir des colis »

Base : **template de tour de contrôle fourni par un collègue de l'équipe** (carte Azure Maps,
camions animés, panneaux d'exploitation). `tools/demo_palantir.py` y greffe, comme de vraies
fonctionnalités, la valeur en jeu par compte, la lecture Decision-1.1 des imprévus, le plan du
solveur avec relais, la croyance des colis et l'identité par rôle.

- Dossier statique (servable tel quel, par Rayfin ou en local) : `web/tour-controle/`.
- Fichier unique, ouvrable par double-clic en mode instantané : `docs/demo/palantir.html`.
- Régénérer : `python tools/demo_palantir.py`. Repli local :
  `python tools/demo_palantir.py --serve`, puis http://127.0.0.1:8765/ (127.0.0.1 uniquement).
- Données : toutes les lectures passent par `window.R4T_SOURCE` (`etat`, `imprevu`, `repondre`,
  `capacites`). `source-locale.js` lit le serveur local ou l'instantané embarqué (badge
  « instantané ») ; `source-rayfin.js` est la coquille de l'app Rayfin (`R4T_CONFIG.source = 'rayfin'`).
- Identité : hors Rayfin, le profil est explicitement marqué « identité simulée (mode local) ».
- Clé Azure Maps : copier `maps.config.example.js` en `maps.config.local.js` à côté de la page
  (ignoré par git). Sans clé ni réseau, la page bascule sur sa carte SVG intégrée.
- Parcours : ouvrir « À traiter » (trié par valeur en jeu) → protéger Zara → l'imprévu neige
  arrive à 07:40 → répondre à la question Lyon>Marseille → valider le plan dans « Tournées » →
  colis 710 et sa question au quai → valeur protégée dans l'en-tête. Lien de répétition :
  `?etat=fire,protect:zara,wi:oui&ouvrir=parcel:710#todo`.
- Zara, Vertbaudet et les colis viennent du jeu de données synthétique fourni (données fictives).
