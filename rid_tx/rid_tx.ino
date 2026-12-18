// rid_tx.ino - phat Remote ID qua BLE, dong thoi ho tro Web Server (T7) va OTA (T14)
#include "id_open.h"
#include "config.h"
#include "ble_stats.h"
#include "telemetry.h"
#include "status_led.h"
#include "gps_source.h"
#include "flash_log.h"
#include "wifi_manager.h"
#include "ota_handler.h"
#include "web_server.h"
#include <stdarg.h>

static ID_OpenDrone   squitter;
static UTM_parameters utm_parameters;
static UTM_data       utm_data;        // dung chung cho gps_source va id_open

// In ghi chu ra Serial va ghi vao flash
static void note(const char *fmt, ...) {
  char buf[160];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  Serial.print(buf);
  flash_log_write(buf);
}

// Ghi ngay gio UTC hien tai vao UTM_data
static void fill_time(UTM_data *d) {
  struct timeval tv;
  gettimeofday(&tv, NULL);
  const time_t secs = tv.tv_sec;
  struct tm g;
  gmtime_r(&secs, &g);
  d->years = g.tm_year + 1900;  d->months  = g.tm_mon + 1;  d->days    = g.tm_mday;
  d->hours = g.tm_hour;         d->minutes = g.tm_min;      d->seconds = g.tm_sec;
  d->csecs = tv.tv_usec / 10000;
}

// Khoi tao ban tin Basic ID, Operator ID, Self ID
static void init_identity(void) {
  memset(&utm_parameters, 0, sizeof(utm_parameters));
  strncpy(utm_parameters.UAV_id,       UAV_ID,      sizeof(utm_parameters.UAV_id) - 1);
  strncpy(utm_parameters.UAS_operator, OPERATOR_ID, sizeof(utm_parameters.UAS_operator) - 1);
  utm_parameters.UA_type  = ODID_UATYPE_HELICOPTER_OR_MULTIROTOR;
  utm_parameters.ID_type  = ODID_IDTYPE_SERIAL_NUMBER;
  utm_parameters.ID_type2 = ODID_IDTYPE_NONE;
  squitter.init(&utm_parameters);
  squitter.set_self_id(SELF_ID_TEXT);
  note("# identity uav=%s operator=%s self_id=%s\n", UAV_ID, OPERATOR_ID, SELF_ID_TEXT);
}

// Dien utm_data tu GPS va chot home lan dau; true khi vi tri hop le
static bool update_from_gps(UTM_data *d) {
  const bool ok = gps_step(d);
  if (gps_home(&d->base_latitude, &d->base_longitude, &d->base_alt_m)) {
    d->base_valid = 1;
  }
  return ok;
}

static void handle_serial(void) {
  while (Serial.available()) {
    const char c = Serial.read();
    switch (c) {
      case 'h': telemetry_header(); break;
      case 'v': Serial.printf("# fw=%s\n", FW_VERSION); break;
      case 'l': flash_log_list(); break;
      case 'd': flash_log_dump(); break;
      case 'E': flash_log_erase(); flash_log_write("H," TELEMETRY_COLUMNS "\n"); break;
      case '?': Serial.println("# h=header v=version l=list d=dump E=erase"); break;
      default:  break;
    }
  }
}

// In thoi diem phat goi BLE dau tien, hoac canh bao neu qua FIRST_TX_WARN_MS chua phat duoc
static void report_first_tx(void) {
  static bool done = false, warned = false;
  if (done) return;
  if (ble_tx_cnt > 0) {
    done = true;
    note("# first_tx ms=%lu\n", (unsigned long) millis());
  } else if (!warned && millis() > FIRST_TX_WARN_MS) {
    warned = true;
    note("# CANH BAO: sau %d ms van chua phat duoc goi BLE nao (ble_err=%lu)\n",
         FIRST_TX_WARN_MS, (unsigned long) ble_err_cnt);
  }
}

// true neu khong co loi BLE moi tu lan goi truoc
static bool ble_healthy(void) {
  static uint32_t last_err = 0;
  const bool ok = (ble_err_cnt == last_err);
  last_err = ble_err_cnt;
  return ok;
}

void setup() {
  Serial.begin(115200);
  delay(BOOT_DELAY_MS);
  flash_log_begin();                                        // truoc moi note() de file co dong boot
  note("# rid_tx boot fw=%s reset_reason=%d\n", FW_VERSION, (int) esp_reset_reason());

  struct timeval tv = { (time_t) CLOCK_START_EPOCH, 0 };   // gio tam, den khi dong bo GPS
  settimeofday(&tv, NULL);

  led_begin();
  init_identity();
  memset(&utm_data, 0, sizeof(utm_data));                  // base_valid = 0: chua co home
  gps_begin();
  note("# gps uart rx=GPIO%d tx=GPIO%d baud=%d %s, cho fix...\n",
       GPS_RX_PIN, GPS_TX_PIN, GPS_BAUD, GPS_UART_7N1 ? "7N1" : "8N1");

  // [T14] Khoi tao module OTA
  ota_begin();

  // [T7 & T14] Ket noi WiFi va khoi chay Local Web Server
  wifi_begin();
  web_server_begin();

  fill_time(&utm_data);
  telemetry_header();
  flash_log_write("H," TELEMETRY_COLUMNS "\n");
}

void loop() {
  static uint32_t last_tick = millis();

  handle_serial();
  report_first_tx();
  gps_poll();

  // Duy tri WiFi, Web Server va OTA
  wifi_service();
  web_server_service();
  ota_service();

  if (millis() - last_tick >= DATA_PERIOD_MS) {
    last_tick += DATA_PERIOD_MS;
    const bool fix_ok = update_from_gps(&utm_data);
    fill_time(&utm_data);
    flash_log_write(telemetry_line(&utm_data));
    led_tick(fix_ok, ble_healthy());

    // Cap nhat du lieu moi nhat vao Web Server local (T7)
    web_server_update_gps(&utm_data);
  }

  led_service();

  // Khong phat BLE khi dang trong qua trinh OTA de danh uu tien mang va flash
  if (!ota_is_updating()) {
    squitter.transmit(&utm_data);
  }
}
