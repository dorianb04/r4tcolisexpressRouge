# Storytelling – Colis Express

## Fil rouge du process

1. **Problématique**
2. **Solution**
3. **Implémentation via Copilot**

---

## 1. Le parcours du colis (côté opérations)

```mermaid
flowchart LR
    A[👧 Client / expéditeur] --> B[📦 Objet / colis]
    B -->|Étiquette| C[Stockage]
    C -->|Tri| D[🚚 Camion]
    D --> E[🗺️ Destination]
```

| Étape | Question clé |
|---|---|
| Étiquetage | **Comment j'associe une étiquette à un objet ?** |
| Stockage | **Comment sont stockés mes colis ?** |
| Tri / chargement | **Comment je mets mon colis dans mon camion ?** |
| Transport | **Où va mon camion ?** |

---

## 2. Les besoins côté client

Le client se pose trois questions essentielles :

- 📍 **Où est mon colis ?**
- 🔎 **Dans quel état est mon colis ?**
- ☎️ **Comment je contacte le service client ?**

---

## 3. Les compétences mobilisées

- Savoir-faire (métier)
- Informatique
- Robotique humanoïde

---

## 4. Service client transverse

Un **service client transverse** accompagne l'ensemble du parcours, de l'étiquetage jusqu'à la livraison : il répond aux questions de localisation, d'état du colis et de contact.
