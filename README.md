# Real-Time Fraud Detection Platform

Une implémentation de référence complète d'une plateforme de détection de fraude en temps réel : décision en ligne à faible latence, traitement stateful des événements, features batch cohérentes avec le flux online, entraînement supervisé, feature store local, validation de contrats, monitoring de dérive, conteneurisation, infrastructure Terraform, CI/CD et console web.

Développé par **[Mohamed El Haddioui](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/)** — [LinkedIn](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/) · [Portfolio](https://mohamedelhaddioui.netlify.app/) · [E-mail](mailto:mohamedelhaddiouioffcile@gmail.com)

![Python](https://img.shields.io/badge/python-3.11+-blue)
![Node](https://img.shields.io/badge/node-20+-green)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![License](https://img.shields.io/badge/license-private-lightgrey)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Mohamed%20El%20Haddioui-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/)
[![Portfolio](https://img.shields.io/badge/Portfolio-netlify.app-00C7B7?logo=netlify&logoColor=white)](https://mohamedelhaddioui.netlify.app/)

> Le code local est exécutable immédiatement. Les ressources AWS sont décrites comme infrastructure-as-code, mais aucun déploiement cloud n'est lancé automatiquement.

---

## Sommaire

- [Architecture](#architecture)
- [Structure du projet](#structure-du-projet)
- [Démarrage rapide](#démarrage-rapide)
- [Console web](#console-web)
- [Commandes courantes](#commandes-courantes)
- [API](#api)
- [Entraînement batch](#entraînement-batch)
- [Monitoring de dérive](#monitoring-de-dérive)
- [Docker](#docker)
- [Infrastructure et CI/CD](#infrastructure-et-cicd)
- [Tests et validation](#tests-et-validation)
- [Sécurité et exploitation](#sécurité-et-exploitation)
- [Documentation](#documentation)
- [Limites restantes](#limites-restantes)
- [Auteur](#auteur)

---

## Architecture

Le prototype local et la cible AWS partagent les mêmes responsabilités par couche :

| Domaine | Implémentation locale | Équivalent de production |
|---|---|---|
| Contrats | Pydantic `TransactionEvent` versionné | Registry Avro / JSON Schema |
| Scoring | FastAPI `/v1/score` | SageMaker endpoint ou service ECS/EKS |
| Ingestion | Replay JSONL | Kinesis Data Streams |
| Streaming | `CheckpointedStreamProcessor` | Flink avec checkpoints et watermarks |
| Features online | `FileFeatureStore` atomique | DynamoDB ou SageMaker Feature Store |
| Batch ML | Pandas + régression logistique | Glue/Spark + SageMaker Training |
| Archive | JSONL | S3 + Glue Data Catalog |
| Monitoring | PSI, valeurs manquantes, métriques JSON | CloudWatch, Model Monitor, Grafana |
| Console web | React + Vite (mode API ou simulation) | Application interne déployée |
| Infrastructure | Terraform | AWS S3, Kinesis, DynamoDB, SageMaker, CloudWatch |
| Livraison | GitHub Actions | CI/CD avec validation, tests et build d'image |

La contrainte centrale : **le chemin online et le chemin batch doivent calculer les mêmes features**, en respectant la correction point-in-time (aucune fuite temporelle) et l'idempotence par `transaction_id`. Voir [`docs/architecture.md`](docs/architecture.md).

## Structure du projet

```
├── src/fraud_platform/       # Backend Python (package installable)
│   ├── api/                  #   FastAPI : /health, /metrics, /v1/score, /v1/feedback
│   ├── batch/                #   Entraînement supervisé (sklearn)
│   ├── contracts/            #   Schémas Pydantic versionnés
│   ├── monitoring/           #   Dérive (PSI), métriques Prometheus, CLI
│   ├── streaming/            #   Processor stateful avec checkpoints
│   ├── features.py           #   Fenêtres glissantes point-in-time
│   ├── scoring.py            #   Scorer baseline + scorer basé sur artefact
│   └── pipeline.py, cli.py   #   Replay local et orchestration
├── frontend/                 # Console web React (Vite + TypeScript + Tailwind)
├── tests/                    # Suite pytest
├── data/                     # Fixtures d'entraînement et de replay
├── docker/                   # Dockerfile de l'API
├── infra/terraform/          # Ressources AWS de référence (IaC)
├── docs/                     # Architecture, runbook, rapports de validation
├── .github/workflows/        # CI (compile, tests, Terraform, Docker)
├── artifacts/                # Sorties générées (non versionnées)
├── Makefile                  # Points d'entrée make
└── docker-compose.yml        # Stack locale (API)
```

> `artifacts/` est un état de travail généré par `make replay` / `make train` / `make monitor`. Il n'est pas versionné (voir `.gitignore`).

## Démarrage rapide

Prérequis : Python ≥ 3.11, Node ≥ 20, Docker (optionnel), Terraform (optionnel).

```bash
# 1. Cloner le dépôt
git clone https://github.com/MOHAMED-EL-HADDIOUI/Real-Time-Fraud-Detection-Platform-.git
cd Real-Time-Fraud-Detection-Platform-

# 2. Installer le backend (mode éditable)
pip install -e .

# 3. Lancer l'API de scoring
make api
# → http://localhost:8080

# 4. Lancer la console web (autre terminal)
make ui
# → http://localhost:5173
```

Ou tout en une fois avec Docker :

```bash
make compose-up
```

## Console web

Le dossier `frontend/` contient une console React (Vite + TypeScript + Tailwind v4) pour piloter la plateforme.

- **Score** — soumission de transactions vers `/v1/score`, replay des fixtures de `sample_data.py`, et simulation de flux en continu.
- **Dashboard** — volumes par tranche de 30 s, mix de décisions, histogramme de scores, flux des décisions avec étiquetage feedback vers `/v1/feedback`.
- **Deux modes** — `API` (appels réels avec en-tête `x-api-key`) et `Simulate` (reproduction hors-ligne des règles de `BaselineRiskScorer` et des fenêtres de `features.py`).

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

L'URL de l'API et la clé API se configurent dans le panneau **Connection** de la console. Build de production : `npm run build`. Les cibles `make ui` et `make ui-build` encapsulent ces commandes.

## Commandes courantes

| Cible | Description |
|---|---|
| `make install` | Installer le backend en mode éditable |
| `make api` | Lancer l'API FastAPI sur le port 8080 |
| `make ui` | Lancer la console web (dev) sur le port 5173 |
| `make ui-build` | Build de production de la console |
| `make replay` | Replay streaming local → `artifacts/*.jsonl` + `metrics.json` |
| `make train` | Entraînement batch sur `data/sample_labeled.jsonl` |
| `make monitor` | Contrôle de dérive PSI sur `artifacts/features.jsonl` |
| `make test` | Lancer la suite pytest |
| `make compile` | Vérification de compilation de `src/` |
| `make compose-up` / `make compose-down` | Stack Docker locale |

## API

| Méthode | Route | Description |
|---|---|---|
| `GET` | `/health` | Statut + version du modèle |
| `GET` | `/metrics` | Métriques au format Prometheus |
| `POST` | `/v1/score` | Score une transaction (clé API requise si `FRAUD_API_KEY` est défini) |
| `POST` | `/v1/feedback` | Enregistre un label `0`/`1` pour une transaction |

Exemple de requête :

```bash
curl -X POST http://localhost:8080/v1/score \
  -H 'content-type: application/json' \
  -H "x-api-key: $FRAUD_API_KEY" \
  -d '{"transaction":{"transaction_id":"curl-001","customer_id":"cust-1","event_time":"2026-01-01T10:00:00Z","amount":42.5,"currency":"EUR","country":"FR","merchant_id":"m-1","channel":"web"}}'
```

Réponse : `transaction_id`, `fraud_score`, `decision` (`approve`/`review`/`decline`), `model_version`, `latency_ms`. Un `transaction_id` déjà traité renvoie `409`.

## Entraînement batch

Le job lit des événements JSONL contenant une transaction et un label `0` ou `1`, calcule les mêmes features temporelles que le flux online, entraîne une régression logistique calibrée par classe et écrit `model.joblib` ainsi que les métriques d'évaluation.

```bash
make train
# ou
PYTHONPATH=src python3 -m fraud_platform.batch.train \
  data/sample_labeled.jsonl --artifact-dir artifacts/model
```

> `data/sample_labeled.jsonl` est une fixture de démonstration. Pour une évaluation sérieuse, utiliser un dataset métier validé, une séparation temporelle stricte et des labels à la définition opérationnelle documentée.

## Monitoring de dérive

```bash
make monitor
# ou
fraud-monitor <reference.jsonl> <current.jsonl> --field amount
```

Calcule un PSI et renvoie un statut `ok` ou `alert` (seuil 0.20) utilisable par une étape CI ou un collecteur opérationnel.

## Docker

L'image de l'API est définie dans `docker/Dockerfile` (base `python:3.11-slim`, utilisateur non root). Le service est orchestré par `docker-compose.yml` avec un healthcheck sur `/health`.

```bash
docker compose up --build
```

Les variables non secrètes sont documentées dans `.env.example`. Pour activer l'authentification légère de l'API, définir `FRAUD_API_KEY`. Pour charger le modèle batch dans l'API, définir `FRAUD_MODEL_PATH=artifacts/model/model.joblib` et `FRAUD_MODEL_VERSION=logistic-v1`.

## Infrastructure et CI/CD

Le dossier `infra/terraform` définit les ressources de référence : bucket S3, flux Kinesis, table DynamoDB, modèle SageMaker et groupe de logs CloudWatch. Les variables sensibles (rôle IAM SageMaker, image ECR, URI du modèle) sont injectées par l'environnement de déploiement.

Le workflow `.github/workflows/ci.yml` compile le code, exécute les tests, valide Terraform, vérifie le build frontend et construit l'image Docker. Terraform doit être installé dans le runner CI pour exécuter les commandes d'infrastructure.

## Tests et validation

```bash
make test
```

La suite couvre les contrats API, le traitement des doublons, la correction point-in-time, le feature store, les checkpoints de replay, le monitoring, les métriques HTTP et la protection par clé API. La dernière exécution validée contient **9 tests réussis**. Voir [`docs/final-validation-report.md`](docs/final-validation-report.md).

## Sécurité et exploitation

En production : moindre privilège sur les rôles IAM, chiffrement au repos et en transit, journaux sans données personnelles inutiles, partitionnement stable des événements, checkpoints durables, schémas rétrocompatibles, et conservation de la version exacte du modèle et des features avec chaque décision.

Le seuil de décision ne doit pas être choisi uniquement sur l'accuracy : il doit être calibré selon le coût des faux positifs, le coût des fraudes manquées, la capacité de revue manuelle et la latence maximale acceptable. Voir [`docs/operations-runbook.md`](docs/operations-runbook.md).

## Documentation

| Document | Contenu |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Architecture de référence, contrats, ordre de construction |
| [`docs/project-overview.md`](docs/project-overview.md) | Vue d'ensemble fonctionnelle |
| [`docs/operations-runbook.md`](docs/operations-runbook.md) | Procédures d'exploitation et de seuil |
| [`docs/completeness-matrix.md`](docs/completeness-matrix.md) | Capacités validées localement vs validations externes |
| [`docs/final-validation-report.md`](docs/final-validation-report.md) | Rapport de validation final |
| [`docs/audit-multidisciplinaire.docx`](docs/audit-multidisciplinaire.docx) | Rapport d'audit multidisciplinaire |

## Limites restantes

Cette version ne déploie pas AWS et ne connecte pas réellement Kinesis ou SageMaker depuis le sandbox. Terraform contient une référence de rôle IAM, des ressources de stockage, un endpoint SageMaker et des alarmes. Le processor local suppose un flux suffisamment ordonné ; Flink devra ajouter des watermarks et une stratégie explicite pour les événements tardifs. Le modèle entraîné est utilisable par l'API via `FRAUD_MODEL_PATH`, mais une registry de modèles, une calibration métier, un canary release et un rollback automatisé restent des validations de production.

---

## Auteur

**Mohamed El Haddioui** — conception et développement de la plateforme.

| Contact | Lien |
|---|---|
| 💼 LinkedIn | [linkedin.com/in/mohamed-el-haddioui-ba8ba8170](https://www.linkedin.com/in/mohamed-el-haddioui-ba8ba8170/) |
| ✉️ E-mail | [mohamedelhaddiouioffcile@gmail.com](mailto:mohamedelhaddiouioffcile@gmail.com) |
| 🌐 Portfolio | [mohamedelhaddioui.netlify.app](https://mohamedelhaddioui.netlify.app/) |
| 🐙 GitHub | [github.com/MOHAMED-EL-HADDIOUI](https://github.com/MOHAMED-EL-HADDIOUI) |

> ⭐ Si ce projet vous est utile, n'hésitez pas à laisser une étoile sur le dépôt.
