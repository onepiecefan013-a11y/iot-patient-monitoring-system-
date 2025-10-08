from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from datetime import datetime
import requests
import urllib.parse
import logging
import time  # ADD THIS IMPORT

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
        # Format URL according to Blynk documentation
        if isinstance(value, str):
            # For string values (like status)
            encoded_value = urllib.parse.quote(value)
            url = f"{BLYNK_BASE_URL}/update?token={BLYNK_AUTH_TOKEN}&{vpin}={encoded_value}"
        else:
            # For numeric values
            url = f"{BLYNK_BASE_URL}/update?token={BLYNK_AUTH_TOKEN}&{vpin}={value}"
        
        logger.info(f"🔗 Blynk URL: {url}")
        
        response = requests.get(url, timeout=10)
        
        if response.status_code == 200:
            logger.info(f"✅ Blynk: Sent {value} to {vpin}")
            return True
        else:
            logger.error(f"❌ Blynk API error for {vpin}: {response.status_code} - {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Blynk connection error for {vpin}: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ Unexpected error sending to Blynk {vpin}: {e}")
        return False

def update_blynk_dashboard(heart_rate, spO2, ecg_value):
    """Update all Blynk widgets with new sensor data"""
    status = check_critical(heart_rate, spO2)
    
    # Send data to Blynk with proper virtual pins
    results = []
    
    # V0 - Heart Rate (numeric)
    results.append(send_to_blynk("V0", heart_rate))
    
    # V1 - SpO2 (numeric) 
    results.append(send_to_blynk("V1", spO2))
    
    # V2 - ECG Value (numeric)
    results.append(send_to_blynk("V2", ecg_value))
    
    # V3 - Status (string)
    results.append(send_to_blynk("V3", status))
    
    # Check success rate
    success_count = sum(results)
    logger.info(f"📊 Blynk update: {success_count}/4 successful")
    
    return status

def test_blynk_connection():
    """Test Blynk connection on startup"""
    logger.info("🔗 Testing Blynk connection...")
    
    test_data = [
        ("V0", 72),   # Heart Rate
        ("V1", 98),   # SpO2
        ("V2", 1024), # ECG
        ("V3", "Connection Test") # Status
    ]
    
    success_count = 0
    for vpin, value in test_data:
        if send_to_blynk(vpin, value):
            success_count += 1
        time.sleep(1)  # Avoid rate limiting
    
    logger.info(f"🧪 Blynk test: {success_count}/4 successful")
    return success_count == 4

@app.route('/api/sensor-data', methods=['POST'])
def receive_sensor_data():
    try:
        if not request.is_json:
            return jsonify({"status": "error", "message": "Request must be JSON"}), 400
        
        data = request.get_json()
        logger.info(f"📨 Received data: {data}")
        
        # Validate required fields
        if 'heart_rate' not in data or 'spO2' not in data:
            return jsonify({"status": "error", "message": "Missing heart_rate or spO2"}), 400
        
        # Extract sensor data
        heart_rate = float(data.get('heart_rate', 0))
        spO2 = float(data.get('spO2', 0))
        ecg_value = int(data.get('ecg_value', 0))
        data_type = data.get('data_type', 'sensor_data')
        message = data.get('message', 'No message')
        
        # Add timestamp
        current_time = datetime.now()
        
        # Update latest data
        latest_data.update({
            "heart_rate": heart_rate,
            "spO2": spO2,
            "ecg_value": ecg_value,
            "last_update": current_time.strftime("%Y-%m-%d %H:%M:%S"),
            "data_count": latest_data["data_count"] + 1,
            "message": message,
            "data_type": data_type
        })
        
        logger.info(f"📊 Sensor Data - HR: {heart_rate}, SpO2: {spO2}%, ECG: {ecg_value}")
        
        # Update Blynk dashboard
        status = update_blynk_dashboard(heart_rate, spO2, ecg_value)
        latest_data["status"] = status
        
        response = {
            "status": "success", 
            "message": "Data received and sent to Blynk",
            "blynk_status": status,
            "timestamp": current_time.isoformat(),
            "blynk_success": "Data sent to virtual pins V0, V1, V2, V3"
        }
        
        return jsonify(response), 200
        
    except Exception as e:
        logger.error(f"❌ Error processing data: {e}")
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route('/api/sensor-data', methods=['GET'])
def get_sensor_data():
    return jsonify(latest_data)

@app.route('/api/blynk-test', methods=['GET'])
def test_blynk_endpoint():
    """Test Blynk connection via API"""
    try:
        success = test_blynk_connection()
        return jsonify({
            "status": "success" if success else "partial",
            "message": "Blynk connection test completed",
            "blynk_test": success
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy", 
        "service": "ESP32-Blynk Bridge",
        "timestamp": datetime.now().isoformat(),
        "latest_data": latest_data,
        "blynk_token": "Configured" if BLYNK_AUTH_TOKEN else "Missing"
    })

@app.route('/')
def dashboard():
    return render_template('dashboard.html', data=latest_data)

@app.route('/data')
def get_data():
    return jsonify(latest_data)

if __name__ == '__main__':
    print("🚀 ESP32 Health Monitor Dashboard Starting...")
    print("📍 Web Dashboard: http://0.0.0.0:5000")
    print("🔗 Blynk Token:", "Configured" if BLYNK_AUTH_TOKEN else "MISSING!")
    
    # Test Blynk connection on startup
    try:
        print("🧪 Testing Blynk connection...")
        test_blynk_connection()
    except Exception as e:
        print(f"❌ Blynk test failed: {e}")
    
    print("📡 Waiting for ESP32 data...")
    
    app.run(host='0.0.0.0', port=5000, debug=True)