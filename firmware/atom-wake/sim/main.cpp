// L'Atom Lite sur un PC, pour les tests : le même wake_core.h, avec des sockets à la place du Wi-Fi.
//   atom-sim <port du VPS> <jeton> <adresse MAC> <port UDP du faux PC>
//   atom-sim --lines    lit des lignes « set … » et dit celles qui sont acceptées, puis l'état des réglages
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#include <cstdio>
#include <cstdlib>
#include <iostream>

#include "../wake_core.h"

static sockaddr_in local(int port) {
  sockaddr_in a{};
  a.sin_family = AF_INET;
  a.sin_port = htons(port);
  a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  return a;
}

class SimNet : public wake::Net {
 public:
  SimNet(int port, std::string token, int udpPort) : port_(port), token_(std::move(token)), udpPort_(udpPort) {}

  int get(const char* path, std::string& body) override {
    const int s = socket(AF_INET, SOCK_STREAM, 0);
    const timeval limit{65, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof limit);
    const sockaddr_in to = local(port_);
    std::string answer;
    if (connect(s, reinterpret_cast<const sockaddr*>(&to), sizeof to) == 0) {
      const std::string ask = std::string("GET ") + path + " HTTP/1.1\r\nHost: vps\r\nAuthorization: Bearer " + token_ +
                              "\r\nConnection: close\r\n\r\n";
      if (write(s, ask.data(), ask.size()) == static_cast<ssize_t>(ask.size())) {
        char buffer[1024];
        for (ssize_t n; (n = read(s, buffer, sizeof buffer)) > 0;) answer.append(buffer, n);
      }
    }
    close(s);
    const size_t blank = answer.find("\r\n\r\n");
    if (answer.rfind("HTTP/1.", 0) != 0 || blank == std::string::npos) return -1;
    body = answer.substr(blank + 4);
    return atoi(answer.c_str() + 9);
  }

  bool sendPacket(const uint8_t* data, size_t size) override {
    const int s = socket(AF_INET, SOCK_DGRAM, 0);
    const sockaddr_in to = local(udpPort_);
    const bool sent = sendto(s, data, size, 0, reinterpret_cast<const sockaddr*>(&to), sizeof to) == static_cast<ssize_t>(size);
    close(s);
    return sent;
  }

  uint32_t millis() override {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000u + t.tv_nsec / 1000000;
  }

 private:
  int port_;
  std::string token_;
  int udpPort_;
};

int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "--lines") {
    wake::Config config;
    for (std::string line; std::getline(std::cin, line);) puts(wake::applyLine(config, line) ? "ok" : "refuse");
    printf("send=%d poll=%d url=%s password=%s\n", config.canSend(), config.canPoll(), config.url.c_str(),
           config.password.c_str());
    return 0;
  }
  if (argc != 5) return 2;
  SimNet net(atoi(argv[1]), argv[2], atoi(argv[4]));
  wake::Poller poller(net, argv[3]);
  static const char* const names[] = {"idle", "sent", "not-sent", "offline", "refused"};
  for (;;) {
    uint32_t pauseMs = 0;
    const wake::Result result = poller.step(pauseMs);
    printf("%s %u\n", names[static_cast<int>(result)], pauseMs);
    fflush(stdout);
    usleep(pauseMs * 1000);
  }
}
