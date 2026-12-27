# Guide de démonstration : plateforme TPVS

Captures réalisées le 27/12/2026 entre 00:27 et 00:35 (UTC), à partir d'exécutions réelles du dépôt. Elles servent de secours si la démonstration en direct échoue.

**Le parcours en une phrase :** PostgreSQL → Debezium → Kafka pour le temps réel ; CSV historiques → Silver → Gold → ML → PostgreSQL → tableaux de bord pour le batch.

> **À savoir avant de présenter.** Les deux chemins ne se rejoignent pas encore. Les événements du simulateur arrivent dans Kafka, mais n'alimentent pas les tableaux de bord : le script batch lit les CSV historiques. Annoncez-le vous-mêmes plutôt que de laisser le jury le découvrir.

## Les captures

### 01. Infrastructure Docker (`01_docker_stack.png`)

- **Commande :** `docker compose ps` (colonnes choisies avec `--format`)
- **Résultat :** 6 services actifs : PostgreSQL (`healthy`), Zookeeper, Kafka, Debezium, Kafka UI, Grafana.
- **À dire :** « Toute l'infrastructure d'ingestion et de monitoring tourne en local avec Docker Compose. »

### 02. Tables sources (`02_postgres_source_tables.png`)

- **Commande :** `psql` dans le conteneur `tpvs_postgres_replica`
- **Résultat :** 19 machines, 2 400 missions, 2 395 FFS, 827 transactions, 1 908 liens, 34 419 événements.
- **À dire :** « Voici notre source relationnelle : six tables, dont un journal de plus de 34 000 événements. »
- **Si on vous interroge :** les CSV contiennent 2 394 missions et 2 389 FFS. Les 6 lignes en plus viennent d'une simulation du 26/12.

### 03. Connecteur Debezium (`03_debezium_connector_status.png`)

- **Commande :** `curl localhost:8083/connectors/tpvs-postgres-connector/status`, puis `/config` (mot de passe exclu)
- **Résultat :** connecteur et tâche `RUNNING`, plugin `pgoutput`, slot `tpvs_debezium_slot`, 6 tables suivies.
- **À dire :** « Debezium lit le journal de PostgreSQL : nous captons les changements sans interroger les tables en boucle. »

### 04. Topics Kafka (`04_kafka_ui_topics.png`)

- **URL :** `http://localhost:8080`, onglet Topics, filtre `tpvs.public`
- **Résultat :** 6 topics, un par table. `tpvs.public.ffs` contient 2 455 messages et augmente pendant la simulation.
- **À dire :** « Chaque table a son topic, ce qui découple la source des traitements. »

### 04b. Messages en direct (`04b_kafka_ui_live_messages.png`)

- **Commande et URL :** `uv run python data/simulator.py`, puis topic `tpvs.public.ffs` en « Live Mode »
- **Résultat :** offsets 2461 à 2465, un nouveau FFS toutes les 3 secondes environ. Colonnes affichées : statut, numéro de service, date, machine.
- **À dire :** « Une ligne insérée dans PostgreSQL apparaît dans Kafka en une seconde environ. »
- **Si on vous interroge :** `20814` est la date de mission, codée par Debezium en jours depuis le 01/01/1970.

### 05. Chargement de Silver (`05_bronze_to_silver_run.png`)

- **Commandes :** `uv run pipelines/bronze_to_silver.py`, puis `verify_lakehouse.py rgpd`
- **Résultat :** 5 tables Delta. FFS signalés : 29 durées invalides, 29 dates anormales, 278 supprimés. 5 colonnes de texte libre retirées.
- **À dire :** « Nous signalons les anomalies au lieu de les effacer, et le texte libre sensible n'entre pas dans Silver. »
- **Si on vous interroge :** malgré son nom, ce script lit les CSV et non une table Bronze.

### 06. Great Expectations (`06_great_expectations_validation.png`)

- **Commande :** `uv run pipelines/validate_silver.py`
- **Résultat :** 7 suites sur 7 réussies, soit 42 contrôles sur 42.
- **À dire :** « Dans `run_pipeline.py`, un seul contrôle en échec arrête la chaîne avant Gold. »
- **Si on vous interroge :** les contrôles s'exécutent juste après l'écriture de Silver, et non avant.

### 07. Construction de Gold (`07_silver_to_gold_run.png`)

- **Commandes :** `uv run pipelines/silver_to_gold.py`, puis `verify_lakehouse.py links`
- **Résultat :** `ffs_settlement` 2 101 lignes, `daily_zone_kpis` 927, `machine_health` 19. Le total Gold est égal à la référence : 13 475 972 MAD.
- **À dire :** « 48 FFS sont réglés en plusieurs fois ; une jointure naïve aurait gonflé le total de 339 063 MAD. »

