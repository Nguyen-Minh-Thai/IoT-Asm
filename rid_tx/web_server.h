// web_server.h - Local Web Server cho phep giam sat truc tiep tren ESP32 (T7)
#pragma once
#include <Arduino.h>
#include "utm.h"

void web_server_begin(void);
void web_server_service(void);
void web_server_update_gps(const UTM_data *d);

