// Le comportement de l'ESP32, sans rien d'Arduino : compilé tel quel dans l'Atom Lite (atom-wake.ino) et dans
// le simulateur des tests (sim/main.cpp), pour que ce qui est essayé soit ce qui tourne.
// Protocole : docs/allumage-a-distance.md.
#pragma once

#include <stdint.h>
#include <string.h>

#include <string>

namespace wake {

constexpr size_t kPacketSize = 102;
constexpr uint32_t kMinPollMs = 1000;        // un serveur qui répond trop vite n'est pas interrogé en boucle
constexpr uint32_t kMaxBackoffMs = 60000;
constexpr uint32_t kRefusedMs = 300000;      // jeton refusé : insister ne sert à rien
constexpr const char* kPollPath = "/device/wake?wait=50";

inline int hexDigit(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

// « AA:BB:CC:DD:EE:FF », « AA-BB-… » ou douze chiffres collés.
inline bool parseMac(const std::string& text, uint8_t mac[6]) {
  int digits = 0;
  for (size_t i = 0; i < text.size(); i++) {
    const char c = text[i];
    if ((c == ':' || c == '-') && digits > 0 && digits % 2 == 0 && i + 1 < text.size()) continue;
    const int v = hexDigit(c);
    if (v < 0 || digits >= 12) return false;
    mac[digits / 2] = digits % 2 ? (mac[digits / 2] << 4 | v) : v;
    digits++;
  }
  return digits == 12;
}

// Paquet Wake on LAN : six octets FF puis seize fois l'adresse de la carte réseau.
inline void magicPacket(const uint8_t mac[6], uint8_t out[kPacketSize]) {
  memset(out, 0xFF, 6);
  for (int i = 0; i < 16; i++) memcpy(out + 6 + i * 6, mac, 6);
}

struct Config {
  std::string ssid, password, url, token, mac;

  std::string* field(const std::string& name) {
    if (name == "ssid") return &ssid;
    if (name == "password") return &password;
    if (name == "url") return &url;
    if (name == "token") return &token;
    if (name == "mac") return &mac;
    return nullptr;
  }

  bool canSend() const {
    uint8_t m[6];
    return !ssid.empty() && parseMac(mac, m);
  }
  // Le jeton ne voyage jamais en clair.
  bool canPoll() const { return canSend() && url.rfind("https://", 0) == 0 && !token.empty(); }
};

// Une ligne reçue par USB : « set <champ> <valeur> ». La valeur va jusqu'au bout de la ligne, espaces compris.
inline bool applyLine(Config& config, const std::string& line) {
  if (line.rfind("set ", 0) != 0) return false;
  const size_t space = line.find(' ', 4);
  if (space == std::string::npos) return false;
  std::string* field = config.field(line.substr(4, space - 4));
  if (!field) return false;
  const std::string value = line.substr(space + 1);
  uint8_t mac[6];
  if (field == &config.mac && !parseMac(value, mac)) return false;
  if (field == &config.url && value.rfind("https://", 0) != 0) return false;
  *field = value;
  if (field == &config.url)
    while (!field->empty() && field->back() == '/') field->pop_back();
  return true;
}

class Net {
 public:
  virtual ~Net() = default;
  // GET sur le VPS ; rend le statut HTTP, ou une valeur négative si la liaison a échoué.
  virtual int get(const char* path, std::string& body) = 0;
  virtual bool sendPacket(const uint8_t* data, size_t size) = 0;
  virtual uint32_t millis() = 0;
};

inline bool sendWake(Net& net, const std::string& macText) {
  uint8_t mac[6], packet[kPacketSize];
  if (!parseMac(macText, mac)) return false;
  magicPacket(mac, packet);
  bool sent = false;
  for (int i = 0; i < 3; i++) sent = net.sendPacket(packet, sizeof packet) || sent;   // l'UDP peut se perdre
  return sent;
}

enum class Result { kIdle, kSent, kNotSent, kOffline, kRefused };

// Une attente longue sur le VPS, puis ce qu'il y a à faire. `pauseMs` : quand recommencer.
class Poller {
 public:
  Poller(Net& net, const std::string& mac) : net_(net), mac_(mac) {}

  Result step(uint32_t& pauseMs) {
    const uint32_t started = net_.millis();
    std::string body;
    const int status = net_.get(kPollPath, body);
    if (status == 401 || status == 403) {
      pauseMs = kRefusedMs;
      return Result::kRefused;
    }
    const bool order = status == 200 && body.rfind("wake", 0) == 0;
    if (!order && !(status == 200 && body.rfind("wait", 0) == 0)) {   // panne, ou page d'un portail
      pauseMs = backoffMs_;
      backoffMs_ = backoffMs_ * 2 > kMaxBackoffMs ? kMaxBackoffMs : backoffMs_ * 2;
      return Result::kOffline;
    }
    backoffMs_ = kMinPollMs;
    const uint32_t took = net_.millis() - started;
    pauseMs = took < kMinPollMs ? kMinPollMs - took : 0;
    if (!order) return Result::kIdle;
    return sendWake(net_, mac_) ? Result::kSent : Result::kNotSent;
  }

 private:
  Net& net_;
  std::string mac_;
  uint32_t backoffMs_ = kMinPollMs;
};

}  // namespace wake
