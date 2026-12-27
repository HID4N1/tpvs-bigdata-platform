# Plateforme Décisionnelle Big Data — TPVS

Plateforme décisionnelle de bout en bout, de l'ingestion au tableau de bord, pour suivre les missions, les fiches de fin de service (FFS) et les règlements issus des terminaux TPVS. Elle combine un flux CDC temps réel, un lakehouse Delta Lake en médaillon et une détection d'anomalies avec Spark MLlib.

**EMSI, 5ᵉ année IA & Science des Données** · Encadrante : Prof. Lamia Karim
**Équipe :** Sayakoul Diyae-eddine, Ilyass Zakaria, Ilyass Thabit

| Indicateur | Valeur |
|---|---|
| Données sources | 41 950 lignes, 6 tables CSV |
| Revenu approuvé, sans double comptage | 13 475 972 MAD |
| Contrôles Great Expectations | 42 / 42 réussis |
| K-Means (k = 4) | Silhouette 0,800 |

## Livrables finaux

| # | Livrable | Emplacement | Description |
|---|---|---|---|
| 1 | Dépôt Git | [`README.md`](README.md), [`docker-compose.yml`](docker-compose.yml), [`data/seed_historical/`](data/seed_historical/), [`data/simulator.py`](data/simulator.py) | Documentation, infrastructure, jeu de données et générateur de flux |
| 2 | Rapport technique | [`docs/rapport_technique_tpvs.docx`](docs/rapport_technique_tpvs.docx) | Problématique, architecture, choix techniques, ML, RGPD, limites |
| 3 | Support de soutenance | [`docs/Soutenance TPVS - Plateforme Décisionnelle Big Data.pptx`](docs/Soutenance%20TPVS%20-%20Plateforme%20D%C3%A9cisionnelle%20Big%20Data.pptx) | 12 diapositives |
| 4 | Démonstration | [`DEMO/`](DEMO/), [`DEMO/DEMO_GUIDE.md`](DEMO/DEMO_GUIDE.md) | 12 captures commentées et commandes pour rejouer la démonstration |
| 5 | Fiche de contribution individuelle | [`docs/fiche_de_contribution_individuelle.md`](docs/fiche_de_contribution_individuelle.md) | Répartition des rôles et contributions par membre |

