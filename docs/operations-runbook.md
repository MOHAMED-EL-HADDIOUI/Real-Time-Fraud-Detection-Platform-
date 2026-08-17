# Operational Runbook

## Démarrage local

Le chemin recommandé pour une démonstration locale est `make install`, puis `make test`, `make replay`, `make train` et `make api`. Une alternative reproductible est `docker compose up --build`, à exécuter sur une machine disposant de Docker Compose.

## Probes et métriques

La sonde `GET /health` confirme que le processus répond et indique la version du modèle chargée. L’endpoint `GET /metrics` renvoie des métriques au format texte compatible avec un collecteur Prometheus. Les compteurs incluent les requêtes de scoring, les doublons, les feedbacks et les décisions par catégorie.

## Sécurité

Pour activer la protection d’API, définir `FRAUD_API_KEY` dans l’environnement d’exécution. Le secret ne doit jamais être placé dans Git, dans l’image Docker ou dans un fichier `.env` suivi par le dépôt. En AWS, le secret doit être injecté par Secrets Manager ou Parameter Store et distribué au rôle IAM du service.

## Promotion AWS

La promotion commence par la construction et le scan de l’image, le dépôt de l’image dans ECR, le dépôt du modèle dans S3, puis l’exécution de Terraform avec un fichier de variables propre à l’environnement. Les variables `sagemaker_execution_role_arn`, `inference_image` et `model_data_url` doivent être renseignées explicitement. Le déploiement doit être effectué d’abord dans un environnement de test, puis validé avec un replay contrôlé, un test de charge et une vérification des alarmes CloudWatch.

## Réponse aux incidents

En cas d’augmentation de la latence, vérifier d’abord la saturation de l’endpoint et la taille des payloads. En cas de dérive, comparer les distributions de features et de scores à la référence, puis suspendre le réentraînement automatique si la qualité des labels est douteuse. En cas de hausse des refus, examiner la version du modèle, les seuils de décision, les changements de schéma et les nouveaux pays ou canaux d’origine.

## Limites de l’environnement actuel

L’environnement de développement utilisé pour cette livraison ne contient ni Docker ni Terraform. Les fichiers correspondants sont donc validés syntaxiquement par revue et par CI prévue, mais leur exécution réelle doit être réalisée dans un runner disposant de ces binaires.
