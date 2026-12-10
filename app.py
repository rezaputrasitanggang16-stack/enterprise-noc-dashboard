import csv
import io
import json
import random
import socket
import sqlite3
from datetime import datetime
from flask import Flask, jsonify, render_template, request, Response

app = Flask(__name__)
DB_PATH = "noc_monitoring.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS health_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            device_id TEXT NOT NULL,
            device_name TEXT NOT NULL,
            category TEXT NOT NULL,
            ip_port TEXT NOT NULL,
            status TEXT NOT NULL,
            latency_ms REAL,
            metric_detail TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS incident_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            severity TEXT NOT NULL,
            device_name TEXT NOT NULL,
            description TEXT NOT NULL,
            resolved INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def load_devices():
    with open("devices.json", "r", encoding="utf-8") as f:
        return json.load(f)["devices"]


def check_tcp_port(ip, port, timeout=1.5):
    try:
        start = datetime.now()
        with socket.create_connection((ip, port), timeout=timeout):
            elapsed = round((datetime.now() - start).total_seconds() * 1000, 1)
            return True, elapsed
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False, None


def execute_health_scan(mode="normal"):
    """
    mode='normal'   : Simulasi kondisi sehat semua perangkat
    mode='outage'   : Simulasi gangguan ISP2 Remala & baterai UPS Eaton menurun
    mode='live'     : Pengecekan TCP Socket sungguhan ke IP jaringan
    """
    devices = load_devices()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.cursor()

    results = []
    for dev in devices:
        dev_id = dev["id"]
        name = dev["name"]
        category = dev["category"]
        ip = dev["ip"]
        port = dev["port"]
        ip_port = f"{ip}:{port}"
        metric_detail = "Operational"

        if mode == "live":
            is_up, latency = check_tcp_port(ip, port)
        elif mode == "outage":
            if dev_id == "RTR-02":  # Simulasi ISP2 Remala Down
                is_up, latency = False, None
            else:
                is_up = True
                latency = round(random.uniform(3.2, 24.5), 1)
        else:  # mode == "normal"
            is_up = True
            latency = round(random.uniform(2.0, 14.0), 1)

        status = "ONLINE" if is_up else "DOWN"

        # Cek khusus UPS Eaton
        if dev_id == "PWR-01" and is_up:
            battery = 22 if mode == "outage" else random.randint(95, 100)
            threshold = dev.get("battery_threshold", 30)
            metric_detail = f"Battery: {battery}% | Load: 42%"
            if battery < threshold:
                metric_detail = f"LOW BATTERY ({battery}%)"
                cursor.execute(
                    "INSERT INTO incident_logs (timestamp, severity, device_name, description) VALUES (?, ?, ?, ?)",
                    (timestamp, "WARNING", name, f"UPS Battery dropped to {battery}% (Threshold: {threshold}%)"),
                )

        if not is_up:
            severity = "CRITICAL" if dev["critical"] else "WARNING"
            metric_detail = f"Port {port} Unreachable"
            cursor.execute(
                "INSERT INTO incident_logs (timestamp, severity, device_name, description) VALUES (?, ?, ?, ?)",
                (timestamp, severity, name, f"Connection timeout on {ip_port}"),
            )

        cursor.execute(
            """INSERT INTO health_logs 
               (timestamp, device_id, device_name, category, ip_port, status, latency_ms, metric_detail)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (timestamp, dev_id, name, category, ip_port, status, latency, metric_detail),
        )

        results.append({
            "id": dev_id,
            "name": name,
            "category": category,
            "ip_port": ip_port,
            "location": dev["location"],
            "status": status,
            "latency_ms": latency if latency is not None else 0,
            "metric_detail": metric_detail,
        })

    conn.commit()
    conn.close()
    return {"timestamp": timestamp, "mode": mode, "devices": results}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/scan", methods=["POST"])
def api_scan():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "normal")
    scan_result = execute_health_scan(mode=mode)
    return jsonify(scan_result)


@app.route("/api/dashboard-data", methods=["GET"])
def api_dashboard_data():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Ambil timestamp scan terakhir
    cursor.execute("SELECT timestamp FROM health_logs ORDER BY id DESC LIMIT 1")
    last_row = cursor.fetchone()
    if not last_row:
        conn.close()
        initial = execute_health_scan(mode="normal")
        conn = get_db_connection()
        cursor = conn.cursor()
        last_ts = initial["timestamp"]
    else:
        last_ts = last_row["timestamp"]

    cursor.execute("SELECT * FROM health_logs WHERE timestamp = ?", (last_ts,))
    latest_devices = [dict(row) for row in cursor.fetchall()]

    # Ambil 10 insiden terbaru
    cursor.execute("SELECT * FROM incident_logs ORDER BY id DESC LIMIT 10")
    incidents = [dict(row) for row in cursor.fetchall()]

    # Ambil histori latency 10 titik terakhir untuk ISP1 Indosat & ISP2 Remala
    cursor.execute("""
        SELECT timestamp, device_id, latency_ms 
        FROM health_logs 
        WHERE device_id IN ('RTR-01', 'RTR-02') 
        ORDER BY id DESC LIMIT 20
    """)
    wan_rows = [dict(row) for row in cursor.fetchall()][::-1]

    conn.close()
    return jsonify({
        "last_updated": last_ts,
        "devices": latest_devices,
        "incidents": incidents,
        "wan_history": wan_rows,
    })


@app.route("/api/export-incidents", methods=["GET"])
def export_incidents():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, timestamp, severity, device_name, description FROM incident_logs ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Incident ID", "Timestamp", "Severity", "Device Name", "Description"])
    for r in rows:
        writer.writerow([r["id"], r["timestamp"], r["severity"], r["device_name"], r["description"]])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=noc_incident_report.csv"},
    )


init_db()

if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)