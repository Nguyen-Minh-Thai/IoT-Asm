// telemetry.cpp - log CSV qua Serial
#include "telemetry.h"
#include "ble_stats.h"

void telemetry_header(void) {
  Serial.println("H," TELEMETRY_COLUMNS);
}

size_t telemetry_format(char *buf, size_t n, const UTM_data *d,
                        uint32_t ms, uint32_t tx, uint32_t err, uint32_t heap) {
  int k = snprintf(buf, n,
    "D,%lu,%04d-%02d-%02dT%02d:%02d:%02dZ,%.7f,%.7f,%.1f,%.1f,%d,%d,%d,%lu,%lu,%lu\n",
    (unsigned long) ms,
    d->years, d->months, d->days, d->hours, d->minutes, d->seconds,
    d->latitude_d, d->longitude_d, d->alt_msl_m, d->alt_agl_m,
    d->speed_kn, d->heading, d->satellites,
    (unsigned long) tx, (unsigned long) err, (unsigned long) heap);
  return (k < 0) ? 0 : (size_t) k;
}

const char *telemetry_line(const UTM_data *d) {
  static char buf[200];
  telemetry_format(buf, sizeof buf, d, millis(), ble_tx_cnt, ble_err_cnt, ESP.getFreeHeap());
  Serial.print(buf);
  return buf;
}
