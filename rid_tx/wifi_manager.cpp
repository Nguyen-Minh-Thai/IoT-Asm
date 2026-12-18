// wifi_manager.cpp - Ket noi va duy tri WiFi khong gay block he thong
#include "wifi_manager.h"
#include "config.h"
#include <WiFi.h>

static bool wifi_connected = false;
static uint32_t last_reconnect_try = 0;
#define RECONNECT_INTERVAL_MS 10000

void wifi_begin(void) {
#if WIFI_ENABLE
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.printf("# [WIFI] Dang ket noi toi SSID: %s ...\n", WIFI_SSID);
  last_reconnect_try = millis();
#endif
}

void wifi_service(void) {
#if WIFI_ENABLE
  if (WiFi.status() == WL_CONNECTED) {
    if (!wifi_connected) {
      wifi_connected = true;
      Serial.printf("# [WIFI] Ket noi thanh cong! IP: %s (RSSI: %d dBm)\n",
                    WiFi.localIP().toString().c_str(), WiFi.RSSI());
    }
  } else {
    if (wifi_connected) {
      wifi_connected = false;
      Serial.println("# [WIFI] Mat ket noi WiFi! Dang thu lai...");
    }
    if (millis() - last_reconnect_try > RECONNECT_INTERVAL_MS) {
      last_reconnect_try = millis();
      WiFi.reconnect();
    }
  }
#endif
}

bool wifi_is_connected(void) {
#if WIFI_ENABLE
  return (WiFi.status() == WL_CONNECTED);
#else
  return false;
#endif
}

String wifi_get_ip(void) {
  if (wifi_is_connected()) {
    return WiFi.localIP().toString();
  }
  return "0.0.0.0";
}

int wifi_get_rssi(void) {
  if (wifi_is_connected()) {
    return WiFi.RSSI();
  }
  return 0;
}

