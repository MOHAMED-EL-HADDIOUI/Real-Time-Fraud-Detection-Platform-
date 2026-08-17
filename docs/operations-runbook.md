# Operational Runbook

## Démarrage local

Le chemin recommandé pour une démonstration locale est `make install`, puis `make test`, `make replay`, `make train` et `make api`. Une alternative reproductible est `docker compose up --build`, à exécuter sur une machine disposant de Docker Compose.

## Probes et métriques

La sonde `GET /health` confirme que le processus répond et indique la version du modèle chargée. L’endpoint `GET /metrics` renvoie des métriques au format texte compatible avec un collecteur Prometheus. Les compteurs incluent les requêtes de scoring, les doublons, les feedbacks et les décisions par catégorie.

## Contrôle de dérive (baseline pinnée)

`make monitor` compare `artifacts/features.jsonl` à une référence pinnée `artifacts/features_reference.jsonl` (PSI, seuil 0.20). La référence est créée automatiquement au premier lancement ; pour la mettre à jour volontairement après un changement de distribution accepté : `make snapshot-ref`. En production, la référence doit être un snapshot daté et versionné (S3), jamais la donnée courante — comparer un fichier à lui-même produit toujours PSI = 0.0 et masque toute dérive réelle.

## Boucle de feedback (labels → replay → réentraînement)

Les labels envoyés à `POST /v1/feedback` (boutons **Fraud** / **Legit** de la console web ou appel direct de l’API) sont persistés dans le magasin de feedback (`FRAUD_FEEDBACK_PATH`, défaut `artifacts/feedback.jsonl`) ; le dernier label par `transaction_id` fait foi. Pour boucler le cycle :

1. `make replay` — le replay fusionne les labels persistés dans `artifacts/labeled.jsonl` ;
2. `make retrain` — l’entraînement consomme la fixture de base **plus** les labels du replay et régénère `artifacts/model/` (modèle + manifest + sha256) ;
3. redémarrer l’API avec `FRAUD_MODEL_PATH=artifacts/model/model.joblib` pour charger la nouvelle version (le contrôle d’intégrité du manifest s’exécute au démarrage).

En démonstration, `make label-demo` importe des labels d’exemple depuis `data/feedback_labels.jsonl` (même format que `/v1/feedback`). Le fichier `labeled.jsonl` contient les transactions brutes, pas les features : le réentraînement recalcule lui-même les features temporelles, ce qui préserve la parité online/batch.

## Sécurité

Pour activer la protection d’API, définir `FRAUD_API_KEY` dans l’environnement d’exécution. Le secret ne doit jamais être placé dans Git, dans l’image Docker ou dans un fichier `.env` suivi par le dépôt. En AWS, le secret doit être injecté par Secrets Manager ou Parameter Store et distribué au rôle IAM du service.

## Promotion AWS

La promotion commence par la construction et le scan de l’image, le dépôt de l’image dans ECR, le dépôt du modèle dans S3, puis l’exécution de Terraform avec un fichier de variables propre à l’environnement. Les variables `sagemaker_execution_role_arn`, `inference_image` et `model_data_url` doivent être renseignées explicitement. Le déploiement doit être effectué d’abord dans un environnement de test, puis validé avec un replay contrôlé, un test de charge et une vérification des alarmes CloudWatch.

## Réponse aux incidents

En cas d’augmentation de la latence, vérifier d’abord la saturation de l’endpoint et la taille des payloads. En cas de dérive, comparer les distributions de features et de scores à la référence, puis suspendre le réentraînement automatique si la qualité des labels est douteuse. En cas de hausse des refus, examiner la version du modèle, les seuils de décision, les changements de schéma et les nouveaux pays ou canaux d’origine.

## Limites de l’environnement actuel

L’environnement de développement utilisé pour cette livraison ne contient ni Docker ni Terraform. Les fichiers correspondants sont donc validés syntaxiquement par revue et par CI prévue, mais leur exécution réelle doit être réalisée dans un runner disposant de ces binaires.
