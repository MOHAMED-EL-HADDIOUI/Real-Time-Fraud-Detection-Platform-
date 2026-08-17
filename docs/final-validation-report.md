# Rapport final de validation

## Résultat local

La validation locale finale a été exécutée le 15 août 2026. La compilation Python, les tests unitaires et d’intégration, le replay streaming, l’entraînement batch, le chargement du modèle online et le contrôle de dérive ont été exécutés avec succès.

| Contrôle | Résultat |
|---|---:|
| Tests automatisés | 9 réussis |
| Compilation `src` | Réussie |
| Replay | 6 événements entrants, 5 acceptés, 1 doublon |
| Décisions replay | 2 approve, 2 review, 1 decline |
| Entraînement | 4 lignes, split temporel avec fallback petit échantillon |
| ROC-AUC fixture | 1.0 |
| Average precision fixture | 1.0 |
| Modèle online | Chargement `model.joblib` et scoring validés |
| Dérive PSI | 0.0, statut `ok` |
| `git diff --check` | Réussi |

## Livrables fonctionnels

Le dépôt contient l’API FastAPI, les contrats Pydantic, le calcul de features temporelles, le feature store atomique, le processor streaming checkpointé, le batch trainer, le scorer baseline, le scorer artifact-backed, le monitoring PSI, les métriques Prometheus-compatibles, l’authentification API optionnelle, Docker Compose, un Dockerfile non-root, Terraform, la CI GitHub Actions et les runbooks opérationnels.

## Limites de vérification

Docker et Terraform ne sont pas installés dans le sandbox. Les commandes `docker build`, `docker compose`, `terraform fmt`, `terraform init` et `terraform validate` sont donc présentes dans les fichiers de livraison et dans la CI, mais ne peuvent pas être attestées par exécution locale ici. De même, aucune ressource AWS n’a été créée. Une validation cloud doit être réalisée dans un compte de test avec contrôle IAM, budget, chiffrement, alarmes, latence et suppression des ressources.

## État de complétude

Pour le périmètre local et le chemin de production décrit, la livraison est complète : chaque composant possède du code, une configuration, de la documentation ou un test associé. La validation d’un déploiement AWS réel reste nécessaire avant une mise en production, car elle dépend d’un environnement externe et de décisions métier qui ne peuvent pas être simulées honnêtement dans le sandbox.
