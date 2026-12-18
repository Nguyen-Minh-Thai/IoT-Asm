// flash_log.h - ghi log vao flash (LittleFS) de doc lai sau khi chay bang sac du phong
#pragma once
#include <Arduino.h>

bool flash_log_begin(void);              // mount flash, mo file phien moi /sNNN.csv; false neu khong ghi duoc
void flash_log_write(const char *line);  // ghi 1 dong (da co '\n'), bo qua neu chua mount hoac flash day
void flash_log_list(void);               // in danh sach file log va dung luong
void flash_log_dump(void);               // in noi dung moi file log giua dong #DUMP_BEGIN va #DUMP_END
void flash_log_erase(void);              // xoa moi file log roi mo phien moi /s001.csv

#ifdef FLASH_LOG_TESTING
void flash_log_test_reset(void);         // chi dung cho test: dong file, quen trang thai (giu noi dung flash)
#endif
