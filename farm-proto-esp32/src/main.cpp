#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

// === WiFi Credentials === 
const char* ssid     = "Wokwi-GUEST"; // wifi ssid
const char* password = ""; // wifi password

// === MQTT Broker
const char* mqtt_server = "broker.hivemq.com";
const int   mqtt_port   = 1883;
const char* mqtt_client_id = "clientId-sdRj6lXGAr";
const char* mqtt_topic  = "sensors/farm";

WiFiClientSecure espClient;
PubSubClient client(espClient);

// Reconnect to MQTT
void reconnect() {
  while (!client.connected()) {
    Serial.print("Connecting to MQTT...");
    if (client.connect(mqtt_client_id)) {
      Serial.println("connected!");
    } else {
      Serial.print("failed, rc=");
      Serial.print(client.state());
      Serial.println(" retry in 5s");
      delay(5000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  
  analogReadResolution(12);

  espClient.setInsecure();

  // Connect to WiFi
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi...");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected! IP: " + WiFi.localIP().toString());

  // Setup MQTT
  client.setServer(mqtt_server, mqtt_port);
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop();  // Handle MQTT keep-alive

  // Read sensors (pots in Wokwi)
  int phRaw    = analogRead(35);
  float ph     = map(phRaw, 0, 4095, 400, 800) / 100.0;  // 4.0 to 8.0

  int moistRaw = analogRead(35);
  int moisture = map(moistRaw, 0, 4095, 0, 100);         // 0-100%

  // Create JSON payload
  StaticJsonDocument<200> doc;
  doc["ph"]       = ph;
  doc["moisture"] = moisture;
  doc["ts"]       = millis() / 1000;  // seconds since boot

  char jsonBuffer[200];
  serializeJson(doc, jsonBuffer);

  // Publish
  Serial.printf("Publishing: %s\n", jsonBuffer);
  client.publish(mqtt_topic, jsonBuffer);

  delay(10000);  // every 10 seconds
}