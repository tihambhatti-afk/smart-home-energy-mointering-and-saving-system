/*
 * Smart Home Energy Monitor - ESP32 firmware
 * Sensor: INA219 (I2C) measuring a LOW-VOLTAGE DC load (max 26 V). Never connect mains.
 * Wiring: INA219 VCC->3V3, GND->GND, SDA->GPIO21, SCL->GPIO22,
 *         supply + -> INA219 VIN+, INA219 VIN- -> load +, load - -> supply -.
 * Libraries: Adafruit INA219 (install via Library Manager).
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_INA219.h>
#include "config.h"

Adafruit_INA219 ina219;
unsigned long lastSend = 0;

// Calibration: adjust after comparing with the reference meter (see docs/TEST_REPORT.md)
const float VOLTAGE_GAIN = 1.0, VOLTAGE_OFFSET = 0.0;
const float CURRENT_GAIN = 1.0, CURRENT_OFFSET_A = 0.0;

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Connecting to %s", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
  Serial.println(WiFi.status() == WL_CONNECTED ? " connected" : " failed, will retry");
}

float readAveraged(bool wantVoltage, int n = 10) {  // average to reduce noise
  float sum = 0;
  for (int i = 0; i < n; i++) {
    sum += wantVoltage ? (ina219.getBusVoltage_V() + ina219.getShuntVoltage_mV() / 1000.0f)
                       : (ina219.getCurrent_mA() / 1000.0f);
    delay(5);
  }
  return sum / n;
}

bool sendReading(float v, float i) {
  WiFiClientSecure client;
  client.setInsecure();  // For production, pin the server CA with client.setCACert(...)
  HTTPClient http;
  String url = String("https://") + SERVER_HOST + ":" + SERVER_PORT + "/api/readings";
  if (!http.begin(client, url)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  String body = String("{\"voltage\":") + String(v, 3) + ",\"current\":" + String(i, 4) + "}";
  int code = http.POST(body);
  http.end();
  Serial.printf("POST %s -> %d\n", body.c_str(), code);
  return code == 201;
}

void setup() {
  Serial.begin(115200);
  if (!ina219.begin()) { Serial.println("INA219 not found - check wiring"); }  // FR-10: sensor fault
  ina219.setCalibration_32V_2A();
  connectWifi();
}

void loop() {
  connectWifi();  // automatic recovery after a Wi-Fi drop
  if (millis() - lastSend >= SEND_INTERVAL_MS) {
    lastSend = millis();
    float v = readAveraged(true) * VOLTAGE_GAIN + VOLTAGE_OFFSET;
    float i = readAveraged(false) * CURRENT_GAIN + CURRENT_OFFSET_A;
    if (v < 0) v = 0;
    if (i < 0) i = 0;
    if (WiFi.status() == WL_CONNECTED) sendReading(v, i);
  }
}
