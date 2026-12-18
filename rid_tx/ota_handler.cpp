// ota_handler.cpp - Logic stream file binary qua HTTP bang FreeRTOS Task doc lap
#include "ota_handler.h"
#include "config.h"
#include "wifi_manager.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <Update.h>
#include <esp_ota_ops.h>

static bool in_progress = false;
static int current_progress = 0;
static char status_msg[128] = "IDLE";
static char pending_url[256] = "";

void ota_begin(void) {
  const esp_partition_t *running = esp_ota_get_running_partition();
  if (running) {
    Serial.printf("# [OTA] Running partition: %s (address 0x%08x)\n", running->label, running->address);
  }
  snprintf(status_msg, sizeof(status_msg), "READY (FW: %s)", FW_VERSION);
}

void ota_service(void) {
  // FreeRTOS background task xu ly tu dong
}

static void ota_worker_task(void *param) {
  char url[256];
  strncpy(url, pending_url, sizeof(url) - 1);
  url[sizeof(url) - 1] = '\0';

  Serial.printf("# [OTA-TASK] Bat dau tai firmware tu: %s\n", url);
  snprintf(status_msg, sizeof(status_msg), "CONNECTING...");

  HTTPClient http;
  http.begin(url);
  http.setTimeout(15000);

  int httpCode = http.GET();
  if (httpCode != HTTP_CODE_OK) {
    Serial.printf("# [OTA-TASK] HTTP GET loi: %d\n", httpCode);
    snprintf(status_msg, sizeof(status_msg), "ERROR: HTTP %d", httpCode);
    http.end();
    in_progress = false;
    vTaskDelete(NULL);
    return;
  }

  int contentLength = http.getSize();
  Serial.printf("# [OTA-TASK] Kich thuoc file binary: %d bytes\n", contentLength);
  snprintf(status_msg, sizeof(status_msg), "DOWNLOADING: %d KB", contentLength / 1024);

  bool canBegin = Update.begin(contentLength > 0 ? contentLength : UPDATE_SIZE_UNKNOWN);
  if (!canBegin) {
    Serial.println("# [OTA-TASK] ERROR: Khong du bo nho cho phan vung OTA!");
    snprintf(status_msg, sizeof(status_msg), "ERROR: NO SPACE");
    http.end();
    in_progress = false;
    vTaskDelete(NULL);
    return;
  }

  WiFiClient *client = http.getStreamPtr();
  size_t written = 0;
  uint8_t buff[1024];
  int last_pct = -1;

  while (http.connected() && (contentLength <= 0 || written < (size_t)contentLength)) {
    size_t sizeAvailable = client->available();
    if (sizeAvailable) {
      int c = client->readBytes(buff, ((sizeAvailable > sizeof(buff)) ? sizeof(buff) : sizeAvailable));
      Update.write(buff, c);
      written += c;

      if (contentLength > 0) {
        int pct = (written * 100) / contentLength;
        current_progress = pct;
        if (pct != last_pct && (pct % 10 == 0 || pct == 100)) {
          last_pct = pct;
          Serial.printf("# [OTA-TASK] Tien trinh: %d%%\n", pct);
          snprintf(status_msg, sizeof(status_msg), "FLASHING: %d%%", pct);
        }
      }
    }
    vTaskDelay(pdMS_TO_TICKS(1));
  }

  if (Update.end()) {
    if (Update.isFinished()) {
      Serial.println("# [OTA-TASK] SUCCESS: Cap nhat Firmware thanh cong! Khoi dong lai...");
      snprintf(status_msg, sizeof(status_msg), "SUCCESS. REBOOTING...");
      http.end();
      vTaskDelay(pdMS_TO_TICKS(1500));
      ESP.restart();
    } else {
      Serial.println("# [OTA-TASK] ERROR: Update chua hoan tat day du!");
      snprintf(status_msg, sizeof(status_msg), "ERROR: UNFINISHED");
    }
  } else {
    Serial.printf("# [OTA-TASK] ERROR: Update loi ma: %d\n", Update.getError());
    snprintf(status_msg, sizeof(status_msg), "ERROR: CODE %d", Update.getError());
  }

  http.end();
  in_progress = false;
  vTaskDelete(NULL);
}

bool ota_start_update_from_url(const char* firmware_url) {
  if (!wifi_is_connected()) {
    Serial.println("# [OTA] ERROR: WiFi chua ket noi, khong the OTA!");
    snprintf(status_msg, sizeof(status_msg), "ERROR: WiFi Disconnected");
    return false;
  }

  if (in_progress) {
    Serial.println("# [OTA] WARNING: Dang trong qua trinh OTA khac!");
    return false;
  }

  strncpy(pending_url, firmware_url, sizeof(pending_url) - 1);
  pending_url[sizeof(pending_url) - 1] = '\0';
  in_progress = true;
  current_progress = 0;
  snprintf(status_msg, sizeof(status_msg), "STARTING...");

  // Tao task FreeRTOS doc lap de khong block WebServer va xu ly stream muot ma
  xTaskCreatePinnedToCore(
    ota_worker_task,
    "ota_task",
    8192,
    NULL,
    1,
    NULL,
    1
  );

  return true;
}

bool ota_is_updating(void) {
  return in_progress;
}

int ota_get_progress(void) {
  return current_progress;
}

const char* ota_get_status_message(void) {
  return status_msg;
}
