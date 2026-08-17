# Real-Time Fraud Detection Platform

## Objective

Construire une plateforme capable de recevoir des transactions, de calculer des caractéristiques comportementales cohérentes entre les chemins streaming et batch, de produire une décision de risque à faible latence et de conserver les résultats pour l’apprentissage supervisé.

## Architecture de référence

| Couche | Prototype local | Cible AWS | Responsabilité |
|---|---|---|---|
| Ingestion | JSONL replay | Amazon Kinesis Data Streams | Réception ordonnée des transactions |
| Traitement streaming | Python stateful processor | Apache Flink / Managed Service for Apache Flink | Fenêtres temporelles, agrégats de vélocité et déduplication |
| Lake | fichiers Parquet/JSONL | Amazon S3 + Glue Data Catalog | Historique brut, features et labels |
| Feature store | dictionnaires en mémoire + fichiers | SageMaker Feature Store ou DynamoDB/S3 | Cohérence online/offline |
| Scoring | modèle sklearn local | SageMaker real-time endpoint | Score de fraude et décision |
| Monitoring | métriques JSON | CloudWatch, Model Monitor, Grafana | Latence, qualité, dérive et alertes |
| Déploiement | scripts reproductibles | Terraform ou AWS CDK | Infrastructure versionnée |

## Contrats de données

Une transaction possède un identifiant stable `transaction_id`, un identifiant client `customer_id`, un horodatage événement `event_time`, un montant, une devise, un pays, un identifiant commerçant et des attributs de canal. Les événements doivent être idempotents : la répétition d’un même `transaction_id` ne doit pas modifier deux fois les compteurs de vélocité.

Les features calculées à l’instant `t` ne doivent utiliser que les événements dont `event_time <= t`. Le prototype emploie cette règle dans le calcul des fenêtres glissantes afin de rendre explicite la prévention de fuite temporelle.

## Décision de risque

Le moteur produit un score compris entre 0 et 1, ainsi qu’une décision parmi `approve`, `review` et `decline`. Le seuil est configurable. La décision et les features utilisées sont archivées avec un identifiant de version du modèle afin de permettre l’audit et le réentraînement.

## Ordre de construction

1. Implémenter le contrat de transaction et le replay local.
2. Implémenter le calcul stateful des features avec déduplication.
3. Entraîner et évaluer un modèle baseline sur les features offline.
4. Exposer le scoring en ligne et mesurer la latence.
5. Ajouter les contrôles de qualité, la dérive et la persistance des décisions.
6. Remplacer progressivement les adaptateurs locaux par Kinesis, Flink, S3, Feature Store et SageMaker.

## Critères d’acceptation du prototype

Le prototype doit traiter un flux de transactions déterministe, ignorer les doublons, calculer les fenêtres de 5 minutes sans utiliser le futur, produire une décision pour chaque événement accepté, persister les résultats et fournir des métriques de volume, fraude estimée, latence et doublons.
