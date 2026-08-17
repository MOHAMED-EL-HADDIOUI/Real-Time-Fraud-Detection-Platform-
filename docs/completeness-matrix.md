# Matrice de complétude

## Définition

Dans ce projet, « complet à 100 % » signifie que chaque capacité du périmètre de référence possède une implémentation, une documentation et une validation locale lorsque cette validation est techniquement possible. Les actions qui nécessitent un compte AWS, un registre ECR ou un runner Terraform ne peuvent pas être exécutées dans le sandbox ; elles sont donc livrées comme configurations reproductibles et signalées comme validation externe. Docker est désormais exécutable dans le sandbox : l'image est construite et le conteneur est démarré et interrogé localement.

| Capacité | Implémentation | Validation locale | Validation externe restante |
|---|---|---|---|
| Contrats transaction/scoring | Schémas Pydantic versionnés | Tests API réussis | Compatibilité avec le registry choisi |
| Features temporelles | Fenêtres point-in-time, déduplication, mémoire bornée (plafonds + sweep périodique) | Tests et replay réussis | Tests de charge Flink/Kinesis |
| Scoring baseline | Politique déterministe | Tests réussis | Calibration métier |
| Scoring ML | Modèle joblib, manifest, hash, chargement online | Entraînement et test artifact réussis | Registry, canary et rollback |
| API | Health, score, feedback, métriques | Tests FastAPI réussis | TLS, gateway et autoscaling |
| Feature store | Stockage local atomique, alimenté par le replay (`latest_features.json`) | Round-trip testé + test pipeline | DynamoDB ou SageMaker Feature Store |
| Monitoring | PSI, qualité, métriques Prometheus-compatibles, baseline pinnée (`--snapshot-of`) | Commande monitor validée contre référence | CloudWatch/Grafana et alert routing |
| Streaming | Checkpoint persistant, replay par défaut, reprise via `--resume`, ordering | Tests unitaires + tests pipeline | Exécution Flink réelle |
| Batch | Split temporel, métriques, manifest, générateur synthétique déterministe (1 832 lignes, ROC-AUC ≈ 0,99) | Fixture entraînée + jeu synthétique non dégénéré | Dataset métier et labels certifiés |
| Sécurité | API key optionnelle, image non-root, secrets exclus | Test d’autorisation réussi | IAM review, Secrets Manager, pentest |
| Feedback | Store append-only avec fsync, fusion au replay, réentraînement | 6 tests dédiés + smoke CI | SageMaker Ground Truth |
| Audit des décisions | Store append-only des décisions online (`decisions_online.jsonl`) | Tests endpoint + persistance | Archivage long terme (S3) |
| Infrastructure | Terraform S3, Kinesis, DynamoDB, SageMaker, alarms | Fichiers et workflow fournis | `terraform validate` avec Terraform installé |
| Conteneurisation | Dockerfile, Compose, healthcheck | `docker build` exécuté (image `fraud-api-local`) + `docker compose up --build` ; `/health` et refus 401 sans clé vérifiés sur le conteneur | Scan d’image et registry |
| CI/CD | Tests, entraînement smoke, monitoring, Terraform, Docker | Workflow versionné | Exécution dans GitHub Actions |
| Runbook | Procédures de démarrage et incident | Documentation disponible | Exercice d’incident avec opérateur |

## Conclusion

Le périmètre logiciel local est complet et testé — y compris la conteneurisation, dont l'image est désormais construite et vérifiée par exécution réelle du conteneur. La seule partie non attestable depuis cet environnement concerne l'exécution réelle de Terraform et des services AWS. Aucun déploiement cloud n'est implicitement considéré comme réussi sans exécution dans un compte AWS de test et vérification des coûts, permissions, alarmes et contrôles de sécurité.
