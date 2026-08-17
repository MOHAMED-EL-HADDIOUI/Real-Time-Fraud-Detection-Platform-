# Real-Time Fraud Detection Platform

## Objective

Construire une plateforme capable de recevoir des transactions, de calculer des caractéristiques comportementales cohérentes entre les chemins streaming et batch, de produire une décision de risque à faible latence et de conserver les résultats pour l’apprentissage supervisé.

## Architecture de référence

| Couche | Prototype local | Cible AWS | Responsabilité |
|---|---|---|---|
| Ingestion | JSONL replay | Amazon Kinesis Data Streams | Réception ordonnée des transactions |
| Traitement streaming | `CheckpointedStreamProcessor` (checkpoint par séquence, reprise via `--resume`) | Apache Flink / Managed Service for Apache Flink | Fenêtres temporelles, agrégats de vélocité et déduplication |
| Lake | fichiers Parquet/JSONL | Amazon S3 + Glue Data Catalog | Historique brut, features et labels |
| Feature store | `FileFeatureStore` (écritures atomiques, alimenté par le replay et l'API) | SageMaker Feature Store ou DynamoDB/S3 | Cohérence online/offline |
| Feedback & labels | `/v1/feedback` + store JSONL persistant (`FRAUD_FEEDBACK_PATH`) | Kinesis + S3, SageMaker Ground Truth | Collecte et persistance des labels analystes, réutilisables au réentraînement |
| Scoring | modèle sklearn local | SageMaker real-time endpoint | Score de fraude et décision |
| Monitoring | métriques JSON + PSI contre baseline pinnée (`features_reference.jsonl`) | CloudWatch, Model Monitor, Grafana | Latence, qualité, dérive et alertes |
| Déploiement | scripts reproductibles | Terraform ou AWS CDK | Infrastructure versionnée |

## Contrats de données

Une transaction possède un identifiant stable `transaction_id`, un identifiant client `customer_id`, un horodatage événement `event_time`, un montant, une devise, un pays, un identifiant commerçant et des attributs de canal. Les événements doivent être idempotents : la répétition d’un même `transaction_id` ne doit pas modifier deux fois les compteurs de vélocité.

Les features calculées à l’instant `t` ne doivent utiliser que les événements dont `event_time <= t`. Le prototype emploie cette règle dans le calcul des fenêtres glissantes afin de rendre explicite la prévention de fuite temporelle.

Les labels de feedback suivent le contrat de `/v1/feedback` : `transaction_id`, `label` (`0` ou `1`) et `observed_at`. Ils sont persistés en JSONL (dernier label gagnant) puis fusionnés par le replay dans `artifacts/labeled.jsonl`, qui contient les transactions brutes avec leur label. L’entraînement batch recalcule les features à partir de ces transactions, garantissant la même définition de features que le chemin online.

## Décision de risque

Le moteur produit un score compris entre 0 et 1, ainsi qu’une décision parmi `approve`, `review` et `decline`. Le seuil est configurable. La décision et les features utilisées sont archivées avec un identifiant de version du modèle afin de permettre l’audit et le réentraînement.

## Ordre de construction

1. Implémenter le contrat de transaction et le replay local.
2. Implémenter le calcul stateful des features avec déduplication.
3. Entraîner et évaluer un modèle baseline sur les features offline.
4. Exposer le scoring en ligne et mesurer la latence.
5. Ajouter les contrôles de qualité, la dérive et la persistance des décisions.
6. Fermer la boucle de feedback : persister les labels de `/v1/feedback`, les fusionner au replay et les consommer au réentraînement.
7. Remplacer progressivement les adaptateurs locaux par Kinesis, Flink, S3, Feature Store et SageMaker.

## Critères d’acceptation du prototype

Le prototype doit traiter un flux de transactions déterministe, ignorer les doublons, calculer les fenêtres de 5 minutes sans utiliser le futur, produire une décision pour chaque événement accepté, persister les résultats et fournir des métriques de volume, fraude estimée, latence et doublons. Il doit en outre persister les labels de feedback et permettre un réentraînement qui les consomme sans fuite temporelle ni rupture de parité de features.
