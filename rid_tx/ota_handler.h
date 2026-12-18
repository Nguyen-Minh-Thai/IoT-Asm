// ota_handler.h - Xu ly cap nhat firmware qua OTA (Asynchronous & Background Task)
#pragma once
#include <Arduino.h>

void ota_begin(void);
void ota_service(void);

// Kich hoat tai va flash firmware tu mot duong dan HTTP URL
bool ota_start_update_from_url(const char* firmware_url);

// Trang thai OTA hien tai
bool ota_is_updating(void);
int  ota_get_progress(void);
const char* ota_get_status_message(void);
