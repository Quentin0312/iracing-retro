#!/usr/bin/env bash
# Installe ou met à jour la page web privée sur un VPS Debian (12 et suivants) ou Ubuntu (24.04 et suivants).
#
#   curl -fsSL https://raw.githubusercontent.com/Quentin0312/iracing-retro/main/installer/vps/install.sh -o install.sh
#   sudo bash install.sh [nom de domaine]
#
# Sans nom de domaine, l'adresse est faite avec l'IP du VPS (203-0-113-7.sslip.io). Relancer ne perd rien : le code
# est mis à jour, les données et les accès restent. Détail : docs/acces-distance.md.
set -euo pipefail

REPO=https://github.com/Quentin0312/iracing-retro.git
CODE=/opt/iretro
DATA=/var/lib/iretro
PORT=8787
CADDYFILE=/etc/caddy/Caddyfile
VERSION=${IRETRO_BRANCH:-main}

fail() { echo "Arrêt : $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "à lancer avec sudo."
command -v apt-get >/dev/null || fail "ce script est fait pour Debian ou Ubuntu."

apt-get update -qq
apt-get install -y -qq git python3 curl iproute2 >/dev/null
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail "Python 3.11 au moins (ici : $(python3 --version))."

# Le service tourne sous son propre utilisateur, sans mot de passe ni accès au reste de la machine.
id iretro >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin iretro
install -d -m 0700 -o iretro -g iretro "$DATA"

if [ -d "$CODE/.git" ]; then
  git -C "$CODE" fetch -q --depth 1 origin "$VERSION"
  git -C "$CODE" reset -q --hard FETCH_HEAD
else
  git clone -q --depth 1 --branch "$VERSION" "$REPO" "$CODE"
fi

cat > /etc/systemd/system/iretro-web.service <<UNIT
[Unit]
Description=Page web privée de Rétro iRacing
After=network-online.target
Wants=network-online.target

[Service]
User=iretro
WorkingDirectory=$CODE
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 -m iretro.remote.server --dossier $DATA --port $PORT
Restart=always
RestartSec=5
UMask=0077
MemoryMax=512M
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$DATA
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
UNIT

# « sudo iretro-web appareils », « sudo iretro-web jeton pc »… : l'outil de gestion, sous l'utilisateur du service.
cat > /usr/local/bin/iretro-web <<WRAPPER
#!/bin/sh
cd $CODE && exec runuser -u iretro -- env PYTHONDONTWRITEBYTECODE=1 python3 -m iretro.remote.admin --dossier $DATA "\$@"
WRAPPER
chmod 0755 /usr/local/bin/iretro-web

systemctl daemon-reload
systemctl enable -q iretro-web
systemctl restart iretro-web

# ---------------------------------------------------------------- HTTPS
DOMAIN=${1:-}
[ -n "$DOMAIN" ] || DOMAIN=$(sed -n 's/^\(.*\) { # iretro$/\1/p' "$CADDYFILE" 2>/dev/null | head -1 || true)
if [ -z "$DOMAIN" ]; then
  IP=$(curl -4fsS https://api.ipify.org) || fail "adresse IP du VPS introuvable : donne un nom de domaine."
  DOMAIN=${IP//./-}.sslip.io
fi

if [ -z "$(ss -Hltn 'sport = :443')" ] || systemctl is-active -q caddy; then
  apt-get install -y -qq caddy >/dev/null
  touch "$CADDYFILE"
  if grep -q '{ # iretro$' "$CADDYFILE"; then
    sed -i "s/^.* { # iretro\$/$DOMAIN { # iretro/" "$CADDYFILE"          # nouveau nom de domaine
  else
    # Le fichier livré avec Caddy ne montre qu'une page d'accueil sur le port 80 : il est mis de côté.
    if grep -q '/usr/share/caddy' "$CADDYFILE"; then mv "$CADDYFILE" "$CADDYFILE.origine"; fi
    sed -e "s/DOMAINE/$DOMAIN/g" -e "s/PORT/$PORT/g" "$CODE/installer/vps/Caddyfile" >> "$CADDYFILE"
  fi
  systemctl enable -q caddy
  systemctl reload-or-restart caddy
else
  echo
  echo "Un serveur web tient déjà le port 443 : rien n'y est changé. À lui ajouter pour $DOMAIN, avec son certificat :"
  echo
  sed -e "s/DOMAINE/$DOMAIN/g" -e "s/PORT/$PORT/g" "$CODE/installer/vps/nginx.conf"
fi

# ---------------------------------------------------------------- premier passage : mot de passe, stockage, jeton
# Chaque étape se refait si elle manque : une installation coupée en route reprend où elle en était.
if [ ! -f "$DATA/access.json" ]; then
  echo; until iretro-web mot-de-passe; do :; done
fi
if [ ! -f "$DATA/storage.json" ]; then
  echo; echo "Stockage en ligne de Mes moments (Backblaze) :"; until iretro-web stockage; do :; done
  systemctl restart iretro-web
fi
if ! iretro-web appareils | grep -q 'PC fixe'; then
  echo; echo "Jeton du PC, montré une seule fois :"; iretro-web jeton pc
fi
echo
echo "Page web : https://$DOMAIN"
