#!/usr/bin/env python3
"""
fake-backend.py — Simulates the Express backend for firmware development.

A minimal Flask server that:
  - Accepts POST /api/sensor-data (prints received data, returns 201)
  - Serves GET /api/commands (returns a configurable canned command)
  - Accepts POST /api/commands/ack (marks commands as done)
  - Serves GET /api/health (health check)

Conforms to the REST API in 01-interface-contracts.md §4.

Usage:
    pip install flask
    python fake-backend.py

Environment variables (optional):
    PORT     — Port to listen on (default: 3001)
    API_KEY  — Expected API key (default: desk-station-secret-key-2026)
"""

import os
import sys
import json
import uuid
import time
from datetime import datetime

try:
    from flask import Flask, request, jsonify
except ImportError:
    print("ERROR: 'flask' library not found.")
    print("Install it with:  pip install flask")
    sys.exit(1)

# --- Configuration ---
PORT = int(os.environ.get("PORT", "3001"))
API_KEY = os.environ.get("API_KEY", "desk-station-secret-key-2026")

app = Flask(__name__)

# --- In-memory storage ---
sensor_readings = []          # List of received sensor payloads
pending_commands = []          # List of commands waiting to be picked up
acked_command_ids = set()      # Set of acknowledged command IDs
reading_count = 0


def check_api_key():
    """Validate the X-API-Key header. Returns an error response or None."""
    key = request.headers.get("X-API-Key", "")
    if key != API_KEY:
        return jsonify({"error": "Unauthorized. Invalid or missing X-API-Key."}), 401
    return None


# ------------------------------------------------------------------
# Endpoints matching 01-interface-contracts.md §4.1 (ESP32 endpoints)
# ------------------------------------------------------------------

@app.route("/api/sensor-data", methods=["POST"])
def receive_sensor_data():
    """Accept sensor data from ESP32 (or fake-esp32.py)."""
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    global reading_count
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"error": "Invalid JSON body"}), 400

    # Basic validation (matches §3.1 rules)
    sensors = data.get("sensors", {})
    temp = sensors.get("temperature")
    humidity = sensors.get("humidity")

    if temp is not None and (temp < -40 or temp > 80):
        return jsonify({"error": f"temperature {temp} out of range [-40, 80]"}), 400
    if humidity is not None and (humidity < 0 or humidity > 100):
        return jsonify({"error": f"humidity {humidity} out of range [0, 100]"}), 400

    aq_level = sensors.get("air_quality_level", "")
    if aq_level and aq_level not in ("good", "moderate", "poor"):
        return jsonify({"error": f"air_quality_level must be good|moderate|poor"}), 400

    # Store reading
    reading_count += 1
    data["_received_at"] = datetime.now().isoformat()
    data["_id"] = reading_count
    sensor_readings.append(data)

    # Keep only last 100 readings in memory
    if len(sensor_readings) > 100:
        sensor_readings.pop(0)

    # Print to console for visibility
    print(f"\n📥 POST /api/sensor-data (#{reading_count})")
    print(f"   Temp={temp}°C  Hum={humidity}%  "
          f"AQ={sensors.get('air_quality_raw')} ({aq_level})  "
          f"Relay={'ON' if data.get('relay_state') else 'OFF'}  "
          f"Auto={'ON' if data.get('auto_mode') else 'OFF'}")

    return jsonify({"status": "ok", "id": reading_count}), 201


@app.route("/api/commands", methods=["GET"])
def get_commands():
    """Return pending commands for the ESP32."""
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    device_id = request.args.get("device_id", "desk-station-01")

    # Filter: only pending, not yet acked, for the right device, and not expired
    now = time.time()
    active = [
        cmd for cmd in pending_commands
        if cmd.get("_device_id") == device_id
        and cmd["id"] not in acked_command_ids
        and (now - cmd.get("_created_ts", now)) < 60  # Expire after 60s
    ]

    # Build response (strip internal fields)
    response_cmds = []
    for cmd in active:
        response_cmds.append({
            "id": cmd["id"],
            "action": cmd["action"],
            "params": cmd["params"],
            "created_at": cmd["created_at"],
        })

    if active:
        print(f"\n📤 GET /api/commands → returning {len(active)} command(s)")
    return jsonify({"commands": response_cmds}), 200


