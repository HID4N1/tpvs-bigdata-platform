# Fiche de Contribution Individuelle — Projet Processus Décisionnel Big Data

* **Établissement** : EMSI — École Marocaine des Sciences de l'Ingénieur

* **Projet** : Plateforme Décisionnelle Big Data de bout en bout — Cas métier **TPVS** (Architecture Lambda & Lakehouse Médaillon)

* **Dépôt Git** : https://github.com/HID4N1/tpvs-bigdata-platform.git

* **Équipe (Trinôme)** :

  1. **Sayakoul Diyae-eddine**

  2. **Ilyass Zakaria**

  3. **Ilyass Thabit**

## 1. Synthèse de la répartition des rôles (conformément au cahier des charges)

| Membre | Rôle principal | Périmètre technique clé | 
| ----- | ----- | ----- | 
| **Sayakoul Diyae-eddine** | Ingestion, Lakehouse, Qualité & Gouvernance (Lead Infra / Data Engineering) | Stack Docker Compose, réplica PostgreSQL, CDC Debezium → Kafka, simulateur temps réel, gestion de l'environnement `uv`, pipeline Delta Lake Bronze → Silver & Silver → Gold, règles de qualité, documentation technique, gouvernance des données et conformité RGPD | 
| **Ilyass Zakaria** | Analytics & Machine Learning | Modélisation analytique Gold, cube analytique Spark SQL, agrégations métier, détection d'anomalies avec PySpark MLlib (K-Means) & suivi MLflow, exposition des résultats et couche de service PostgreSQL (`gold.*`) | 
| **Ilyass Thabit** | Orchestration & Visualisation | Orchestration de la chaîne de traitement (Airflow / scripts d'automatisation), contrôle qualité Great Expectations, restitution décisionnelle (Superset) & monitoring temps réel (Grafana) | 

## 2. Détail des contributions par membre

### 2.1 Sayakoul Diyae-eddine — *Ingestion, Lakehouse, Qualité & Gouvernance*

* **Infrastructure & environnement** :

  * Mise en place et débogage de l'environnement **Docker Compose** (`postgres-tpvs-replica` exposé sur le port `15432`, `zookeeper`, `kafka`, `debezium`, `kafka-ui`).

  * Initialisation et gestion des dépendances Python/Spark avec **`uv`** (`pyproject.toml`, `uv.lock`).

* **Base source & ingestion CDC** :

  * Alignement du schéma relationnel PostgreSQL (`ingestion/init_schema.sql`) avec le dictionnaire de données réel (`machines`, `missions`, `ffs`, `transactions`, `transaction_ffs_links`, `mission_events`).

  * Chargement des données historiques CSV dans `tpvs_replica` (19 machines, 2 394 missions, 2 389 FFS, 827 transactions, 1 908 liens, 34 413 événements).

  * Configuration et enregistrement du connecteur **Debezium CDC** (`ingestion/debezium-config.json`) avec `pgoutput` pour diffuser les changements en temps réel vers les topics Kafka `tpvs.public.*`.

  * Développement et exécution du simulateur de flux temps réel (`data/simulator.py`).

* **Lakehouse Médaillon (Delta Lake)** :

  * Implémentation du pipeline **Bronze → Silver** (`pipelines/bronze_to_silver.py`) : typage strict (`service_number` en chaîne), drapeaux de qualité (`dq_invalid_duration`, `dq_date_anomaly`, `is_deleted`), et suppression des colonnes sensibles en texte libre pour la conformité **RGPD**.

  * Implémentation du pipeline **Silver → Gold** (`pipelines/silver_to_gold.py`) : pré-agrégation de `transaction_ffs_links` par `ffs_id` pour éviter le double comptage de `grand_total`, génération de `ffs_settlement`, `daily_zone_kpis` et `machine_health`.

* **Documentation, Gouvernance & RGPD** :

  * Rédaction de la documentation technique et formalisation du dictionnaire de données et des règles métier/qualité (`docs/data_dictionary.md`).

  * Structuration de la gouvernance des données et de la conformité **RGPD** (traitement des données personnelles et colonnes sensibles).

  * Audit complet de l'application vis-à-vis du cahier des charges EMSI.

### 2.2 Ilyass Zakaria — *Analytics & Machine Learning*

* **Analytics & Couche Gold** :

  * Participation à la définition des indicateurs métier (revenus par zone/station, taux de règlement FFS, santé des machines, anomalies de durée et de date).

  * Exposition et requêtage du **cube analytique** via **Spark SQL** (analyses multidimensionnelles par date, zone, station, agent et machine).

  * Préparation des tables de features et des vues orientées décisionnelles pour l'analyse et la détection d'anomalies.

* **Machine Learning (Spark MLlib) & Évaluation** :

  * Implémentation et exécution du pipeline de détection d'anomalies non supervisée **K-Means** (`pipelines/ml_anomaly_detection.py`) sur `gold/ffs_settlement` (`VectorAssembler`, `StandardScaler`, calcul de la distance euclidienne au centroïde, seuillage au 95ᵉ percentile).

  * Évaluation des clusters et suivi des expérimentations (paramètres, métriques de qualité et artefacts du modèle).

  * Génération de la table `gold/ffs_anomalies` exposant les scores d'anomalie (`anomaly_score`) et les alertes (`is_anomaly`).

* **Couche de service** :

  * Publication et vérification des 4 tables du schéma `gold` (`ffs_settlement`, `daily_zone_kpis`, `machine_health`, `ffs_anomalies`) dans **PostgreSQL** via JDBC (`pipelines/gold_to_postgres.py`, résolution du chargement du driver via `extra_packages`).

### 2.3 Ilyass Thabit — *Orchestration & Visualisation*

* **Orchestration & Automatisation** :

  * Finalisation de l'enchaînement des étapes post-MVP et intégration de la logique d'orchestration / exécution de bout en bout de la plateforme (DAG **Airflow** / séquencement `bronze_to_silver` → `silver_to_gold` → `ml_anomaly_detection` → `gold_to_postgres`).

  * Intégration des vérifications de qualité des données à l'entrée de la couche Silver (suites de validation **Great Expectations**).

* **Restitution & Monitoring** :

  * Mise en place de la couche de restitution décisionnelle (**Superset**) connectée aux tables `gold.*` exposées dans PostgreSQL (KPIs opérationnels, revenus par zone, règlements et anomalies).

  * Configuration du suivi et du monitoring temps réel (**Grafana**) des flux et des indicateurs de santé de la plateforme.

  * Préparation du scénario de démonstration en direct (de l'ingestion CDC jusqu'aux tableaux de bord).