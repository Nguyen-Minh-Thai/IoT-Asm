// config.h - hang so cau hinh cua firmware rid_tx
#pragma once

#define FW_VERSION "1.1.13"

// --- Dinh danh Remote ID (ASTM F3411) ---
#define UAV_ID "LAB-ESP32-0004"
#define OPERATOR_ID "LAB-OPERATOR-10"
#define SELF_ID_TEXT "MY DRONE V3.0"

// --- Nhip va thoi gian ---
#define DATA_PERIOD_MS 1000   // chu ky cap nhat du lieu va in log (ms)
#define BOOT_DELAY_MS 500     // cho cong USB san sang (ms)
#define FIRST_TX_WARN_MS 5000 // nguong canh bao chua phat duoc goi BLE (ms)
#define CLOCK_START_EPOCH                                                      \
  1792122556UL // gio tam truoc khi dong bo GPS (2026-10-16 03:49:16 UTC)

// --- Chan ---
#define STATUS_LED_PIN 48 // D13, LED xanh, sang khi HIGH
#define GPS_RX_PIN 6      // D3, noi TX cua GPS
#define GPS_TX_PIN 7      // D4, noi RX cua GPS

// --- GPS (M5Stack GPS/BDS Unit v1.1) ---
#define GPS_BAUD 115200
#define GPS_UART_7N1 0          // 1: UART 7N1, 0: UART 8N1
#define GPS_FIX_MAX_AGE_MS 2000 // du lieu cu hon muc nay coi nhu mat fix (ms)
#define GPS_CLOCK_SYNC_MS 60000 // chu ky dong bo dong ho theo gio GPS (ms)
#define GPS_MIN_SPEED_KN 1      // duoi muc nay giu huong cu (kn)

// --- Log trong flash (LittleFS), doc lai bang lenh d ---
#ifndef FLASH_LOG_ENABLE
#define FLASH_LOG_ENABLE 0 // Tam tat ghi log vao flash de kiem tra crash LittleFS
#endif
#define FLASH_LOG_MIN_FREE                                                     \
  16384 // con trong it hon muc nay thi ngung ghi (byte)
#define FLASH_LOG_CHECK_LINES                                                  \
  60 // kiem tra dung luong trong sau moi so dong nay
#define FLASH_LOG_KEEP_FILES                                                   \
  10 // chi giu so file log gan nhat nay, moi lan cap nguon la 1 file

// --- WiFi Configuration (STA Mode) ---
#define WIFI_ENABLE 1
#define WIFI_SSID "Aaa"       // TODO: Thay bang ten WiFi/Hotspot cua ban
#define WIFI_PASSWORD "nothing13"   // TODO: Thay bang mat khau WiFi
#define WIFI_CONNECT_TIMEOUT 15000 // Timeout (ms)

// --- Local Web Server (T7) ---
#define WEB_SERVER_PORT 80

// --- CoreIOT / ThingsBoard MQTT (T8, T11, T13, T14) ---
#define MQTT_ENABLE 1
#define MQTT_SERVER                                                            \
  "10.167.199.71" // Dia chi IP Gateway PC cua ban trong mang WiFi
#define MQTT_PORT 1883
#define MQTT_DEVICE_TOKEN                                                      \
  "keluea4umrygsk43otm8"           // Access Token tao tren CoreIOT
#define MQTT_TELEMETRY_PERIOD 3000 // Gui telemetry len MQTT moi 3s

// --- Kiem tra cau hinh luc bien dich ---
static_assert(sizeof(UAV_ID) > 1, "UAV_ID khong duoc rong");
static_assert(sizeof(OPERATOR_ID) > 1, "OPERATOR_ID khong duoc rong");
static_assert(sizeof(UAV_ID) - 1 <= 20,
              "UAV_ID toi da 20 ky tu (ODID_ID_SIZE)");
static_assert(sizeof(OPERATOR_ID) - 1 <= 20,
              "OPERATOR_ID toi da 20 ky tu (ODID_ID_SIZE)");
static_assert(sizeof(SELF_ID_TEXT) - 1 <= 23,
              "SELF_ID_TEXT toi da 23 ky tu (ODID_STR_SIZE)");
static_assert(DATA_PERIOD_MS >= 100, "DATA_PERIOD_MS qua nho");
static_assert(FLASH_LOG_KEEP_FILES >= 1 && FLASH_LOG_KEEP_FILES <= 100,
              "FLASH_LOG_KEEP_FILES trong khoang 1..100");
