# Real-Time Fraud Detection Platform

## Vue d’ensemble

Ce dépôt constitue une implémentation de référence complète d’une plateforme de détection de fraude. Elle couvre le chemin de décision en ligne, le traitement stateful des événements, le calcul batch des features, l’entraînement supervisé, la persistance d’un feature store local, la validation de contrats, les contrôles de qualité, la dérive statistique, la conteneurisation, l’infrastructure Terraform et la CI.

> Le code local est exécutable immédiatement. Les ressources AWS sont décrites comme infrastructure-as-code, mais aucun déploiement cloud n’est lancé automatiquement.

## Composants

| Domaine | Implémentation locale | Équivalent de production |
|---|---|---|
| Contrats | Pydantic `TransactionEvent` versionné | Registry Avro/JSON Schema |
| Scoring | FastAPI `/v1/score` | SageMaker endpoint ou service ECS/EKS |
| Ingestion | Replay JSONL | Kinesis Data Streams |
| Streaming | `CheckpointedStreamProcessor` | Flink avec checkpoints et watermarks |
| Features online | `FileFeatureStore` atomique | DynamoDB ou SageMaker Feature Store |
| Batch ML | Pandas + Logistic Regression | Glue/Spark + SageMaker Training |
| Archive | JSONL | S3 + Glue Data Catalog |
| Monitoring | PSI, taux de valeurs manquantes, métriques JSON | CloudWatch, Model Monitor, Grafana |
| Infrastructure | Terraform | AWS S3, Kinesis, DynamoDB, SageMaker, CloudWatch |
| Livraison | GitHub Actions | CI/CD avec validation, tests et build d’image |
| Exécution locale | Docker Compose + Makefile | Environnement reproductible |

## Installation et exécution

```bash
cd fraud-detection-platform
sudo pip3 install -e .

# Replay streaming local
PYTHONPATH=src python3 -m fraud_platform.cli --output-dir artifacts

# API de scoring
PYTHONPATH=src uvicorn fraud_platform.api.app:app --host 0.0.0.0 --port 8080
```

Exemple de requête :

```bash
curl -X POST http://localhost:8080/v1/score \
  -H 'content-type: application/json' \
  -d '{"transaction":{"transaction_id":"curl-001","customer_id":"cust-1","event_time":"2026-01-01T10:00:00Z","amount":42.5,"currency":"EUR","country":"FR","merchant_id":"m-1","channel":"web"}}'
```

Le stack local peut aussi être lancé avec `docker compose up --build`. Le fichier `.env.example` documente les paramètres non secrets. Pour activer l’authentification légère de l’API, définir `FRAUD_API_KEY` dans l’environnement d’exécution. Pour charger le modèle batch dans l’API, définir `FRAUD_MODEL_PATH=artifacts/model/model.joblib` et `FRAUD_MODEL_VERSION=logistic-v1`.

## Entraînement batch

Le job lit des événements JSONL contenant une transaction et un label `0` ou `1`. Il calcule les mêmes features temporelles que le flux online, entraîne une régression logistique calibrée par classe et écrit `model.joblib` ainsi que les métriques d’évaluation.

```bash
PYTHONPATH=src python3 -m fraud_platform.batch.train \
  data/sample_labeled.jsonl \
  --artifact-dir artifacts/model
```

Le fichier `data/sample_labeled.jsonl` est uniquement une fixture de démonstration (4 lignes). Pour un entraînement réaliste, `make train-synthetic` génère un jeu synthétique déterministe (~1 800 lignes, fraudes en rafales avec sauts de pays et montants élevés) via `fraud_platform.synthetic` et entraîne le modèle dessus (ROC-AUC ≈ 0,99, non dégénéré). Pour une évaluation finale en production, il faut utiliser un dataset métier validé, une séparation temporelle stricte et des labels dont la définition opérationnelle est documentée.

## Tests et validation

```bash
PYTHONPATH=src python3 -m compileall -q src
PYTHONPATH=src python3 -m pytest -q
```

La suite couvre les contrats API, le traitement des doublons, la correction point-in-time, le feature store, les checkpoints de replay, le monitoring, les métriques HTTP et la protection optionnelle par clé API. La dernière exécution validée contient **8 tests réussis**.

Le contrôle de dérive s’exécute avec `make monitor` ou avec `fraud-monitor <reference.jsonl> <current.jsonl> --field amount`. Il calcule un PSI et renvoie un statut `ok` ou `alert` utilisable par une étape CI ou un collecteur opérationnel.

## Infrastructure et CI/CD

Le dossier `infra/terraform` définit les ressources de référence suivantes : un bucket S3, un flux Kinesis, une table DynamoDB, un modèle SageMaker et un groupe de logs CloudWatch. Les variables sensibles, comme le rôle IAM SageMaker, l’image ECR et l’URI du modèle, sont injectées par l’environnement de déploiement.

Le workflow `.github/workflows/ci.yml` compile le code, exécute les tests, valide Terraform et construit l’image Docker. Terraform doit être installé dans l’environnement local ou dans le runner CI pour exécuter les commandes d’infrastructure.

## Sécurité et exploitation

En production, les rôles IAM doivent appliquer le principe du moindre privilège, les données sensibles doivent être chiffrées au repos et en transit, et les journaux doivent éviter les informations personnelles inutiles. Les événements doivent être partitionnés de façon stable, les checkpoints doivent être durables, les schémas doivent être rétrocompatibles et les décisions doivent conserver la version exacte du modèle et des features utilisées.

Le seuil de décision ne doit pas être choisi uniquement sur l’accuracy. Il doit être calibré selon le coût des faux positifs, le coût des fraudes manquées, la capacité de revue manuelle et la latence maximale acceptable. Le monitoring doit suivre simultanément la qualité des données, les distributions de features, la distribution des scores, les taux de décision et la performance différée lorsque les labels deviennent disponibles.

## Matrice de complétude

Le document `docs/completeness-matrix.md` distingue les capacités implémentées et validées localement des validations qui nécessitent un compte AWS, Docker ou Terraform disponibles. Cette distinction évite de présenter un plan d’infrastructure comme un déploiement cloud déjà exécuté.

## Limites restantes

Cette version ne déploie pas AWS et ne connecte pas réellement Kinesis ou SageMaker depuis le sandbox. Terraform contient toutefois une référence de rôle IAM, des ressources de stockage, un endpoint SageMaker et des alarmes. Le processor local suppose un flux suffisamment ordonné ; Flink devra ajouter des watermarks et une stratégie explicite pour les événements tardifs. Le modèle entraîné est utilisable par l’API via `FRAUD_MODEL_PATH`, mais une registry de modèles, une calibration métier, un canary release et un rollback automatisé restent des validations de production.
