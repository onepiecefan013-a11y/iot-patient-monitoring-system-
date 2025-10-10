from flask import Flask, request, jsonify
from flask_cors import CORS
from datetime import datetime
import requests
import urllib.parse
import logging
import threading
import time
import os

app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Blynk credentials
BLYNK_AUTH_TOKEN = "aeikpQZbivSOeYqg-uWHHWRQXuGHmhAG"
BLYNK_BASE_URL = "https://blynk.cloud/external/api"

# Store latest sensor data
latest_data = {
    "heart_rate": 0,
    "spO2": 0,
    "ecg_value": 0,
    "temperature": 0,
    "status": "No data received",
    "last_update": None,
    "data_count": 0
}

def check_critical(hr, spo2):
    """Return status string based on vitals"""
    if hr == 0 and spo2 == 0:
        return "No Sensor Data"
    elif hr > 140 or hr < 40:
        return "Critical Heart Rate"
    elif spo2 < 90:
        return "Low Oxygen Level"
    else:
        return "Normal Condition"

def send_to_blynk(vpin, value):
    """Send a value to Blynk virtual pin with proper error handling"""
    try:
        if isinstance(value, str):
            encoded_value = urllib.parse.quote(value)
            url = f"{BLYNK_BASE_URL}/update?token={BLYNK_AUTH_TOKEN}&{vpin}={encoded_value}"
        else:
            url = f"{BLYNK_BASE_URL}/update?token={BLYNK_AUTH_TOKEN}&{vpin}={value}"
        
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            logger.info(f"✅ Blynk: Sent {value} to {vpin}")
            return True
        else:
            logger.error(f"❌ Blynk API error for {vpin}: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        logger.error(f"❌ Error sending to Blynk {vpin}: {e}")
        return False

def update_blynk_dashboard(heart_rate, spO2, ecg_value, temperature):
    """Update all Blynk widgets with new sensor data"""
    status = check_critical(heart_rate, spO2)
    
    results = []
    results.append(send_to_blynk("V0", heart_rate))    # Heart Rate
    results.append(send_to_blynk("V1", spO2))         # SpO2
    results.append(send_to_blynk("V2", ecg_value))    # ECG
    results.append(send_to_blynk("V3", status))       # Status
    results.append(send_to_blynk("V4", temperature))  # Temperature
    
    success_count = sum(results)
    logger.info(f"📊 Blynk update: {success_count}/5 successful")
    
    return status

def test_blynk_connection():
    """Test Blynk connection on startup"""
    test_data = [
        ("V0", 72),
        ("V1", 98),
        ("V2", 1024),
        ("V3", "Connection Test"),
        ("V4", 36.5)
    ]
    success_count = 0
    for vpin, value in test_data:
        if send_to_blynk(vpin, value):
            success_count += 1
        time.sleep(1)
    logger.info(f"🧪 Blynk test: {success_count}/5 successful")
    return success_count == 5

@app.route('/api/sensor-data', methods=['POST'])
def receive_sensor_data():
    try:
        if not request.is_json:
            return jsonify({"status": "error", "message": "Request must be JSON"}), 400
        
        data = request.get_json()
        logger.info(f"📨 Received data: {data}")
        
        heart_rate = float(data.get('heart_rate', 0))
        spO2 = float(data.get('spO2', 0))
        ecg_value = int(data.get('ecg_value', 0))
        temperature = float(data.get('temperature', 0))
        message = data.get('message', 'No message')
        data_type = data.get('data_type', 'sensor_data')
        
        current_time = datetime.now()
        latest_data.update({
            "heart_rate": heart_rate,
            "spO2": spO2,
            "ecg_value": ecg_value,
            "temperature": temperature,
            "last_update": current_time.strftime("%Y-%m-%d %H:%M:%S"),
            "data_count": latest_data["data_count"] + 1,
            "message": message,
            "data_type": data_type
        })
        
        logger.info(f"📊 Sensor Data - HR: {heart_rate}, SpO2: {spO2}%, ECG: {ecg_value}, Temp: {temperature}°C")
        
        # Update Blynk
        status = update_blynk_dashboard(heart_rate, spO2, ecg_value, temperature)
        latest_data["status"] = status
        
        return jsonify({
            "status": "success",
            "message": "Data received and sent to Blynk",
            "blynk_status": status,
            "timestamp": current_time.isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error processing data: {e}")
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route('/api/sensor-data', methods=['GET'])
def get_sensor_data():
    return jsonify(latest_data)

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "ESP32-Blynk Bridge",
        "timestamp": datetime.now().isoformat(),
        "latest_data": latest_data
    })

# ---------------- Render-ready startup ----------------
def startup_tasks():
    try:
        test_blynk_connection()
    except Exception as e:
        logger.error(f"❌ Blynk test failed: {e}")

if __name__ == '__main__':
    threading.Thread(target=startup_tasks, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
