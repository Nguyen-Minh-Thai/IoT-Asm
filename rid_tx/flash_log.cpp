// flash_log.cpp - ghi log vao flash (LittleFS) de doc lai sau khi chay bang sac du phong
#include "config.h"
#include "flash_log.h"
#include <LittleFS.h>
#include <stdlib.h>
#include <string.h>

#define FL_MAX_FILES 999                // ten file /s001.csv ... /s999.csv

static bool     mounted  = false;       // LittleFS da mount
static bool     ready    = false;       // file phien hien tai dang mo de ghi
static bool     full     = false;       // flash gan day, da ngung ghi
static File     cur;
static char     cur_path[16];
static uint32_t lines_since_check = 0;
static bool     seen[FL_MAX_FILES + 1]; // seen[k]: ton tai /s{k}.csv

static void session_path(char *p, size_t n, int k) { snprintf(p, n, "/s%03u.csv", (unsigned) k % 1000u); }

// "s012.csv" -> 12; ten khac -> 0
static int session_index(const char *name) {
  if (name[0] == '/') name++;
  if (name[0] != 's' || strlen(name) != 8 || strcmp(name + 4, ".csv") != 0) return 0;
  for (int i = 1; i < 4; i++) if (name[i] < '0' || name[i] > '9') return 0;
  return atoi(name + 1);
}

// Quet thu muc goc, dien seen[]; tra ve chi so lon nhat
static int scan_sessions(void) {
  memset(seen, 0, sizeof seen);
  int last = 0;
  File root = LittleFS.open("/");
  if (!root) return 0;
  for (File f = root.openNextFile(); f; f = root.openNextFile()) {
    const int k = f.isDirectory() ? 0 : session_index(f.name());
    if (k > 0) { seen[k] = true; if (k > last) last = k; }
    f.close();
  }
  root.close();
  return last;
}

static uint32_t free_bytes(void) {
  const size_t total = LittleFS.totalBytes(), used = LittleFS.usedBytes();
  return (uint32_t) (used < total ? total - used : 0);
}

// Xoa file cu nhat cho den khi con duoi FLASH_LOG_KEEP_FILES file, de file moi la file thu FLASH_LOG_KEEP_FILES
static int drop_oldest(int last) {
  int n = 0, removed = 0;
  for (int k = 1; k <= last; k++) n += seen[k];
  for (int k = 1; k <= last && n >= FLASH_LOG_KEEP_FILES; k++) {
    if (!seen[k]) continue;
    char path[16];
    session_path(path, sizeof path, k);
    if (LittleFS.remove(path)) removed++;
    seen[k] = false;
    n--;
  }
  return removed;
}

// Het so thu tu (s999): danh so lai cac file con lai tu s001, giu thu tu cu; tra ve chi so lon nhat moi
static int renumber(int last) {
  int j = 0;
  for (int k = 1; k <= last; k++) {
    if (!seen[k]) continue;
    seen[k] = false;
    if (++j == k) { seen[j] = true; continue; }
    char from[16], to[16];
    session_path(from, sizeof from, k);
    session_path(to, sizeof to, j);
    LittleFS.rename(from, to);
    seen[j] = true;
  }
  return j;
}

static bool open_session(void) {
  ready = false;
  full  = false;
  int last = scan_sessions();
  const int removed = drop_oldest(last);
  if (removed > 0) Serial.printf("# flash_log: xoa %d file cu, giu %d file gan nhat\n", removed, FLASH_LOG_KEEP_FILES);
  if (last >= FL_MAX_FILES) last = renumber(last);
  const int k = last + 1;
  session_path(cur_path, sizeof cur_path, k);
  cur = LittleFS.open(cur_path, FILE_WRITE);
  if (!cur) {
    Serial.printf("# flash_log: khong tao duoc %s\n", cur_path);
    return false;
  }
  ready = true;
  lines_since_check = 0;
  Serial.printf("# flash_log file=%s free=%lu\n", cur_path, (unsigned long) free_bytes());
  return true;
}

