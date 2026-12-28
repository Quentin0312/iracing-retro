#!/usr/bin/env bash
# Essaie l'installation de la page web privée sur une machine neuve : tests/vps/lancer.sh [image]
#
# L'image est un système que l'on trouve sur un VPS : debian:12 (par défaut), ubuntu:24.04… La machine est un conteneur
# avec son propre systemd, jeté à la fin ; il faut Docker et Internet. Ce qui est essayé : essai.sh.
set -euo pipefail
IMAGE=${1:-debian:12}
DEPOT=$(cd "$(dirname "$0")/../.." && pwd)
NOM=essai-vps-$$
TRAVAIL=$(mktemp -d)
trap 'docker rm -f "$NOM" >/dev/null 2>&1 || true; rm -rf "$TRAVAIL"' EXIT

# Le dépôt tel qu'il est ici, modifications comprises, à la place de GitHub.
mkdir "$TRAVAIL/code"
(cd "$DEPOT" && git ls-files -z -co --exclude-standard | xargs -0 cp --parents -t "$TRAVAIL/code")
git -C "$TRAVAIL/code" init -q -b main
git -C "$TRAVAIL/code" add -A
git -C "$TRAVAIL/code" -c user.name=essai -c user.email=essai@exemple.fr commit -q -m "Le code essayé"
git clone -q --bare "$TRAVAIL/code" "$TRAVAIL/github.git"

docker build -q -t "$NOM" - <<DOCKERFILE >/dev/null
FROM $IMAGE
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq systemd systemd-sysv dbus ca-certificates curl unattended-upgrades >/dev/null 2>&1 \
 && rm -f /usr/sbin/policy-rc.d
CMD ["/sbin/init"]
DOCKERFILE
docker run -d --name "$NOM" --hostname vps --privileged --cgroupns=private --tmpfs /run --tmpfs /tmp:exec "$NOM" >/dev/null
docker cp -q "$TRAVAIL/github.git" "$NOM:/srv/github.git"
docker cp -q "$DEPOT/tests/vps/essai.sh" "$NOM:/srv/essai.sh"
docker cp -q "$DEPOT/installer/vps/install.sh" "$NOM:/srv/install.sh"
docker exec "$NOM" bash -c 'until [[ $(systemctl is-system-running 2>/dev/null) =~ running|degraded ]]; do sleep 0.3; done'
docker exec "$NOM" bash /srv/essai.sh || {
  docker exec "$NOM" bash -c 'journalctl -u iretro-web -u iretro-web-maj -u caddy --no-pager -o cat | tail -40'
  exit 1
}
