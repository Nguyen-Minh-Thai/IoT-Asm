// LittleFS.h thay the (stub): he thong file trong RAM cho test flash_log
#pragma once
#include <Arduino.h>
#include <map>
#include <memory>
#include <string>
#include <vector>

#define FILE_READ   "r"
#define FILE_WRITE  "w"
#define FILE_APPEND "a"

// Trang thai flash gia lap, test doc va dat truc tiep
struct StubFlash {
  std::map<std::string, std::string> files;   // duong dan "/s001.csv" -> noi dung
  bool   mount_ok   = true;                   // false: begin() that bai
  std::string partitions = ",spiffs,";        // nhan cac phan vung du lieu co trong bang phan vung
  bool   write_fail = false;                  // true: print() khong ghi duoc
  size_t total      = 1 << 20;                // dung luong phan vung (byte)
  int    flushes    = 0;
};
extern StubFlash stub_flash;

class File {
 public:
  File() {}
  explicit operator bool() const { return (bool) s_; }
  bool isDirectory() const { return s_ && s_->dir; }
  const char *name() const { return s_ ? s_->name.c_str() : ""; }
  size_t size() const {
    if (!s_ || s_->dir) return 0;
    auto it = stub_flash.files.find(s_->path);
    return it == stub_flash.files.end() ? 0 : it->second.size();
  }
  size_t print(const char *t) { return write((const uint8_t *) t, strlen(t)); }
  size_t write(const uint8_t *b, size_t n) {
    if (!s_ || s_->dir || s_->mode == 'r' || stub_flash.write_fail) return 0;
    stub_flash.files[s_->path].append((const char *) b, n);
    return n;
  }
  void flush() { stub_flash.flushes++; }
  size_t read(uint8_t *b, size_t n) {
    if (!s_ || s_->dir) return 0;
    const std::string &c = stub_flash.files[s_->path];
    const size_t k = s_->pos < c.size() ? std::min(n, c.size() - s_->pos) : 0;
    memcpy(b, c.data() + s_->pos, k);
    s_->pos += k;
    return k;
  }
  File openNextFile() {
    if (!s_ || !s_->dir || s_->idx >= s_->list.size()) return File();
    return File::open_existing(s_->list[s_->idx++], 'r');
  }
  void close() { s_.reset(); }

  static File open_existing(const std::string &path, char mode) {
    File f; f.s_ = std::make_shared<St>();
    f.s_->path = path; f.s_->mode = mode;
    f.s_->name = path.substr(path.rfind('/') + 1);
    return f;
  }
  static File open_dir(void) {
    File f; f.s_ = std::make_shared<St>();
    f.s_->dir = true; f.s_->path = "/"; f.s_->name = "/";
    for (auto &kv : stub_flash.files) f.s_->list.push_back(kv.first);
    return f;
  }

 private:
  struct St {
    std::string path, name;
    char mode = 'r';
    bool dir = false;
    size_t pos = 0;
    std::vector<std::string> list;
    size_t idx = 0;
  };
  std::shared_ptr<St> s_;
};

struct StubLittleFS {
  bool mounted = false;
  std::string label;
  bool begin(bool format_on_fail = false, const char *base = "/littlefs", uint8_t max_files = 10,
             const char *part = "spiffs") {
    mounted = stub_flash.mount_ok && stub_flash.partitions.find(std::string(",") + part + ",") != std::string::npos;
    if (mounted) label = part;
    return mounted;
  }
  void end() { mounted = false; }
  File open(const char *path, const char *mode = FILE_READ) {
    if (!mounted) return File();
    const std::string p(path);
    if (p == "/") return File::open_dir();
    if (mode[0] == 'w') stub_flash.files[p] = "";
    else if (!stub_flash.files.count(p)) {
      if (mode[0] == 'r') return File();
      stub_flash.files[p] = "";
    }
    return File::open_existing(p, mode[0]);
  }
  bool remove(const char *path) { return stub_flash.files.erase(path) > 0; }
  bool rename(const char *from, const char *to) {
    auto it = stub_flash.files.find(from);
    if (it == stub_flash.files.end() || stub_flash.files.count(to)) return false;
    stub_flash.files[to] = it->second;
    stub_flash.files.erase(from);
    return true;
  }
  size_t totalBytes() { return stub_flash.total; }
  size_t usedBytes() {
    size_t u = 0;
    for (auto &kv : stub_flash.files) u += kv.second.size();
    return u;
  }
};
extern StubLittleFS LittleFS;
