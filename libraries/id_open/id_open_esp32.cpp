/* id_open_esp32.cpp - phan rieng cho ESP32 (BLE, Wi-Fi)
 * Copyright (c) 2020-2023, Steve Jack. MIT licence.
 */

#if defined(ARDUINO_ARCH_ESP32)

#pragma GCC diagnostic warning "-Wunused-variable"

#include <Arduino.h>

#include "id_open.h"

#if ID_OD_WIFI

#include <WiFi.h>

#include <esp_system.h>
#include <esp_event.h>
#include <esp_event_loop.h>
#include <esp_wifi.h>
#include <esp_wifi_types.h>
#include <nvs_flash.h>

esp_err_t esp_wifi_80211_tx(wifi_interface_t ifx,const void *buffer,int len,bool en_sys_seq);

esp_err_t event_handler(void *,system_event_t *);

#if ESP32_WIFI_OPTION == 0
static const char          *password = "password";
#endif

static Stream              *Debug_Serial = &Serial;

#endif // WIFI

#if ID_OD_BT

#include "BLEDevice.h"

static esp_ble_adv_data_t   advData;
static esp_ble_adv_params_t advParams;

#endif // BT

void construct2() {

#if ID_OD_BT

  memset(&advData,0,sizeof(advData));

  advData.set_scan_rsp        = false;
  advData.include_name        = false;
  advData.include_txpower     = false;
  advData.min_interval        = 0x0006;
  advData.max_interval        = 0x0050;
  advData.flag                = (ESP_BLE_ADV_FLAG_GEN_DISC | ESP_BLE_ADV_FLAG_BREDR_NOT_SPT);

  memset(&advParams,0,sizeof(advParams));

  advParams.adv_int_min       = 0x0020;
  advParams.adv_int_max       = 0x0040;
  advParams.adv_type          = ADV_TYPE_NONCONN_IND;   // PATCH #4: non-connectable
  advParams.own_addr_type     = BLE_ADDR_TYPE_PUBLIC;
  advParams.channel_map       = ADV_CHNL_ALL;
  advParams.adv_filter_policy = ADV_FILTER_ALLOW_SCAN_ANY_CON_ANY;
  advParams.peer_addr_type    = BLE_ADDR_TYPE_PUBLIC;

#endif // ID_OD_BT

  return;
}

void init2(char *ssid,int ssid_length,uint8_t *WiFi_mac_addr,uint8_t wifi_channel) {

#if ID_OD_WIFI

  char                  text[128];
  int8_t                wifi_power;
  wifi_config_t         ap_config;
  static wifi_country_t country = {WIFI_COUNTRY_CC,1,WIFI_COUNTRY_NCHAN,20,WIFI_COUNTRY_POLICY_AUTO};

  memset(&ap_config,0,sizeof(ap_config));

#if ESP32_WIFI_OPTION

  WiFi.softAP(ssid,"password",wifi_channel);

  esp_wifi_get_config(WIFI_IF_AP,&ap_config);
  esp_wifi_set_config(WIFI_IF_AP,&ap_config);

#else

  wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();

  nvs_flash_init();
  tcpip_adapter_init();

  esp_event_loop_init(event_handler,NULL);
  esp_wifi_init(&init_cfg);
  esp_wifi_set_storage(WIFI_STORAGE_RAM);
  esp_wifi_set_mode(WIFI_MODE_AP);

  strcpy((char *) ap_config.ap.ssid,ssid);
  strcpy((char *) ap_config.ap.password,password);
  ap_config.ap.ssid_len        = strlen(ssid);
  ap_config.ap.channel         = (uint8_t) wifi_channel;
  ap_config.ap.authmode        = WIFI_AUTH_WPA2_PSK;
  ap_config.ap.ssid_hidden     = 0;
  ap_config.ap.max_connection  = 4;
  ap_config.ap.beacon_interval = 1000;

  esp_wifi_set_config(WIFI_IF_AP,&ap_config);
  esp_wifi_start();
  esp_wifi_set_ps(WIFI_PS_NONE);

#endif

  esp_wifi_set_country(&country);
  esp_wifi_set_bandwidth(WIFI_IF_AP,WIFI_BW_HT20);
  esp_wifi_get_max_tx_power(&wifi_power);
  esp_read_mac(WiFi_mac_addr,ESP_MAC_WIFI_STA);

  if (Debug_Serial) {

    sprintf(text,"esp_read_mac():  %02x:%02x:%02x:%02x:%02x:%02x\r\n",
            WiFi_mac_addr[0],WiFi_mac_addr[1],WiFi_mac_addr[2],
            WiFi_mac_addr[3],WiFi_mac_addr[4],WiFi_mac_addr[5]);
    Debug_Serial->print(text);
    sprintf(text,"max_tx_power():  %d dBm\r\n",(int) ((wifi_power + 2) / 4));   // don vi 0.25 dBm
    Debug_Serial->print(text);
    sprintf(text,"wifi country:    %s\r\n",country.cc);
    Debug_Serial->print(text);
  }

#endif // WIFI

#if ID_OD_BT

  BLEDevice::init(ssid);

  // BLEDevice::setPower() khong co tac dung, dat truc tiep qua esp_ble_tx_power_set
  esp_ble_tx_power_set(ESP_BLE_PWR_TYPE_DEFAULT,ESP_PWR_LVL_P9);
  esp_ble_tx_power_set(ESP_BLE_PWR_TYPE_ADV,ESP_PWR_LVL_P9);

  const esp_power_level_t power = esp_ble_tx_power_get(ESP_BLE_PWR_TYPE_DEFAULT);
  Serial.printf("[BLE] init ok, tx power level enum=%d\n", (int) power);   // PATCH #3

#endif

  return;
}

