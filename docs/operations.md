# Local pipeline operations

## Batch refresh

Start the infrastructure and load the source/seed data as described in the project setup, then run:

```powershell
uv run python pipelines/run_pipeline.py
```

The runner executes Bronze-to-Silver, Great Expectations validation, Silver-to-Gold, ML anomaly scoring, and PostgreSQL serving in order. It stops on the first failure and returns a non-zero exit code. Run it from any directory; paths are resolved relative to the repository.

## Live CDC speed layer

With Kafka and the Debezium connector running, start the long-running Spark consumer in a separate terminal:

```powershell
uv run python pipelines/cdc_to_delta.py
```

The consumer reads `tpvs.public.*` from `localhost:9092` and appends the Debezium event plus topic, key, operation, and Kafka coordinates to `data/lakehouse/bronze/cdc_events`. The stored event omits the sensitive free-text columns and `mission_events.metadata`; it is not an unredacted source archive. The Kafka topic/partition/offset tuple is stored as `event_id`. The Spark checkpoint is at `data/lakehouse/checkpoints/cdc_events`; keep it between restarts so Spark can resume offsets. Deleting the checkpoint replays from the earliest retained Kafka offsets. This is a redacted CDC Bronze sink; it does not merge live events into the batch Silver tables.

If a sensitive field has a non-scalar JSON value that the native Spark redactor cannot safely remove, the stored `redacted_event` is replaced with `{}` rather than risking a leak; the Kafka topic, key, operation, timestamp, and coordinates remain available as separate columns.

The consumer can be configured with `KAFKA_BOOTSTRAP_SERVERS` (default `localhost:9092`), `CDC_TOPIC_PATTERN` (default `tpvs\.public\..*`), `CDC_STARTING_OFFSETS` (default `earliest`), `CDC_MAX_OFFSETS_PER_TRIGGER` (default `1000`), and `CDC_CHECKPOINT_DIR` (default `data/lakehouse/checkpoints/cdc_events`). Keep the same checkpoint when restarting a consumer with the same topic pattern.

The Spark jobs require a Java 17+ runtime configured through `JAVA_HOME`. On Windows, also set `HADOOP_HOME` to a Hadoop Windows utility folder containing `bin\winutils.exe` and add that `bin` folder to `PATH`. Spark uses the raw local filesystem for local Delta data to avoid stale Hadoop `.crc` sidecars.

## Dashboards

Start Grafana with its provisioned PostgreSQL datasource and dashboard:

```powershell
docker compose --profile bi up -d grafana
```

Open [http://localhost:3000](http://localhost:3000) and sign in with `admin` / `tpvs_grafana_password`. Set `GRAFANA_ADMIN_PASSWORD` in the environment before starting Grafana to change the local default. PostgreSQL uses the local-only default `tpvs_password`; set `POSTGRES_PASSWORD` before starting Compose and set `PG_PASSWORD` to the same value before starting the React API. The dashboard reads the PostgreSQL `gold` schema and is provisioned from `bi/grafana/dashboards/tpvs-overview.json`; refresh Gold in PostgreSQL before expecting updated dashboard data. Do not use the development defaults outside a local environment.

## React visualization

The React dashboard uses a small read-only API over the PostgreSQL `gold` schema. Start the API from the repository root:

```powershell
uv run python visualization_api.py
```

In another terminal, start the Vite development server:

```powershell
Set-Location visualization
npm.cmd install
npm.cmd run dev
```

Open [http://localhost:5173](http://localhost:5173). The dashboard refreshes its Gold metrics every 60 seconds; run the batch pipeline first to refresh the serving tables.
