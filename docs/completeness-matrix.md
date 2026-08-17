# Matrice de complétude

## Définition

Dans ce projet, « complet à 100 % » signifie que chaque capacité du périmètre de référence possède une implémentation, une documentation et une validation locale lorsque cette validation est techniquement possible. Les actions qui nécessitent un compte AWS, un registre ECR, un cluster Docker ou un runner Terraform ne peuvent pas être exécutées dans le sandbox ; elles sont donc livrées comme configurations reproductibles et signalées comme validation externe.

| Capacité | Implémentation | Validation locale | Validation externe restante |
|---|---|---|---|
| Contrats transaction/scoring | Schémas Pydantic versionnés | Tests API réussis | Compatibilité avec le registry choisi |
| Features temporelles | Fenêtres point-in-time, déduplication | Tests et replay réussis | Tests de charge Flink/Kinesis |
| Scoring baseline | Politique déterministe | Tests réussis | Calibration métier |
| Scoring ML | Modèle joblib, manifest, hash, chargement online | Entraînement et test artifact réussis | Registry, canary et rollback |
| API | Health, score, feedback, métriques | Tests FastAPI réussis | TLS, gateway et autoscaling |
| Feature store | Stockage local atomique | Round-trip testé | DynamoDB ou SageMaker Feature Store |
| Monitoring | PSI, qualité, métriques Prometheus-compatibles | Commande monitor validée | CloudWatch/Grafana et alert routing |
| Streaming | Checkpoint, replay-safe, ordering | Tests unitaires | Exécution Flink réelle |
| Batch | Split temporel, métriques, manifest | Fixture entraînée | Dataset métier et labels certifiés |
| Sécurité | API key optionnelle, image non-root, secrets exclus | Test d’autorisation réussi | IAM review, Secrets Manager, pentest |
| Infrastructure | Terraform S3, Kinesis, DynamoDB, SageMaker, alarms | Fichiers et workflow fournis | `terraform validate` avec Terraform installé |
| Conteneurisation | Dockerfile, Compose, healthcheck | Fichier vérifié | `docker build` et scan d’image |
| CI/CD | Tests, entraînement smoke, monitoring, Terraform, Docker | Workflow versionné | Exécution dans GitHub Actions |
| Runbook | Procédures de démarrage et incident | Documentation disponible | Exercice d’incident avec opérateur |

## Conclusion

Le périmètre logiciel local est complet et testé. La seule partie non attestable depuis cet environnement concerne l’exécution réelle de Docker, Terraform et des services AWS. Aucun déploiement cloud n’est implicitement considéré comme réussi sans exécution dans un compte AWS de test et vérification des coûts, permissions, alarmes et contrôles de sécurité.
