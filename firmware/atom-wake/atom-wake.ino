// Allume le PC de la maison par Wake on LAN quand le VPS le demande. M5Stack Atom Lite (ESP32-PICO-D4).
//
// Il n'écoute sur aucun port : c'est lui qui appelle le VPS, en HTTPS, et attend sa réponse.
// Réglages par USB (configure.py), gardés dans sa mémoire : aucun secret dans ce code ni dans le .bin.
// Bouton : envoie le paquet tout de suite, sans passer par le VPS.
// Voyant : violet, à régler ; rouge, pas de Wi-Fi ; orange, VPS injoignable ou jeton refusé ; vert faible, prêt ;
// bleu, paquet envoyé.
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_crt_bundle.h>
#include <esp_http_client.h>

#include <atomic>

#include "wake_core.h"

constexpr int kButtonPin = 39;
constexpr int kLedPin = 27;
constexpr uint16_t kWakePort = 9;
constexpr int kHttpTimeoutMs = 65000;             // attente longue de 50 s, plus une marge
constexpr uint32_t kRestartMs = 30UL * 60 * 1000; // sans réponse du VPS depuis ce temps : redémarrage

wake::Config config;
Preferences store;
std::atomic<uint32_t> blueUntil{0};
std::atomic<bool> serverOk{false};

class AtomNet : public wake::Net {
 public:
  int get(const char* path, std::string& body) override {
    if (!WiFi.isConnected()) return -1;
    const std::string url = config.url + path;
    if (!client_) {
      esp_http_client_config_t options = {};
      options.url = url.c_str();
      options.timeout_ms = kHttpTimeoutMs;
      options.crt_bundle_attach = esp_crt_bundle_attach;   // le certificat du VPS est vérifié
      options.keep_alive_enable = true;
      options.disable_auto_redirect = true;                // le jeton ne part que vers ce serveur
      client_ = esp_http_client_init(&options);
      if (!client_) return -1;
      esp_http_client_set_header(client_, "Authorization", ("Bearer " + config.token).c_str());
    }
    int status = -1;
    if (esp_http_client_open(client_, 0) == ESP_OK && esp_http_client_fetch_headers(client_) >= 0) {
      char buffer[64];
      const int n = esp_http_client_read_response(client_, buffer, sizeof buffer);
      if (n >= 0) {
        body.assign(buffer, n);
        status = esp_http_client_get_status_code(client_);
      }
    }
    if (status != 200) {       // connexion douteuse : on repart d'une neuve
      esp_http_client_cleanup(client_);
      client_ = nullptr;
    }
    return status;
  }

  bool sendPacket(const uint8_t* data, size_t size) override {
    if (!WiFi.isConnected()) return false;
    WiFiUDP udp;
    if (!udp.beginPacket(WiFi.broadcastIP(), kWakePort)) return false;
    udp.write(data, size);
    const bool sent = udp.endPacket();
    delay(100);
    return sent;
  }

  uint32_t millis() override { return ::millis(); }

 private:
  esp_http_client_handle_t client_ = nullptr;
};

void showSent() { blueUntil = millis() + 3000; }

void pollTask(void*) {
  AtomNet net;
  wake::Poller poller(net, config.mac);
  uint32_t lastOk = millis();
  for (;;) {
    uint32_t pauseMs = 0;
    const wake::Result result = poller.step(pauseMs);
    serverOk = result != wake::Result::kOffline && result != wake::Result::kRefused;
    if (result == wake::Result::kSent) {
      showSent();
      Serial.println("paquet envoye");
    }
    if (result != wake::Result::kOffline) lastOk = millis();
    if (millis() - lastOk > kRestartMs) ESP.restart();
    delay(pauseMs);
  }
}

void light(uint8_t r, uint8_t g, uint8_t b) {
  static uint32_t shown = 0xFFFFFFFF;
  const uint32_t color = r << 16 | g << 8 | b;
  if (color != shown) rgbLedWrite(kLedPin, r, g, b);
  shown = color;
}

bool justSent() {
  if (blueUntil == 0) return false;
  if (static_cast<int32_t>(blueUntil - millis()) > 0) return true;
  blueUntil = 0;       // sans cela, le compteur de millis() rallumerait le bleu 25 jours plus tard
  return false;
}

void showState() {
  if (!config.canSend()) light(20, 0, 20);
  else if (justSent()) light(0, 0, 60);
  else if (!WiFi.isConnected()) light(30, 0, 0);
  else if (config.canPoll() && !serverOk) light(30, 12, 0);
  else light(0, 4, 0);
}

const char* const kFields[] = {"ssid", "password", "url", "token", "mac"};

void load() {
  store.begin("wake", true);
  for (const char* name : kFields) *config.field(name) = store.getString(name, "").c_str();
  store.end();
}

void save() {
  store.begin("wake", false);
  for (const char* name : kFields) store.putString(name, config.field(name)->c_str());
  store.end();
}

// « set <champ> <valeur> », « save » (garde et redémarre), « status ». Aucune commande ne relit un secret.
void readUsb() {
  static std::string line;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') {
      if (line.size() < 512) line += c;
      continue;
    }
    if (line == "save") {
      save();
      Serial.println("ok");
      Serial.flush();
      ESP.restart();
    } else if (line == "status") {
      Serial.printf("wifi=%d vps=%d regle=%d\n", WiFi.isConnected(), serverOk.load(), config.canPoll());
    } else if (!line.empty()) {
      Serial.println(wake::applyLine(config, line) ? "ok" : "refuse");
    }
    line.clear();
  }
}

void readButton() {
  static bool wasDown = false;
  static uint32_t changed = 0;
  const bool down = digitalRead(kButtonPin) == LOW;
  if (down == wasDown || millis() - changed < 50) return;
  wasDown = down;
  changed = millis();
  if (!down) return;
  AtomNet net;
  if (wake::sendWake(net, config.mac)) showSent();
}

void setup() {
  Serial.begin(115200);
  pinMode(kButtonPin, INPUT);
  load();
  if (!config.canSend()) return;
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(true);
  WiFi.begin(config.ssid.c_str(), config.password.c_str());
  if (config.canPoll()) xTaskCreate(pollTask, "poll", 12288, nullptr, 1, nullptr);
}

void loop() {
  readUsb();
  readButton();
  showState();
  delay(10);
}
