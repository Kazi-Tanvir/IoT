#!/usr/bin/env python3
"""
fake-esp32.py — Simulates the ESP32 Desk Station for backend development.

Sends random sensor data to the backend every 5 seconds and polls for commands.
Conforms to the JSON schemas in 01-interface-contracts.md §3.

Usage:
    pip install requests
    python fake-esp32.py

Environment variables (optional):
    BACKEND_URL  — Backend base URL (default: http://localhost:3001)
    API_KEY      — API key for authentication (default: desk-station-secret-key-2026)
    DEVICE_ID    — Device identifier (default: desk-station-01)
    INTERVAL     — Seconds between cycles (default: 5)
"""

import os
import sys
import time
import random
import json

try:
    import requests
except ImportError:
    print("ERROR: 'requests' library not found.")
    print("Install it with:  pip install requests")
    sys.exit(1)

# --- Configuration (from environment or defaults) ---
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:3001")
API_KEY = os.environ.get("API_KEY", "desk-station-secret-key-2026")
DEVICE_ID = os.environ.get("DEVICE_ID", "desk-station-01")
INTERVAL = int(os.environ.get("INTERVAL", "5"))

# --- Headers ---
HEADERS = {
    "Content-Type": "application/json",
    "X-API-Key": API_KEY,
}

# --- Simulated state ---
relay_state = False
auto_mode = True
boot_time = time.time()

# --- Air quality classification (matches config.h thresholds) ---
AQ_GOOD_MAX = 1200
AQ_MODERATE_MAX = 2200


def classify_air_quality(raw_adc: int) -> str:
    """Classify air quality from raw ADC value, matching firmware thresholds."""
    if raw_adc < AQ_GOOD_MAX:
        return "good"
    elif raw_adc < AQ_MODERATE_MAX:
        return "moderate"
    else:
        return "poor"


def generate_sensor_data() -> dict:
    """Generate a random but realistic sensor payload matching §3.1 schema."""
    global relay_state, auto_mode

    temperature = round(random.uniform(22.0, 35.0), 1)
    humidity = round(random.uniform(40.0, 80.0), 1)
    air_quality_raw = random.randint(200, 3000)
    air_quality_level = classify_air_quality(air_quality_raw)
    uptime_s = int(time.time() - boot_time)

    # Simulate auto-threshold behaviour
    if auto_mode:
        if temperature > 30.0:
            relay_state = True
        elif temperature < 28.0:
            relay_state = False

    return {
        "device_id": DEVICE_ID,
        "timestamp": int(time.time()),
        "sensors": {
            "temperature": temperature,
            "humidity": humidity,
            "air_quality_raw": air_quality_raw,
            "air_quality_level": air_quality_level,
        },
        "relay_state": relay_state,
        "auto_mode": auto_mode,
        "wifi_rssi": random.randint(-70, -30),
        "uptime_s": uptime_s,
    }


def post_sensor_data(data: dict) -> bool:
    """POST sensor data to the backend. Returns True on success."""
    url = f"{BACKEND_URL}/api/sensor-data"
    try:
        resp = requests.post(url, json=data, headers=HEADERS, timeout=3)
        if resp.status_code == 201:
            print(f"  ✅ POST sensor data → 201 OK")
            return True
        else:
            print(f"  ❌ POST sensor data → {resp.status_code}: {resp.text[:100]}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"  ❌ POST failed: Cannot connect to {url}")
        print(f"     Is the backend running? Try: python fake-backend.py")
        return False
    except requests.exceptions.Timeout:
        print(f"  ❌ POST failed: Timeout after 3 seconds")
        return False


def poll_commands() -> list:
    """GET pending commands from the backend. Returns list of command objects."""
    url = f"{BACKEND_URL}/api/commands?device_id={DEVICE_ID}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=3)
        if resp.status_code == 200:
            data = resp.json()
            commands = data.get("commands", [])
            if commands:
                print(f"  📥 Received {len(commands)} command(s):")
                for cmd in commands:
                    print(f"     → {cmd['action']}: {json.dumps(cmd.get('params', {}))}")
            else:
                print(f"  📭 No pending commands")
            return commands
        else:
            print(f"  ❌ GET commands → {resp.status_code}")
            return []
    except requests.exceptions.ConnectionError:
        print(f"  ❌ GET commands failed: Cannot connect")
        return []
    except requests.exceptions.Timeout:
        print(f"  ❌ GET commands failed: Timeout")
        return []


def execute_command(cmd: dict):
    """Simulate executing a command (updates local state)."""
    global relay_state, auto_mode

    action = cmd.get("action", "")
    params = cmd.get("params", {})

    if action == "set_relay":
        relay_state = params.get("state", False)
        auto_mode = False  # Manual override disables auto
        print(f"     🔧 Relay set to {'ON' if relay_state else 'OFF'} (auto mode disabled)")
    elif action == "set_auto_mode":
        auto_mode = params.get("enabled", True)
        print(f"     🔧 Auto mode {'enabled' if auto_mode else 'disabled'}")
    else:
        print(f"     ⚠️  Unknown action '{action}' — ignored")


def ack_commands(command_ids: list):
    """POST command acknowledgements to the backend."""
    if not command_ids:
        return

    url = f"{BACKEND_URL}/api/commands/ack"
    payload = {
        "device_id": DEVICE_ID,
        "acked": command_ids,
    }
    try:
        resp = requests.post(url, json=payload, headers=HEADERS, timeout=3)
        if resp.status_code == 200:
            print(f"  ✅ ACKed {len(command_ids)} command(s)")
        else:
            print(f"  ❌ ACK failed: {resp.status_code}")
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        print(f"  ❌ ACK failed: Connection error")


def main():
    """Main loop — mimics the ESP32's non-blocking HTTP cycle."""
    print("=" * 60)
    print("  fake-esp32.py — ESP32 Simulator for Desk Station")
    print("=" * 60)
    print(f"  Backend URL : {BACKEND_URL}")
    print(f"  API Key     : {API_KEY[:10]}...")
    print(f"  Device ID   : {DEVICE_ID}")
    print(f"  Interval    : {INTERVAL}s")
    print("=" * 60)
    print("  Press Ctrl+C to stop\n")

    cycle = 0
    while True:
        cycle += 1
        print(f"\n--- Cycle {cycle} [{time.strftime('%H:%M:%S')}] ---")

        # Step 1: Generate and send sensor data
        data = generate_sensor_data()
        print(f"  📡 Temp={data['sensors']['temperature']}°C  "
              f"Hum={data['sensors']['humidity']}%  "
              f"AQ={data['sensors']['air_quality_raw']} ({data['sensors']['air_quality_level']})  "
              f"Relay={'ON' if data['relay_state'] else 'OFF'}  "
              f"Auto={'ON' if data['auto_mode'] else 'OFF'}")
        post_sensor_data(data)

        # Step 2: Poll for commands
        commands = poll_commands()

        # Step 3: Execute and ACK commands
        ack_ids = []
        for cmd in commands:
            execute_command(cmd)
            ack_ids.append(cmd.get("id", ""))
        ack_commands(ack_ids)

        # Wait for next cycle
        time.sleep(INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Stopped. Goodbye!")
        sys.exit(0)