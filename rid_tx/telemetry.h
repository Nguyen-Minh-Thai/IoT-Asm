// telemetry.h - log CSV qua Serial
#pragma once
#include <Arduino.h>
#include "utm.h"

// Ten cot, phai khop thu tu voi telemetry_format
#define TELEMETRY_COLUMNS "ms,utc,lat,lon,alt_msl,alt_agl,speed_kn,heading,sats,tx,err,heap"

void        telemetry_header(void);                             // in dong header
const char *telemetry_line(const UTM_data *d);                  // in dong du lieu, tra ve dong vua in

// Ghi dong du lieu vao buf, tra ve so ky tu
size_t telemetry_format(char *buf, size_t n, const UTM_data *d,
                        uint32_t ms, uint32_t tx, uint32_t err, uint32_t heap);
