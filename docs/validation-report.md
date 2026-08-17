# Rapport de validation

## Vérifications réalisées

Le projet a été compilé avec Python 3.11, puis la suite automatisée a été exécutée. Les trois tests couvrent la déduplication, la correction temporelle des fenêtres glissantes et la décision produite par le scorer baseline.

| Vérification | Résultat |
|---|---|
| Compilation de `src/` | Réussie |
| Tests automatisés | 3 réussis |
| Replay déterministe | Réussi |
| Persistance des features | `artifacts/features.jsonl` généré |
| Persistance des décisions | `artifacts/decisions.jsonl` généré |
| Persistance des métriques | `artifacts/metrics.json` généré |
| Doublon détecté | 1 sur 6 événements |

## Résultats du replay

Le replay accepte cinq événements sur six. Le doublon `tx-003` est ignoré grâce à l’identifiant idempotent. Le flux produit cinq décisions réparties entre approbation, revue manuelle et refus. La latence mesurée est celle du scorer local uniquement ; elle ne doit pas être comparée directement à une latence cloud de bout en bout.

## Risques résiduels

Le prototype n’est pas encore un système de production. Il ne gère pas les événements arrivant hors ordre, les watermarks, la tolérance aux pannes distribuée, la persistance transactionnelle de l’état, le versionnement de schéma, la calibration d’un modèle ML ni les tests de charge réseau. Ces éléments doivent être traités avant un déploiement AWS.
