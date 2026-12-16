"""Rejeu de l'historique à travers le moteur de croyance, comparé à la règle plate de 6 heures.

Usage : ``python tools/backtest_croyance.py <evenements.psv> [--write-params]``

Lit l'extraction en lecture seule (hors dépôt), ajuste la survie « temps avant le prochain
événement » par état en validation croisée à deux plis (par colis), puis écrit des agrégats
seulement dans ``docs/backtest-croyance.md`` (sortie identique à chaque exécution).
``--write-params`` réécrit ``src/r4t_belief/params-v1.json`` (ajusté sur tout l'historique).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from r4t_belief.adapters import legacy_events, read_psv  # noqa: E402
from r4t_belief.survival import (  # noqa: E402
    DEFAULTS,
    PARAMS_PATH,
    SCHEMA,
    Params,
    fit,
    segments,
)

REPORT = ROOT / "docs" / "backtest-croyance.md"
FLAT_HOURS = 6.0
THRESHOLDS = tuple(round(0.01 * i, 2) for i in range(1, 100))
SHOWN = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.7, 0.9)
CUSTODY_PHASES = ("transit", "delivery", "transfer")


def fr(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def count(value: int) -> str:
    return f"{value:,}".replace(",", "\u202f")


def pct(part: int, total: int) -> str:
    return f"{count(part)} / {count(total)} ({fr(100 * part / total if total else 0.0)} %)"


def hours(value: float | None) -> str:
    return "—" if value is None else f"{fr(value)} h"


def fold_of(parcel_id: str) -> int:
    return zlib.crc32(parcel_id.encode()) % 2


def outcome_of(events) -> str:
    last = events[-1].kind if events else ""
    return last if last in ("delivered", "returned", "cancelled", "declared_lost") else "open"


def params_document(states: dict, settings: dict | None = None, fitted_on: dict | None = None):
    return {
        "schema": SCHEMA,
        "fitted_on": fitted_on or {},
        "settings": {**DEFAULTS, **(settings or {})},
        "states": states,
    }


def prepare(parcels, end_at):
    """Per parcel (sorted): fold, outcome and custody/registration stays, computed once."""
    prepared = []
    for parcel_id in sorted(parcels, key=lambda p: (len(p), p)):
        events = parcels[parcel_id]
        stays = [
            (key, key.split("@")[0], duration, kind)
            for key, duration, kind, _ in segments(events, end_at)
            if key.split("@")[0] in (*CUSTODY_PHASES, "registered")
        ]
        prepared.append((fold_of(parcel_id), outcome_of(events), stays))
    return prepared


def replay(prepared, models_for, alert_after):
    """Outcome and stays with their alert silence under ``alert_after(params, key)``."""
    cache = {}
    results = []
    for fold, outcome, stays in prepared:
        rows = []
        for key, phase, duration, kind in stays:
            if (fold, key) not in cache:
                cache[(fold, key)] = alert_after(models_for(fold), key)
            rows.append((key, phase, duration, kind, cache[(fold, key)]))
        results.append((None, outcome, rows))
    return results


def measure(results) -> dict:
    lost_transit = lost_registered = caught = caught_registered = 0
    leads = []
    delivered = returned = delivered_alerted = returned_alerted = open_alerted = 0
    delivered_alerts = 0
    by_state = Counter()
    for _, outcome, rows in results:
        custody = [r for r in rows if r[1] in CUSTODY_PHASES]
        alerted = [r for r in custody if r[4] is not None and r[2] > r[4]]
        if outcome == "declared_lost":
            last = rows[-1] if rows else None
            if last and last[1] in CUSTODY_PHASES:
                lost_transit += 1
                if last[4] is not None and last[2] > last[4]:
                    caught += 1
                    leads.append(last[2] - last[4])
            elif last:
                lost_registered += 1
                if last[4] is not None and last[2] > last[4]:
                    caught_registered += 1
        elif outcome == "delivered":
            delivered += 1
            delivered_alerted += bool(alerted)
            delivered_alerts += len(alerted)
            for row in alerted:
                by_state[row[0]] += 1
        elif outcome == "returned":
            returned += 1
            returned_alerted += bool(alerted)
        elif outcome == "open" and custody and custody[-1][3] == "censored":
            open_alerted += bool(custody[-1][4] is not None and custody[-1][2] > custody[-1][4])
    return {
        "lost_transit": lost_transit, "caught": caught, "leads": leads,
        "lost_registered": lost_registered, "caught_registered": caught_registered,
        "delivered": delivered, "delivered_alerted": delivered_alerted,
        "delivered_alerts": delivered_alerts, "returned": returned,
        "returned_alerted": returned_alerted, "open_alerted": open_alerted, "by_state": by_state,
    }


def lead_stats(leads):
    if not leads:
        return None, None, None
    return statistics.median(leads), min(leads), max(leads)


def flat_rule(_params, key):
    phase = key.split("@")[0]
    return FLAT_HOURS if phase in ("transit", "delivery") else None


def belief_rule(threshold):
    def rule(params, key):
        return params.model(key).alert_after(threshold)
    return rule


def run(path: Path, write_params: bool) -> str:
    raw = path.read_bytes()
    rows = read_psv(path)
    parcels = legacy_events(rows)
    end_at = max(e.at for events in parcels.values() for e in events)
    start_at = min(e.at for events in parcels.values() for e in events)
    outcomes = Counter(outcome_of(events) for events in parcels.values())

    folds = {
        fold: Params(params_document(fit(
            [ev for pid, ev in parcels.items() if fold_of(pid) != fold], end_at,
        )))
        for fold in (0, 1)
    }
    full_states = fit(parcels.values(), end_at)
    full = Params(params_document(full_states))

    prepared = prepare(parcels, end_at)
    flat = measure(replay(prepared, folds.get, flat_rule))
    grid = [
        (threshold, measure(replay(prepared, folds.get, belief_rule(threshold))))
        for threshold in THRESHOLDS
    ]
    full_recall = [g for g in grid if g[1]["caught"] >= flat["caught"]]
    if not full_recall:  # no θ reaches the flat recall: keep the closest one
        top = max(g[1]["caught"] for g in grid)
        full_recall = [g for g in grid if g[1]["caught"] == top]
    best = min(full_recall, key=lambda g: (g[1]["delivered_alerted"], -g[0]))
    flat_lead = lead_stats(flat["leads"])[0] or 0.0
    same_lead = [
        g for g in full_recall if (lead_stats(g[1]["leads"])[0] or 0.0) >= flat_lead
    ]
    # Retained point: same recall AND same lead as the flat rule, fewest false alarms.
    chosen = min(same_lead, key=lambda g: (g[1]["delivered_alerted"], -g[0])) \
        if same_lead else best
    in_sample = measure(replay(prepared, lambda _: full, belief_rule(chosen[0])))

    if write_params:
        document = params_document(
            full_states,
            settings={"ask": {**DEFAULTS["ask"], "anomaly_p": chosen[0]}},
            fitted_on={
                "source": "historique de suivi du système existant (lecture seule)",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "events": len(rows),
                "parcels": len(parcels),
                "period_utc": [start_at.date().isoformat(), end_at.date().isoformat()],
                "method": "Kaplan-Meier par état, a priori de perte lissé (HYP-B05, HYP-B06)",
            },
        )
        PARAMS_PATH.write_text(
            json.dumps(document, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    lines = [
        "# Rejeu de l'historique : croyance de localisation contre règle plate de 6 heures",
        "",
        "> Fichier généré par `python tools/backtest_croyance.py <extraction>` : ne pas le",
        "> modifier à la main. Méthode et hypothèses : [croyance colis](croyance-colis.md).",
        "",
        "## Données rejouées",
        "",
        "| Élément | Valeur |",
        "|---|---|",
        f"| Événements, colis | {count(len(rows))} événements, {count(len(parcels))} colis |",
        f"| Période (UTC) | du {start_at.date().isoformat()} au {end_at.date().isoformat()} |",
        f"| Empreinte SHA-256 de l'extraction | `{hashlib.sha256(raw).hexdigest()}` |",
        "| Données publiées | agrégats seulement : ni identifiant de colis, ni commentaire |",
        "",
        "| Issue des colis | Colis |",
        "|---|---|",
        f"| Livrés | {count(outcomes['delivered'])} |",
        f"| Retournés | {count(outcomes['returned'])} |",
        f"| Annulés | {count(outcomes['cancelled'])} |",
        f"| Déclarés perdus | {count(outcomes['declared_lost'])} |",
        f"| En cours à la fin de l'extraction | {count(outcomes['open'])} |",
        "",
        "## Méthode",
        "",
        "- Chaque colis est rejoué ; chaque séjour dans un état (dernier événement → suivant)",
        "  est un « silence ». La croyance lève une alerte dès que `anomaly_p` atteint le seuil θ :",
        "  le silence d'alerte dépend de l'état (survie empirique et a priori de perte propres).",
        "- **Validation croisée à deux plis par colis** : la survie utilisée pour un colis est",
        "  ajustée sur l'autre moitié des colis (aucun colis n'évalue ses propres paramètres).",
        "- Règle plate : alerte si le silence dépasse strictement 6 h en `EnTransit` ou",
        "  `EnLivraison` (même périmètre que la règle « transit muet » de `alerts.custody`).",
        "- Avance = déclaration « Perdu » − instant de l'alerte. Un colis en cours n'est compté",
        "  ni comme perte ni comme fausse alerte.",
        "",
        "## Résultat à rappel égal (pertes en transit)",
        "",
        "| Indicateur | Règle plate 6 h | Croyance θ = " + fr(chosen[0], 2) + " (retenu) |",
        "|---|---|---|",
    ]

    def row(label, a, b):
        lines.append(f"| {label} | {a} | {b} |")

    c = chosen[1]
    fmed, fmin, fmax = lead_stats(flat["leads"])
    cmed, cmin, cmax = lead_stats(c["leads"])
    row("Pertes en transit signalées avant déclaration",
        pct(flat["caught"], flat["lost_transit"]), pct(c["caught"], c["lost_transit"]))
    row("Avance médiane (min – max)", f"{hours(fmed)} ({hours(fmin)} – {hours(fmax)})",
        f"{hours(cmed)} ({hours(cmin)} – {hours(cmax)})")
    row("Colis livrés en alerte (fausses alertes)", pct(flat["delivered_alerted"],
        flat["delivered"]), pct(c["delivered_alerted"], c["delivered"]))
    row("Alertes sur colis livrés", count(flat["delivered_alerts"]), count(c["delivered_alerts"]))
    row("Colis retournés en alerte", pct(flat["returned_alerted"], flat["returned"]),
        pct(c["returned_alerted"], c["returned"]))
    row("Colis en cours en alerte à la fin", count(flat["open_alerted"]), count(c["open_alerted"]))
    lines += [
        "",
        f"Contrôle dans l'échantillon (paramètres ajustés sur tout l'historique, θ = "
        f"{fr(chosen[0], 2)}) : pertes signalées {pct(in_sample['caught'], in_sample['lost_transit'])}"
        f", colis livrés en alerte {pct(in_sample['delivered_alerted'], in_sample['delivered'])}.",
        "",
    ]
    bm = best[1]
    lines += [
        f"Le seuil retenu garde le rappel **et** l'avance de la règle plate. En acceptant une "
        f"avance plus courte, le minimum de fausses alertes à rappel égal est atteint pour "
        f"θ = {fr(best[0], 2)} : colis livrés en alerte "
        f"{pct(bm['delivered_alerted'], bm['delivered'])}, avance médiane "
        f"{hours(lead_stats(bm['leads'])[0])}.",
        "",
    ]
    lines += [
        "## Silence d'alerte par état (θ retenu, paramètres de tout l'historique)",
        "",
        "| État | Séjours observés | Pertes | A priori de perte | Silence médian | "
        "Silence p90 | Alerte après |",
        "|---|---|---|---|---|---|---|",
    ]
    for key in sorted(full_states):
        st = full_states[key]
        limit = full.model(key).alert_after(chosen[0])
        q = st["quantiles_h"]
        lines.append(
            f"| `{key}` | {count(st['n'])} | {count(st['lost'])} | {fr(100 * st['prior'], 2)} % | "
            f"{hours(q['p50'])} | {hours(q['p90'])} | {hours(limit)} |"
        )
    lines += [
        "",
        "## Sensibilité au seuil θ (validation croisée)",
        "",
        "| θ | Pertes en transit signalées | Avance médiane | Colis livrés en alerte | "
        "Alertes sur colis livrés | Colis retournés en alerte |",
        "|---|---|---|---|---|---|",
    ]
    for threshold, m in grid:
        if threshold not in SHOWN and threshold not in (chosen[0], best[0]):
            continue
        mark = " (retenu)" if threshold == chosen[0] else ""
        lines.append(
            f"| {fr(threshold, 2)}{mark} | {pct(m['caught'], m['lost_transit'])} | "
            f"{hours(lead_stats(m['leads'])[0])} | {pct(m['delivered_alerted'], m['delivered'])}"
            f" | {count(m['delivered_alerts'])} | {pct(m['returned_alerted'], m['returned'])} |"
        )
    lines += [
        "",
        "## Pertes juste après l'enregistrement",
        "",
        f"- Pertes déclarées depuis l'état `registered` : {c['lost_registered']} ; signalées "
        f"avant déclaration par la croyance : {c['caught_registered']}. Elles sont déclarées",
        "  0 à 3 h après l'enregistrement, plus vite qu'aucun silence ne peut le révéler.",
        "",
        "## Lecture honnête",
        "",
        "- Le gain vient du **conditionnement par l'état** : un colis sans dépôt connu ou en",
        "  retour après présentation reste longtemps muet sans être perdu ; la croyance ne",
        "  s'en inquiète qu'au-delà de ce que vivent les colis normaux dans cet état.",
        "- Données synthétiques : toutes les pertes surviennent dans un seul état et sont",
        "  déclarées exactement 14 h après le dernier événement. Sur données réelles, l'a priori",
        "  et la survie par état doivent être réajustés ; le gain peut être plus faible.",
        "- Le couloir (villes d'enlèvement et de livraison) ne change pas la distribution des",
        "  silences dans cet historique : il n'est donc pas utilisé (HYP-B11).",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("extraction", type=Path)
    parser.add_argument("--write-params", action="store_true")
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    text = run(args.extraction, args.write_params)
    args.out.write_text(text, encoding="utf-8")
    print(f"Écrit : {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
