import json
import os
import random
import time
import uuid
from datetime import datetime, timezone

import psycopg2

DB_CONFIG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", "15432")),
    "dbname": os.getenv("PG_DB", "tpvs_replica"),
    "user": os.getenv("PG_USER", "tpvs_user"),
    "password": os.getenv("PG_PASSWORD", "tpvs_password"),
}

ZONES = ["Casablanca-Sud", "Casablanca-Nord", "Casablanca-Ouest", "Casablanca-Est"]
STATIONS = ["Maarif", "Ain Sebaa", "Bernoussi", "Sidi Moumen", "Hay Hassani", "Anfa"]


def get_existing_refs(cur):
    cur.execute("SELECT id, serial_number FROM machines;")
    machines = cur.fetchall()
    cur.execute("SELECT DISTINCT agent_id, agent__badge_number FROM missions LIMIT 20;")
    agents = cur.fetchall()
    return machines, agents


def simulate_one_cycle(conn, machines, agents):
    now = datetime.now(timezone.utc)
    today = now.date()
    machine_id, serial_number = random.choice(machines)
    agent_id, badge = random.choice(agents)
    mission_id = str(uuid.uuid4())
    ffs_id = str(uuid.uuid4())
    tpvs_service_id = str(uuid.uuid4())
    zone = random.choice(ZONES)
    station = random.choice(STATIONS)
    service_number = str(random.randint(1000, 99999))
    grand_total = round(random.uniform(150.0, 12000.0), 2)

    # Inject occasional anomaly (e.g., pending_review or duplicate flag)
    ffs_status = random.choices(["approved", "pending_review", "deleted"], weights=[0.85, 0.10, 0.05])[0]
    validated_at = now if ffs_status == "approved" else None
    deleted_at = now if ffs_status == "deleted" else None

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO missions (
                id, title, agent_id, agent__badge_number, zone, station,
                mission_date, starting_stock,
                assigned_tpvs_id, assigned_tpvs__serial_number,
                confirmed_tpvs_id, confirmed_tpvs__serial_number,
                status, started_at, completed_at, decision, decision_date,
                created_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, 0,
                %s, %s,
                %s, %s,
                'closed', %s, %s, 'closed', %s,
                %s, %s
            )
            """,
            (
                mission_id, f"{badge} - {today}", agent_id, badge, zone, station,
                today,
                machine_id, serial_number,
                machine_id, serial_number,
                now, now, now,
                now, now,
            ),
        )

        cur.execute(
            """
            INSERT INTO ffs (
                id, service_number, status, mission_date, effective_service_date,
                service_open, service_close,
                agent_id, agent__badge_number,
                tpvs_machine_id, tpvs_machine__serial_number,
                mission_id, tpvs_service_id,
                payment_method, remaining_stock, source,
                validated_at, deleted_at, created_at, updated_at, grand_total
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                'cash', 0, 'agent_upload',
                %s, %s, %s, %s, %s
            )
            """,
            (
                ffs_id, service_number, ffs_status, today, today,
                now, now,
                agent_id, badge,
                machine_id, serial_number,
                mission_id, tpvs_service_id,
                validated_at, deleted_at, now, now, grand_total,
            ),
        )

        cur.execute(
            """
            INSERT INTO mission_events (
                id, mission_id, mission__mission_date, mission__status,
                mission__station, mission__zone,
                mission__agent_id, mission__agent__badge_number,
                sequence_number, event_type, occurred_at,
                actor_role, source, title,
                entity_type, entity_id, idempotency_key,
                created_at, metadata
            ) VALUES (
                %s, %s, %s, 'closed',
                %s, %s,
                %s, %s,
                1, 'ffs_submitted', %s,
                'agent', 'agent', 'FFS Submitted',
                'ffs', %s, %s,
                %s, %s::jsonb
            )
            """,
            (
                str(uuid.uuid4()), mission_id, today,
                station, zone,
                agent_id, badge,
                now,
                ffs_id, f"ffs_submitted:{ffs_id}",
                now, json.dumps({"ffs_id": ffs_id, "service_number": service_number, "source": "agent_upload"}),
            ),
        )

    conn.commit()
    print(f"[{now.isoformat()}] Inserted mission={mission_id[:8]} ffs={ffs_id[:8]} status={ffs_status} total={grand_total} MAD")


if __name__ == "__main__":
    conn = psycopg2.connect(**DB_CONFIG)
    with conn.cursor() as cur:
        machines, agents = get_existing_refs(cur)
    print(f"Loaded {len(machines)} machines and {len(agents)} agents. Streaming every 3s (Ctrl+C to stop)...")
    try:
        while True:
            simulate_one_cycle(conn, machines, agents)
            time.sleep(3)
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        conn.close()