@app.route("/api/commands/ack", methods=["POST"])
def ack_commands():
    """Acknowledge that commands have been executed by the ESP32."""
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True)
    if not data or "acked" not in data:
        return jsonify({"error": "Missing 'acked' array in body"}), 400

    acked = data.get("acked", [])
    for cmd_id in acked:
        acked_command_ids.add(cmd_id)
    print(f"\n✅ ACK received for {len(acked)} command(s): {acked}")

    return jsonify({"status": "ok", "acked_count": len(acked)}), 200


# ------------------------------------------------------------------
# Dashboard-like endpoints (simplified for testing)
# ------------------------------------------------------------------

@app.route("/api/dashboard/current", methods=["GET"])
def dashboard_current():
    """Return the latest sensor reading (for dashboard testing)."""
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    if not sensor_readings:
        return jsonify({"error": "No sensor data yet"}), 404

    return jsonify(sensor_readings[-1]), 200


@app.route("/api/dashboard/command", methods=["POST"])
def dashboard_command():
    """Queue a command from the dashboard UI."""
    auth_error = check_api_key()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True)
    if not data or "action" not in data:
        return jsonify({"error": "Missing 'action' field"}), 400

    cmd_id = f"cmd-{uuid.uuid4().hex[:8]}"
    cmd = {
        "id": cmd_id,
        "action": data["action"],
        "params": data.get("params", {}),
        "created_at": int(time.time()),
        "_device_id": data.get("device_id", "desk-station-01"),
        "_created_ts": time.time(),
    }
    pending_commands.append(cmd)
    print(f"\n📝 Queued command: {cmd['action']} {json.dumps(cmd['params'])} (id={cmd_id})")

    return jsonify({"status": "queued", "command_id": cmd_id}), 201


# ------------------------------------------------------------------
# Admin: inject a test command from the terminal
# ------------------------------------------------------------------

@app.route("/api/test/inject-command", methods=["POST"])
def inject_command():
    """
    Test helper: inject a command manually.
    POST /api/test/inject-command
    Body: { "action": "set_relay", "params": { "state": true } }
    """
    data = request.get_json(silent=True)
    if not data or "action" not in data:
        return jsonify({"error": "Provide 'action' and optional 'params'"}), 400

    cmd_id = f"cmd-{uuid.uuid4().hex[:8]}"
    cmd = {
        "id": cmd_id,
        "action": data["action"],
        "params": data.get("params", {}),
        "created_at": int(time.time()),
        "_device_id": data.get("device_id", "desk-station-01"),
        "_created_ts": time.time(),
    }
    pending_commands.append(cmd)
    print(f"\n🧪 TEST: Injected command: {cmd['action']} {json.dumps(cmd['params'])}")

    return jsonify({"status": "injected", "command_id": cmd_id}), 201


# ------------------------------------------------------------------
# Health check
# ------------------------------------------------------------------

@app.route("/api/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "ok",
        "uptime": int(time.time() - app_start_time),
        "db": "in-memory (mock)",
        "readings_count": reading_count,
        "pending_commands": len([c for c in pending_commands if c["id"] not in acked_command_ids]),
    }), 200


# ------------------------------------------------------------------
# Startup
# ------------------------------------------------------------------

app_start_time = time.time()

if __name__ == "__main__":
    print("=" * 60)
    print("  fake-backend.py — Backend Simulator for Desk Station")
    print("=" * 60)
    print(f"  Listening on  : http://localhost:{PORT}")
    print(f"  API Key       : {API_KEY[:10]}...")
    print(f"  Health check  : http://localhost:{PORT}/api/health")
    print("=" * 60)
    print(f"  TIP: To inject a test command, run:")
    print(f"    curl -X POST http://localhost:{PORT}/api/test/inject-command \\")
    print(f'      -H "Content-Type: application/json" \\')
    print(f'      -d \'{{"action":"set_relay","params":{{"state":true}}}}\'')
    print("=" * 60)
    print()

    app.run(host="0.0.0.0", port=PORT, debug=True)