### 08. Détection d'anomalies (`08_mllib_anomaly_detection.png`)

- **Commande :** `uv run pipelines/ml_anomaly_detection.py`, puis relecture de `gold.ffs_anomalies` avec `psql`
- **Résultat :** 2 101 FFS analysés, 4 clusters, seuil 1,2223, 127 anomalies. Score le plus élevé : 2,865 (machine `017L2DEP01`, 7 500 MAD restant dus).
- **À dire :** « Le modèle K-Means classe les FFS à contrôler en priorité ; ce ne sont pas des fraudes avérées. »
- **Si on vous interroge :** le seuil est le 95ᵉ centile. Le nombre d'anomalies dépend donc de ce choix, et le script n'affiche pas encore de métrique d'évaluation.

### 09. Gold dans PostgreSQL (`09_gold_postgres_serving.png`)

- **Commandes :** `uv run pipelines/gold_to_postgres.py`, puis `\dt gold.*`
- **Résultat :** 4 tables chargées (2 101, 927, 19 et 2 101 lignes), identiques aux tables Delta.
- **À dire :** « Les tableaux de bord lisent des tables Gold prêtes à l'emploi, sans relancer Spark. »

### 10. Grafana (`10_grafana_dashboard.png`)

- **URL :** `http://localhost:3001/d/tpvs-operations` (3000 par défaut)
- **Résultat :** revenus par zone sur 90 jours, 127 anomalies sur 2 101 FFS, santé des machines. `013L2DEP01` est en tête avec 2 500 575 MAD.
- **À dire :** « Le tableau de bord est créé automatiquement au démarrage à partir de fichiers versionnés. »
- **Défauts visibles :** l'anneau « FFS settlement status » n'affiche qu'une part au lieu de trois, et l'unité s'écrit « currencyMAD ». Pour les règlements, montrez la capture 11.
- **Si on vous interroge :** ces panneaux lisent les tables batch ; ce n'est pas encore un monitoring temps réel du flux.

### 11. Tableau de bord métier (`11_react_business_dashboard.png`)

- **URL :** `http://127.0.0.1:5173`
- **Résultat :** 13 521 396 MAD de chiffre d'affaires, 2 111 FFS sur 2 394 missions, 461 FFS à régler (382 impayés et 79 partiels), 127 anomalies.
- **À dire :** « Un responsable voit d'un coup d'œil ce qui est encaissé, ce qui reste dû et quels FFS contrôler. »
- **Si on vous interroge :** l'écart de 45 424 MAD avec la capture 07 vient des 10 FFS `pending_review`, comptés ici mais pas dans les règlements.

## Rejouer la démonstration

Prérequis : Docker, `uv`, Java 17 ou plus, Node.js. Les données et le connecteur sont déjà présents sur cette machine. **N'exécutez pas `docker compose down`** : utilisez `stop`, sinon les topics Kafka et le connecteur risquent d'être perdus.

```bash
# 1. Infrastructure
docker compose up -d
docker compose --profile bi up -d grafana
#    Si le port 3000 est occupé, remplacez la ligne précédente par :
#    docker compose -f docker-compose.yml -f DEMO/_scripts/grafana-port-3001.override.yml --profile bi up -d grafana

# 2. Flux en direct (autre terminal, Ctrl+C pour arrêter)
uv run python data/simulator.py

# 3. Chaîne batch complète
uv run python pipelines/run_pipeline.py

# 4. API et application React (API sur le port 8001)
npm --prefix visualization ci      # première fois seulement
DEMO/_scripts/serve_react_demo.sh

# 5. Arrêt
docker compose --profile bi stop
```

Prévoyez plusieurs minutes pour l'étape 3 (environ 7 minutes pendant les captures, avec une machine chargée). Lancez-la **avant** de passer devant le jury.

## Comment les captures ont été faites

- Les captures 01 à 03 et 05 à 09 sont la sortie réelle des commandes, mise en page dans un terminal. Les journaux techniques de Spark (`stderr`) sont masqués.
- Les captures 04, 04b, 10 et 11 sont des pages web réelles.
- Pour gagner du temps, les étapes 06 et 07 ont été lancées en parallèle. `run_pipeline.py` les enchaîne dans l'ordre.
- Le simulateur a ajouté 71 FFS fictifs à PostgreSQL. Les chiffres de Gold n'en dépendent pas.
- Aucun texte libre n'apparaît. La capture 08 montre des badges d'agents (`AGT-…`), qui sont des pseudonymes.
- `_scripts/` contient les outils réutilisables : vérifications, captures, lancement de React.
