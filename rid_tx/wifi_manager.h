// wifi_manager.h - Quan ly ket noi WiFi che do STA non-blocking
#pragma once
#include <Arduino.h>

void wifi_begin(void);
void wifi_service(void);
bool wifi_is_connected(void);
String wifi_get_ip(void);
int wifi_get_rssi(void);