uint8_t *capability() {

  static uint8_t capa[2] = {0x21,0x04};   // ESS | short preamble, short slot time

  return capa;
}

int tag_rates(uint8_t *beacon_frame,int beacon_offset) {

  beacon_frame[beacon_offset++] = 0x01;
  beacon_frame[beacon_offset++] = 0x08;
  beacon_frame[beacon_offset++] = 0x8b; //  5.5
  beacon_frame[beacon_offset++] = 0x96; // 11
  beacon_frame[beacon_offset++] = 0x82; //  1
  beacon_frame[beacon_offset++] = 0x84; //  2
  beacon_frame[beacon_offset++] = 0x0c; //  6
  beacon_frame[beacon_offset++] = 0x18; // 12
  beacon_frame[beacon_offset++] = 0x30; // 24
  beacon_frame[beacon_offset++] = 0x60; // 48

  return beacon_offset;
}

int tag_ext_rates(uint8_t *beacon_frame,int beacon_offset) {

  beacon_frame[beacon_offset++] = 0x32;
  beacon_frame[beacon_offset++] = 0x04;
  beacon_frame[beacon_offset++] = 0x6c; // 54
  beacon_frame[beacon_offset++] = 0x12; //  9
  beacon_frame[beacon_offset++] = 0x24; // 18
  beacon_frame[beacon_offset++] = 0x48; // 36

  return beacon_offset;
}

int misc_tags(uint8_t *beacon_frame,int beacon_offset) {

  return beacon_offset;
}

int transmit_wifi2(uint8_t *buffer,int length) {

  esp_err_t wifi_status = 0;

#if ID_OD_WIFI

  if (length) {

    wifi_status = esp_wifi_80211_tx(WIFI_IF_AP,buffer,length,true);
  }

#endif

  return (int) wifi_status;
}

// PATCH #2: bo dem goi BLE, sketch doc qua ble_stats.h
uint32_t ble_tx_cnt  = 0;
uint32_t ble_err_cnt = 0;

int transmit_ble2(uint8_t *ble_message,int length) {

  esp_err_t  ble_status = 0;

#if ID_OD_BT

  static int advertising = 0;

  if (advertising) {
    esp_ble_gap_stop_advertising();
  }

  ble_status = esp_ble_gap_config_adv_data_raw(ble_message,length);
  if (ble_status != ESP_OK) {
    if ((ble_err_cnt++ % 50) == 0) Serial.printf("[BLE] adv_data_raw err=0x%x\n", ble_status);
    advertising = 0;
    return (int) ble_status;   // khong phat lai goi cu
  }

  ble_status = esp_ble_gap_start_advertising(&advParams);
  if (ble_status != ESP_OK) {
    if ((ble_err_cnt++ % 50) == 0) Serial.printf("[BLE] start_adv err=0x%x\n", ble_status);
  } else {
    ble_tx_cnt++;
  }

  advertising = 1;

#endif // BT

  return (int) ble_status;
}

#if ID_OD_WIFI

esp_err_t event_handler(void *ctx, system_event_t *event) {

  return ESP_OK;
}

#endif

#endif
