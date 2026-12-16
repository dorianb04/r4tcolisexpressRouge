<!-- markdownlint-disable-file -->
# UX Artifact: Suivi cartographique

## Artifact Context

* Project: r4t-colis
* Subject: Suivi cartographique
* Mode: sketch-structure
* Status: complete
* Sources: remarque utilisateur et validation par formulaire dans cette conversation ; capture du navigateur parcel-demo-check ; src/portal/static/app.js.

## Observed

* Le navigateur affiche une trace verte et un emoji camion sans fond. Les styles Azure Maps chargent en HTTP 200, les tuiles en HTTP 403.
* Le client dispose de positions GPS horodatées, pas du futur itinéraire complet des autres destinataires. La Tour dispose de la géométrie et du pourcentage de progression simulée.

## Reported

* L'utilisateur trouve la présentation désuète.
* L'utilisateur a validé une carte claire, un marqueur sobre, une différenciation parcouru/restant et un bandeau arrivée/retard/dernière position adapté au mobile. La simulation reste indiquée.

## Assumed

* Un cadrage initial du tracé et une commande de recentrage facilitent la lecture. A vérifier sur mobile ; aucune recherche utilisateur revendiquée.

## Unresolved

* La lecture des tuiles avec l'identité managée doit être vérifiée dans Azure. Le refus local ne justifie ni clé de secours ni augmentation des droits de l'opérateur.

## Surface Scope

| Surface | Intended user outcome | Entry context | Source boundary |
|---|---|---|---|
| Client | Situer son camion et comprendre l'estimation | Colis en acheminement autorisé | Pas d'adresses futures d'autres clients |
| Tour | Distinguer itinéraire prévu, avancement simulé et camion | Vue interne autorisée | Pas de trajet routier inventé |

## Surface Composition

| Surface | Region | Order | Content purpose | Control or content element | Visible label or affordance | Applies in state | Basis and source |
|---|---|---|---|---|---|---|---|
| Client | main | 1 | Identifier la télémétrie | Titre et badge | Votre livraison / GPS simulé | All | Reported, formulaire |
| Client | main | 2 | Résumer les faits | Trois indicateurs | Arrivée estimée / Retard estimé / Dernière position | All | Reported, formulaire |
| Client | main | 3 | Situer les positions reçues | Carte et marqueur vectoriel | Trace GPS | All | Observed, contrat actuel |
| Client | content information | 4 | Expliquer les limites et retrouver le camion | Etat et bouton | Recentrer | All | Assumed, confort à vérifier |
| Tour | main | 1 | Distinguer les segments disponibles | Ligne prévue et avancement simulé | Parcouru / Restant | All | Observed, géométrie et progression serveur |

## Interaction States

| Surface | State | Entry condition | Available controls | Information conveyed | Exit condition | Basis and source |
|---|---|---|---|---|---|---|---|
| Client | Actualisé | GPS frais | Recentrer | Position et estimation disponibles | Nouveau point ou expiration | Observed, contrat transport.fresh |
| Client | Périmé | GPS absent ou ancien | Cadrer la trace historique si disponible | Aucun camion présenté en mouvement ; estimation non actualisée | Point frais | Observed, contrat existant |
| Toutes | Fond indisponible | Erreur du SDK | Données textuelles et tracé disponible | Indisponibilité explicite, sans faux fond | Chargement réussi | Observed, HTTP 403 |

## State Transitions

| Surface | From state | User action or event | To state | Surface change or feedback | Unresolved behavior | Basis and source |
|---|---|---|---|---|---|---|---|
| Client | Actualisé | Rafraîchissement sans point frais | Périmé | Marqueur retiré, état historique conservé | None | Observed, règle existante |
| Client | Carte consultée | Recentrer | Carte cadrée | Cadrage sur positions disponibles | None | Assumed, confort |
| Toutes | Chargement | Erreur tuiles | Fond indisponible | Message lisible ; mesures toujours accessibles | Recette Azure | Observed, navigateur |

## Existing Design Intent References

| Surface | Existing record or intent identifier | Relationship to this structure |
|---|---|---|
| Toutes | None | Aucun dossier de conformité ou résultat de recherche revendiqué |

## Human Review

> [!CAUTION]
> **Disclaimer:** This agent is an assistive coaching tool only. It does not conduct user research, observe stakeholders, or speak for the people whose problems you are designing for, and it does not replace primary research, direct stakeholder contact, design review, or product and strategy decision authority. Personas, problem statements, journey maps, empathy maps, concept tests, and other Design Thinking artifacts produced with this tool are scaffolding for your own research and synthesis — not substitutes for real stakeholder voice or observed behavior. Validate all AI-generated assumptions, personas, themes, and insights against actual stakeholders before treating any Design Thinking artifact as a basis for product, design, or strategy commitments. Outputs from this tool do not constitute validated research findings or design approval.

- [ ] Reviewed and validated by a qualified human reviewer
