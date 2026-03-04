from flask import Flask, jsonify
import paho.mqtt.client as mqtt
import json
import csv
import time
from datetime import datetime
import joblib
import os
import ssl

app = Flask(__name__)

# ======================
# CONFIGURATION
# ======================
MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 8883                        
MQTT_TOPIC_SUB = "sensors/farm"         
MQTT_TOPIC_PUB = "commands/farm"        
MQTT_CLIENT_ID = "clientId-python-subscriber"

CSV_FILE = "data.csv"                   
MODEL_PATH = "yield_model_linear.pkl"   

# ======================
# LOAD ML MODEL
# ======================
model = None
if os.path.exists(MODEL_PATH):
    try:
        model = joblib.load(MODEL_PATH)
        print(f"ML model loaded successfully from {MODEL_PATH}")
    except Exception as e:
        print(f"Error loading model: {e}")
else:
    print(f"Warning: ML model not found at {MODEL_PATH}. Using rules only.")

# ======================
# MQTT CALLBACKS
# ======================
def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("Connected to MQTT broker successfully")
        client.subscribe(MQTT_TOPIC_SUB)
        print(f"Subscribed to topic: {MQTT_TOPIC_SUB}")
    else:
        print(f"Failed to connect, return code {rc}")

def on_message(client, userdata, msg):
    try:
        payload = msg.payload.decode('utf-8')
        data = json.loads(payload)
        print(f"Received from {msg.topic}: {data}")

        # Add timestamp
        data['received_at'] = datetime.now().isoformat()

        # Save to CSV
        file_exists = os.path.isfile(CSV_FILE)
        with open(CSV_FILE, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['received_at', 'ph', 'moisture', 'ts'])
            if not file_exists:
                writer.writeheader()
            writer.writerow(data)

        # Phase 1: Simple rule-based recommendation
        ph = data.get('ph', 7.0)
        moisture = data.get('moisture', 50)
        recommendation = "OK"

        if ph < 5.8:
            recommendation = "Apply Lime (pH too low)"
        elif ph > 7.2:
            recommendation = "Apply sulfur (pH too high)"

        # Phase 2: ML prediction
        predicted_yield = None
        if model:
            try:
                # Prepare features: [ph, moisture, fertilizer]
                # Default fertilizer to 50 if not in payload
                fertilizer = data.get('fertilizer', 50.0)
                features = [[ph, moisture, fertilizer]]
                predicted_yield = model.predict(features)[0]
                print(f"Predicted yield: {predicted_yield:.2f}")

                # Enhance recommendation with prediction
                if predicted_yield < 5.0:
                    recommendation = f"Low predicted yield ({predicted_yield:.2f}). Increase fertilizer or correct pH."
                elif predicted_yield < 6.5:
                    recommendation += f" (moderate yield: {predicted_yield:.2f})"
            except Exception as e:
                print(f"Prediction error: {e}")
                recommendation += " (prediction failed)"

        print(f"Final recommendation: {recommendation}")

        # Publish command back to device (closes the feedback loop)
        command_payload = {
            "recommendation": recommendation,
            "predicted_yield": round(float(predicted_yield), 2) if predicted_yield is not None else None,
            "timestamp": data['received_at']
        }
        client.publish(MQTT_TOPIC_PUB, json.dumps(command_payload))
        print(f"Published command to {MQTT_TOPIC_PUB}: {command_payload}")

    except json.JSONDecodeError:
        print(f"Invalid JSON received: {payload}")
    except Exception as e:
        print(f"Error processing message: {e}")

# ======================
# MQTT CLIENT SETUP WITH TLS
# ======================
client = mqtt.Client(client_id=MQTT_CLIENT_ID, protocol=mqtt.MQTTv311)
client.tls_set(ca_certs=None, certfile=None, keyfile=None, cert_reqs=ssl.CERT_NONE,
               tls_version=ssl.PROTOCOL_TLSv1_2, ciphers=None)
client.tls_insecure_set(True)

client.on_connect = on_connect
client.on_message = on_message

try:
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    client.loop_start()
except Exception as e:
    print(f"Connection failed: {e}")

# ======================
# FLASK ROUTES
# ======================
@app.route('/')
def home():
    status = "running" if client.is_connected() else "MQTT disconnected"
    return jsonify({
        "status": "Flask MQTT Subscriber active",
        "mqtt_connected": client.is_connected(),
        "mqtt_status": status,
        "subscribed_topic": MQTT_TOPIC_SUB,
        "publish_topic": MQTT_TOPIC_PUB
    })

@app.route('/health')
def health():
    return jsonify({"status": "healthy", "mqtt_connected": client.is_connected()}), 200

if __name__ == '__main__':
    print("Starting Flask + Secure MQTT Subscriber...")
    print(f"Listening for messages on {MQTT_TOPIC_SUB}")
    print(f"Sending commands to {MQTT_TOPIC_PUB}")
    app.run(debug=True, host='0.0.0.0', port=5000)