// gps_source.h - doc du lieu module GPS (NMEA qua UART1)
#pragma once
#include <Arduino.h>
#include "utm.h"

// Mo UART GPS
void gps_begin(void);

// Doc du lieu UART vao bo phan tich NMEA, goi moi vong loop()
void gps_poll(void);

// Dien UTM_data va dong bo dong ho; true khi co fix va du ve tinh
bool gps_step(UTM_data *d);

// Lay vi tri home (fix dat chuan dau tien); tra ve false khi chua co
bool gps_home(double *lat, double *lon, float *alt_msl_m);

// Dat Home thanh vi tri GPS hien tai; chi thanh cong khi fix dang hop le
bool gps_set_home_to_current(void);
