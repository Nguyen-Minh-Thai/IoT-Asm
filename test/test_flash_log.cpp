// test_flash_log.cpp - test ghi log vao flash (LittleFS thay bang stub trong RAM)
#include <Arduino.h>
#include <LittleFS.h>
#include "check.h"
#include "config.h"
#include "flash_log.h"

static bool has(const char *text) { return Serial.out.find(text) != std::string::npos; }

// Flash trong, chua mount
static void fresh_flash(void) {
  flash_log_test_reset();
  stub_flash = StubFlash();
  LittleFS.mounted = false;
  Serial.clear();
}

// Gia lap khoi dong lai: giu noi dung flash, quen trang thai module
static void reboot(void) {
  flash_log_test_reset();
  LittleFS.mounted = false;
  Serial.clear();
}

static void test_first_boot_creates_s001(void) {
  fresh_flash();
  CHECK(flash_log_begin());
  CHECK(stub_flash.files.count("/s001.csv") == 1);
  CHECK(has("# flash_log partition=spiffs\n# flash_log file=/s001.csv free="));
  flash_log_write("H,ms\n");
  flash_log_write("D,1000\n");
  CHECK(stub_flash.files["/s001.csv"] == "H,ms\nD,1000\n");
  CHECK(stub_flash.flushes == 2);                 // moi dong flush ngay
}

static void test_each_boot_new_file(void) {
  reboot();
  CHECK(flash_log_begin());
  flash_log_write("D,2000\n");
  CHECK(stub_flash.files.count("/s002.csv") == 1);
  CHECK(stub_flash.files["/s001.csv"] == "H,ms\nD,1000\n");    // file cu giu nguyen
  CHECK(stub_flash.files["/s002.csv"] == "D,2000\n");
  stub_flash.files["/khac.txt"] = "x";                        // file la khong anh huong so thu tu
  stub_flash.files["/s01.csv"]  = "x";
  reboot();
  CHECK(flash_log_begin());
  CHECK(stub_flash.files.count("/s003.csv") == 1);
}

static void test_list(void) {
  Serial.clear();
  flash_log_list();
  CHECK(has("# file s001.csv 12\n"));
  CHECK(has("# file s002.csv 7\n"));
  CHECK(has("# file s003.csv 0 (dang ghi)\n"));
  CHECK(has("# flash_log: 3 file, tong="));
  CHECK(!has("khac.txt"));
}

static void test_dump_format(void) {
  stub_flash.files["/s002.csv"] = "D,2000";                   // dong cuoi thieu '\n'
  Serial.clear();
  flash_log_dump();
  const std::string want =
    "#DUMP_BEGIN s001.csv 12\nH,ms\nD,1000\n#DUMP_END s001.csv\n"
    "#DUMP_BEGIN s002.csv 6\nD,2000\n#DUMP_END s002.csv\n"
    "#DUMP_BEGIN s003.csv 0\n#DUMP_END s003.csv\n"
    "#DUMP_DONE 3\n";
  CHECK(Serial.out == want);
}

static void test_erase_starts_s001(void) {
  Serial.clear();
  flash_log_erase();
  CHECK(has("# flash_log: da xoa 3 file\n"));
  CHECK(stub_flash.files.count("/s001.csv") == 1 && stub_flash.files["/s001.csv"].empty());
  CHECK(stub_flash.files.count("/s002.csv") == 0 && stub_flash.files.count("/s003.csv") == 0);
  CHECK(stub_flash.files.count("/khac.txt") == 1);             // chi xoa file log
  flash_log_write("D,1\n");
  CHECK(stub_flash.files["/s001.csv"] == "D,1\n");
}

static void test_stop_when_flash_full(void) {
  fresh_flash();
  stub_flash.total = FLASH_LOG_MIN_FREE + 100;
  CHECK(flash_log_begin());
  stub_flash.files["/big.bin"] = std::string(200, 'x');       // con trong < FLASH_LOG_MIN_FREE
  for (int i = 0; i < FLASH_LOG_CHECK_LINES + 5; i++) flash_log_write("D,1\n");
  const std::string &c = stub_flash.files["/s001.csv"];
  CHECK(c.find("# flash_log: flash day, ngung ghi\n") != std::string::npos);
  CHECK(c.size() == (size_t) (FLASH_LOG_CHECK_LINES - 1) * 4 + strlen("# flash_log: flash day, ngung ghi\n"));
  CHECK(has("# CANH BAO: flash day"));
}

static int log_files(void) {
  int n = 0;
  for (auto &kv : stub_flash.files) n += (kv.first.size() == 9 && kv.first[1] == 's');
  return n;
}

static void test_keep_only_recent_files(void) {
  fresh_flash();
  for (int boot = 1; boot <= FLASH_LOG_KEEP_FILES + 2; boot++) {
    reboot();
    CHECK(flash_log_begin());
    char line[16];
    snprintf(line, sizeof line, "D,%d\n", boot);
    flash_log_write(line);
  }
  CHECK(log_files() == FLASH_LOG_KEEP_FILES);
  CHECK(stub_flash.files.count("/s001.csv") == 0 && stub_flash.files.count("/s002.csv") == 0);
  CHECK(stub_flash.files["/s003.csv"] == "D,3\n");                // con lai 10 lan cap nguon gan nhat
  CHECK(stub_flash.files["/s012.csv"] == "D,12\n");
  CHECK(has("# flash_log: xoa 1 file cu, giu 10 file gan nhat\n"));
}

static void test_renumber_after_s999(void) {
  fresh_flash();
  stub_flash.files["/s997.csv"] = "a";
  stub_flash.files["/s999.csv"] = "b";
  CHECK(flash_log_begin());
  CHECK(stub_flash.files["/s001.csv"] == "a" && stub_flash.files["/s002.csv"] == "b");
  CHECK(stub_flash.files.count("/s003.csv") == 1);                   // file moi
  CHECK(stub_flash.files.count("/s999.csv") == 0);
}

static void test_ffat_partition_fallback(void) {
  fresh_flash();
  stub_flash.partitions = ",ffat,";               // vd Partition Scheme 16MB co FATFS
  CHECK(flash_log_begin());
  CHECK(LittleFS.label == "ffat");
  CHECK(has("# flash_log partition=ffat\n"));
}

static void test_mount_fail_is_harmless(void) {
  fresh_flash();
  stub_flash.mount_ok = false;
  CHECK(!flash_log_begin());
  CHECK(has("# flash_log: khong mount duoc LittleFS"));
  flash_log_write("D,1\n");
  CHECK(stub_flash.files.empty());
  Serial.clear();
  flash_log_dump();
  CHECK(has("#DUMP_DONE 0\n"));
}

static void test_write_error_stops_logging(void) {
  fresh_flash();
  CHECK(flash_log_begin());
  stub_flash.write_fail = true;
  flash_log_write("D,1\n");
  CHECK(has("# CANH BAO: loi ghi flash"));
  stub_flash.write_fail = false;
  flash_log_write("D,2\n");
  CHECK(stub_flash.files["/s001.csv"].empty());
}

void run_flash_log_tests(void) {
  RUN(test_first_boot_creates_s001);
  RUN(test_each_boot_new_file);
  RUN(test_list);
  RUN(test_dump_format);
  RUN(test_erase_starts_s001);
  RUN(test_stop_when_flash_full);
  RUN(test_keep_only_recent_files);
  RUN(test_renumber_after_s999);
  RUN(test_ffat_partition_fallback);
  RUN(test_mount_fail_is_harmless);
  RUN(test_write_error_stops_logging);
  fresh_flash();
}