Documentation complémentaire : [dictionnaire de données](docs/data_dictionary.md) et [guide d'exploitation](docs/operations.md).

## Architecture

Architecture **Lambda** organisée en **médaillon** :

```text
BATCH   CSV historiques ─► Silver (Delta) ─► Great Expectations ─► Gold (Delta) ─► PostgreSQL gold.* ─► React / Grafana
                                                                       │
                                                                       └─► K-Means (MLlib) ─► gold.ffs_anomalies

SPEED   PostgreSQL ─► Debezium (CDC) ─► Kafka ─► Bronze (Delta, texte libre masqué)
                                                    ┆
                                                    └┄► fusion dans Silver / Gold : à venir
```

**État actuel :** les deux chemins fonctionnent séparément. Les événements temps réel ne sont pas encore fusionnés dans Silver et Gold ; les tableaux de bord reflètent donc le chemin batch.

## Stack technique

| Domaine | Technologies |
|---|---|
| Environnement | Docker Compose, `uv`, Python 3.12+ |
| Source et ingestion | PostgreSQL 15, Debezium 2.5 (`pgoutput`), Apache Kafka, Kafka UI |
| Traitement et stockage | PySpark, Delta Lake |
| Qualité | Great Expectations |
| Machine Learning | Spark MLlib (K-Means) |
| Restitution | React + Vite, API Python (`http.server`), Grafana 11.5 |

## Structure du dépôt

```text
tpvs-bigdata-platform/
├── data/
│   ├── seed_historical/     # 6 fichiers CSV sources
│   └── simulator.py         # générateur de flux temps réel
├── ingestion/               # schéma PostgreSQL et configuration Debezium
├── pipelines/
│   ├── run_pipeline.py      # enchaîne toute la chaîne batch
│   ├── bronze_to_silver.py
│   ├── validate_silver.py   # suites Great Expectations
│   ├── silver_to_gold.py
│   ├── ml_anomaly_detection.py
│   ├── gold_to_postgres.py
│   └── cdc_to_delta.py      # Kafka vers Bronze (streaming)
├── bi/grafana/              # source de données et tableau de bord provisionnés
├── visualization/           # application React
├── visualization_api.py     # API de lecture des tables Gold
├── tests/                   # tests unitaires
├── docs/                    # rapport, soutenance, fiche, dictionnaire
├── DEMO/                    # captures et guide de démonstration
└── docker-compose.yml
```

## Démarrage rapide

**Prérequis :** Docker, [`uv`](https://docs.astral.sh/uv/), Java 17 ou plus (`JAVA_HOME`), Node.js. Les ports 15432, 2181, 9092, 8083, 8080, 3000, 8000 et 5173 doivent être libres. Les commandes sont écrites pour bash ou zsh ; pour Windows, voir le [guide d'exploitation](docs/operations.md).

### 1. Installer et démarrer l'infrastructure

```bash
uv sync
docker compose up -d
docker compose ps
```

### 2. Charger la base source (première fois seulement)

```bash
docker exec -i tpvs_postgres_replica psql -U tpvs_user -d tpvs_replica < ingestion/init_schema.sql

for t in machines missions ffs transactions transaction_ffs_links mission_events; do
  docker exec -i tpvs_postgres_replica psql -U tpvs_user -d tpvs_replica \
    -c "\copy $t FROM STDIN WITH (FORMAT csv, HEADER true)" < "data/seed_historical/sample_$t.csv"
done
```

### 3. Activer le CDC et vérifier Kafka

```bash
# Enregistrer le connecteur (première fois seulement)
curl -X POST -H "Content-Type: application/json" \
  -d @ingestion/debezium-config.json http://localhost:8083/connectors

# Le connecteur et sa tâche doivent être RUNNING
curl -s http://localhost:8083/connectors/tpvs-postgres-connector/status

# Générer des événements (Ctrl+C pour arrêter)
uv run python data/simulator.py
```

Les topics `tpvs.public.*` sont visibles dans Kafka UI : <http://localhost:8080>. Pour écrire le flux dans Bronze, lancez dans un autre terminal :

```bash
uv run python pipelines/cdc_to_delta.py
```

### 4. Exécuter la chaîne batch

```bash
uv run python pipelines/run_pipeline.py
```

Cette commande exécute Silver, les contrôles qualité, Gold, le ML, puis charge `gold.*` dans PostgreSQL. Elle s'arrête à la première erreur. Chaque script de `pipelines/` peut aussi être lancé seul, dans l'ordre ci-dessus.

### 5. Ouvrir les tableaux de bord

```bash
# Grafana
docker compose --profile bi up -d grafana

# API (premier terminal)
uv run python visualization_api.py

# React (second terminal)
npm --prefix visualization ci
npm --prefix visualization run dev
```

| Interface | URL |
|---|---|
| Tableau de bord React | <http://localhost:5173> |
| Grafana (`admin` / `tpvs_grafana_password`) | <http://localhost:3000> |
| Kafka UI | <http://localhost:8080> |

### 6. Tester et arrêter

```bash
uv run python -m unittest tests.test_cdc_redaction tests.test_validate_silver
docker compose --profile bi stop
```

Préférez `stop` à `down` : Kafka n'a pas de volume nommé, et ses topics peuvent être perdus.

### Variables d'environnement

Les valeurs par défaut sont réservées à un usage local.

| Variable | Rôle | Défaut |
|---|---|---|
| `POSTGRES_PASSWORD` | Mot de passe PostgreSQL (Compose, Grafana) | `tpvs_password` |
| `PG_PASSWORD` | Même mot de passe, pour les scripts Python et l'API | `tpvs_password` |
| `GRAFANA_ADMIN_PASSWORD` | Compte `admin` de Grafana | `tpvs_grafana_password` |
| `KAFKA_BOOTSTRAP_SERVERS` | Adresse de Kafka pour `cdc_to_delta.py` | `localhost:9092` |

Si vous changez le mot de passe PostgreSQL, modifiez aussi `database.password` dans `ingestion/debezium-config.json`.

## Qualité, ML & RGPD

- **Double comptage évité :** les liens de règlement sont agrégés par FFS avant la jointure. Une jointure naïve aurait gonflé le revenu approuvé de 339 063 MAD.
- **Qualité :** 7 suites Great Expectations, soit 42 contrôles. Un échec bloque la construction de Gold. Les durées et dates anormales sont signalées, pas supprimées.
- **Machine Learning :** K-Means avec k = 4 sur 2 101 FFS approuvées, 127 anomalies signalées au seuil du 95ᵉ centile. La silhouette de 0,800 est la meilleure pour k de 2 à 7 ; elle a été calculée séparément et n'est pas encore intégrée au pipeline.
- **RGPD :** les champs de texte libre sensibles (`notes`, `rejection_reason` et autres motifs) sont exclus de Silver et masqués dans Bronze. Ils restent présents dans les CSV sources et dans Kafka.

## Limites connues & feuille de route

| Priorité | Sujet | État actuel |
|---|---|---|
| P0 | Fusion Lambda : `MERGE` du flux CDC dans Silver, puis Gold | Le flux s'arrête en Bronze |
| P0 | Orchestration avec un DAG Airflow | `run_pipeline.py` enchaîne les étapes |
| P0 | Suivi des expériences avec MLflow et évaluation intégrée | Non implémenté |
| P0 | Nettoyage RGPD des CSV et de l'historique Git | Les CSV contiennent du texte libre non masqué |
| P1 | Cube analytique Spark SQL (`CUBE` / `ROLLUP`) | Agrégats par date, zone et station |
| P1 | Monitoring temps réel du flux dans Grafana | Panneaux alimentés par les tables batch |