bool flash_log_begin(void) {
#if FLASH_LOG_ENABLE
  // Thu phan vung "spiffs" (Partition Scheme mac dinh) roi "ffat" (cac scheme 16MB co FATFS).
  // formatOnFail = true: lan dau phan vung chua dinh dang thi format, mat vai giay.
  static const char *const labels[] = { "spiffs", "ffat" };
  for (const char *label : labels) {
    if (LittleFS.begin(true, "/littlefs", 4, label)) {
      mounted = true;
      Serial.printf("# flash_log partition=%s\n", label);
      return open_session();
    }
    LittleFS.end();
  }
  Serial.print("# flash_log: khong mount duoc LittleFS, Partition Scheme can co phan vung spiffs hoac ffat\n");
  return false;
#else
  return false;
#endif
}

void flash_log_write(const char *line) {
  if (!ready || full) return;
  if (++lines_since_check >= FLASH_LOG_CHECK_LINES) {
    lines_since_check = 0;
    if (free_bytes() < FLASH_LOG_MIN_FREE) {
      full = true;
      cur.print("# flash_log: flash day, ngung ghi\n");
      cur.flush();
      Serial.print("# CANH BAO: flash day, ngung ghi log vao flash\n");
      return;
    }
  }
  if (cur.print(line) != strlen(line)) {
    ready = false;
    cur.close();
    Serial.print("# CANH BAO: loi ghi flash, ngung ghi log vao flash\n");
    return;
  }
  cur.flush();                          // ghi ngay de mat nguon chi mat dong dang ghi
}

void flash_log_list(void) {
  if (!mounted) { Serial.print("# flash_log: chua mount\n"); return; }
  const int last = scan_sessions();
  int n = 0;
  for (int k = 1; k <= last; k++) {
    if (!seen[k]) continue;
    char path[16];
    session_path(path, sizeof path, k);
    File f = LittleFS.open(path, FILE_READ);
    Serial.printf("# file %s %lu%s\n", path + 1, (unsigned long) (f ? f.size() : 0),
                  strcmp(path, cur_path) == 0 && ready ? " (dang ghi)" : "");
    if (f) f.close();
    n++;
  }
  Serial.printf("# flash_log: %d file, tong=%lu, con trong=%lu byte\n", n,
                (unsigned long) LittleFS.totalBytes(), (unsigned long) free_bytes());
}

void flash_log_dump(void) {
  if (!mounted) { Serial.print("# flash_log: chua mount\n"); Serial.print("#DUMP_DONE 0\n"); return; }
  if (ready) cur.flush();
  const int last = scan_sessions();
  int n = 0;
  uint8_t buf[256];
  for (int k = 1; k <= last; k++) {
    if (!seen[k]) continue;
    char path[16];
    session_path(path, sizeof path, k);
    File f = LittleFS.open(path, FILE_READ);
    if (!f) continue;
    Serial.printf("#DUMP_BEGIN %s %lu\n", path + 1, (unsigned long) f.size());
    uint8_t lastc = '\n';
    for (size_t r; (r = f.read(buf, sizeof buf)) > 0; ) {
      Serial.write(buf, r);
      lastc = buf[r - 1];
    }
    if (lastc != '\n') Serial.print("\n");
    Serial.printf("#DUMP_END %s\n", path + 1);
    f.close();
    n++;
  }
  Serial.printf("#DUMP_DONE %d\n", n);
}

void flash_log_erase(void) {
  if (!mounted) { Serial.print("# flash_log: chua mount\n"); return; }
  if (ready) cur.close();
  ready = false;
  const int last = scan_sessions();
  int n = 0;
  for (int k = 1; k <= last; k++) {
    if (!seen[k]) continue;
    char path[16];
    session_path(path, sizeof path, k);
    if (LittleFS.remove(path)) n++;
  }
  Serial.printf("# flash_log: da xoa %d file\n", n);
  open_session();
}

#ifdef FLASH_LOG_TESTING
void flash_log_test_reset(void) {
  if (ready) cur.close();
  mounted = ready = full = false;
  cur_path[0] = '\0';
  lines_since_check = 0;
}
#endif
