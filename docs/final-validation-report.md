# Rapport final de validation

## Résultat local

La validation locale finale a été ré-exécutée le 17 août 2026 après le lot de robustesse (composants câblés au flux réel, mémoire bornée, baseline de dérive pinnée, feedback store append-only), la persistance des décisions online et le générateur de données synthétiques pour l'entraînement batch. La compilation Python, les tests unitaires et d'intégration, le replay streaming (checkpoint + reprise), l'entraînement batch (fixture, boucle de feedback et jeu synthétique), le chargement du modèle online, le contrôle de dérive contre référence et la boucle de feedback ont été exécutés avec succès.

| Contrôle | Résultat |
|---|---:|
| Tests automatisés | 28 réussis |
| Compilation `src` | Réussie |
| Replay | 6 événements entrants, 5 acceptés, 1 doublon |
| Checkpoint streaming | `stream_checkpoint` persisté, reprise `--resume` : 6 événements sautés, replay par défaut redémarre |
| Feature store | `latest_features.json` persisté par le replay (3 clients) |
| Bornage mémoire | Plafonds `max_seen_ids` / `max_events_per_entity` + sweep périodique testés ; sim frontend alignée |
| Décisions replay | 2 approve, 2 review, 1 decline |
| Boucle de feedback | 5 labels seed → `labeled.jsonl` (5 lignes) → réentraînement (9 lignes) |
| Store feedback | Append-only avec fsync, dernier label gagnant, tolérance aux lignes corrompues |
| Décisions online | Persistées par `/v1/score` dans `decisions_online.jsonl` (append-only, fsync) ; doublons non persistés |
| Entraînement | 4 lignes fixture + 5 lignes feedback, split temporel avec fallback petit échantillon |
| Entraînement synthétique | Générateur déterministe (`synthetic.py`, seed 7) : 1 832 lignes (32 fraudes, 1 800 légitimes) ; ROC-AUC 0,995 et précision moyenne 0,921 sur le split temporel (non dégénéré, contre 1,0 sur la fixture) |
| ROC-AUC (fixture + feedback) | 1.0 |
| Average precision (fixture + feedback) | 1.0 |
| Modèle online | Chargement `model.joblib` et scoring validés |
| Manifest / sha256 | Régénéré par le réentraînement, contrôle d'intégrité au démarrage validé |
| Dérive PSI | Baseline pinnée (`features_reference.jsonl`), PSI 0.0 contre elle, statut `ok` ; distribution décalée → `alert` testé |
| Conteneurisation | Image `fraud-api-local` construite avec Docker Desktop 29.6.2 (Dockerfile seul : `docker build` exit 0 ; puis `docker compose up --build`) ; `/health` répond `{"status":"ok","model_version":"baseline-v1"}` et `/v1/score` applique le refus par défaut sans clé API (401) |
| `git diff --check` | Réussi |

## Livrables fonctionnels

Le dépôt contient l'API FastAPI, les contrats Pydantic, le calcul de features temporelles, le feature store atomique, le processor streaming checkpointé, le batch trainer, le générateur de données synthétiques déterministe (`fraud_platform.synthetic`), le scorer baseline, le scorer artifact-backed, le monitoring PSI avec baseline pinnée, les métriques Prometheus-compatibles, l'authentification API optionnelle, la persistance append-only des décisions online, la boucle de feedback persistante (labels → replay → réentraînement), Docker Compose, un Dockerfile non-root, Terraform, la CI GitHub Actions et les runbooks opérationnels.

## Limites de vérification

Docker est désormais validé par exécution réelle : l'image a été construite avec Docker Desktop 29.6.2 (après durcissement des timeouts pip dans le Dockerfile) et le conteneur a servi `GET /health` avec succès. `docker compose up --build` utilise exactement la même image et le même healthcheck. Terraform n'est en revanche pas installé dans le sandbox : les commandes `terraform fmt`, `terraform init` et `terraform validate` sont présentes dans les fichiers de livraison et dans la CI, mais ne peuvent pas être attestées par exécution locale ici. De même, aucune ressource AWS n'a été créée. Une validation cloud doit être réalisée dans un compte de test avec contrôle IAM, budget, chiffrement, alarmes, latence et suppression des ressources.

## État de complétude

Pour le périmètre local et le chemin de production décrit, la livraison est complète : chaque composant possède du code, une configuration, de la documentation ou un test associé. La validation d’un déploiement AWS réel reste nécessaire avant une mise en production, car elle dépend d’un environnement externe et de décisions métier qui ne peuvent pas être simulées honnêtement dans le sandbox.
