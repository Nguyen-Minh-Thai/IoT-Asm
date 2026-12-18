# Ban va thu vien

Nguon goc:
- sxjack/uav_electronic_ids @ 627a328 (2023-05-07), MIT
- opendroneid/opendroneid-core-c tag v2.0, Apache-2.0 (4 file trong id_open/)
- Commit ban goc trong repo: 99c2cef

| # | File | Thay doi | Ly do | Commit |
|---|---|---|---|---|
| 1 | id_open/id_open.h | ID_OD_WIFI_BEACON 1->0, ID_OD_BT 0->1 | Chi phat BLE; bo API Wi-Fi cu | f488c44 |
| 2 | id_open/id_open_esp32.cpp | transmit_ble2(): kiem tra ma loi cua config_adv_data_raw va start_advertising, them ble_tx_cnt/ble_err_cnt; bo qua gia tri tra ve cua stop_advertising | Phat hien loi BLE tren S3, phuc vu do T07 | f488c44 |
| 3 | id_open/id_open_esp32.cpp | init2(): in tx power enum | Ghi cong suat phat cho T08 | f488c44 |
| 4 | id_open/id_open_esp32.cpp | construct2(): adv_type ADV_TYPE_IND -> ADV_TYPE_NONCONN_IND | Dung de bai: non-connectable; Remote ID chi phat 1 chieu, tranh thiet bi la ket noi lam gian doan | cc6016b |
| 5 | id_open/id_open.cpp | transmit(): last_msecs 2000 -> 300 | Goi BLE dau tien ra sau ~0.3 s thay vi 2 s, dat T05 (< 3 s) | 9c6ec84 |
| 7 | id_open/id_open.cpp | transmit(): so sanh thoi gian bang hieu co dau, bat nhip lai khi tre; khoi tao `status = 0` | Khong ngung phat khi millis() tran (~49.7 ngay), khong phat don goi; bo doc bien chua khoi tao | fw-v0.5.1 |
| 8 | id_open/id_open_esp32.cpp | transmit_ble2(): config_adv_data_raw loi thi bo qua start_advertising; bo bien khong dung | Khong phat lai goi cu va khong dem nham vao ble_tx_cnt | fw-v0.5.1 |
| 9 | id_open/id_open.h, id_open.cpp | `set_self_id(const char *)`; `error` -> `#error` | Bo ep kieu bo const trong sketch; loi bien dich ro rang khi sai chip | fw-v0.5.1 |
| 10 | id_open/*.cpp, *.h, utm/* | Rut gon comment, bo khoi `#if 0` chet; giu dong Copyright va MIT licence | Ra soat clean code, khong doi hanh vi | fw-v0.5.1 |

Ban va tuy chon (them khi dung): #6 SATS_LEVEL_2 (G7).
4 file goc OpenDroneID (`opendroneid.c/.h`, `wifi.c`, `odid_wifi.h`) giu nguyen ban v2.0.