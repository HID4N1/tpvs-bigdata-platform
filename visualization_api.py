import json
import os
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg2
from psycopg2.extras import RealDictCursor

PG_CONFIG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", "15432")),
    "dbname": os.getenv("PG_DB", "tpvs_replica"),
    "user": os.getenv("PG_USER", "tpvs_user"),
    "password": os.getenv("PG_PASSWORD", "tpvs_password"),
}


def json_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


def dashboard_data():
    with psycopg2.connect(**PG_CONFIG, cursor_factory=RealDictCursor) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COALESCE(SUM(total_revenue_mad), 0) AS revenue_mad,
                       COALESCE(SUM(ffs_count), 0) AS ffs_count,
                       COALESCE(SUM(mission_count), 0) AS mission_count
                FROM gold.daily_zone_kpis
                """
            )
            kpis = cursor.fetchone()

            cursor.execute(
                """
                SELECT mission_date AS date, zone, SUM(total_revenue_mad) AS revenue_mad
                FROM gold.daily_zone_kpis
                WHERE mission_date >= (
                    SELECT MAX(mission_date) - INTERVAL '29 days'
                    FROM gold.daily_zone_kpis
                )
                GROUP BY mission_date, zone
                ORDER BY mission_date, zone
                """
            )
            revenue = cursor.fetchall()

            cursor.execute(
                """
                SELECT settlement_status AS status, COUNT(*) AS count,
                       COALESCE(SUM(outstanding_amount), 0) AS outstanding_mad
                FROM gold.ffs_settlement
                GROUP BY settlement_status
                ORDER BY settlement_status
                """
            )
            settlements = cursor.fetchall()

            cursor.execute(
                """
                SELECT serial_number, status, total_ffs_uploaded, deleted_ffs_count,
                       total_revenue_mad, invalid_duration_count
                FROM gold.machine_health
                ORDER BY total_revenue_mad DESC
                """
            )
            machines = cursor.fetchall()

            cursor.execute(
                """
                SELECT id, mission_date, tpvs_machine__serial_number AS machine,
                       grand_total, settlement_status, anomaly_score
                FROM gold.ffs_anomalies
                WHERE is_anomaly
                ORDER BY anomaly_score DESC
                LIMIT 8
                """
            )
            anomalies = cursor.fetchall()

            cursor.execute(
                """
                SELECT COUNT(*) FILTER (WHERE is_anomaly) AS anomaly_count,
                       COUNT(*) AS scored_count
                FROM gold.ffs_anomalies
                """
            )
            anomaly_summary = cursor.fetchone()

    return {
        "kpis": kpis,
        "revenue": revenue,
        "settlements": settlements,
        "machines": machines,
        "anomalies": anomalies,
        **anomaly_summary,
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/health":
            payload = {"status": "ok"}
            status = 200
        elif self.path == "/api/dashboard":
            try:
                payload = dashboard_data()
                status = 200
            except psycopg2.Error as error:
                payload = {"error": f"PostgreSQL query failed: {error.pgerror or error}"}
                status = 503
        else:
            payload = {"error": "Not found"}
            status = 404

        body = json.dumps(payload, default=json_value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), DashboardHandler)
    print("TPVS visualization API listening on http://127.0.0.1:8000")
    server.serve_forever()
