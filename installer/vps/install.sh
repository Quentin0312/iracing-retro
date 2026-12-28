#!/usr/bin/env bash
# Installe, met à jour ou retire la page web privée sur un VPS Debian (12 et suivants) ou Ubuntu (24.04 et suivants).
#
#   curl -fsSL https://raw.githubusercontent.com/Quentin0312/iracing-retro/main/installer/vps/install.sh -o install.sh
#   sudo bash install.sh [nom de domaine]
#
# Sans nom de domaine, l'adresse est faite avec l'IP du VPS (203-0-113-7.sslip.io). Relancer ne perd rien : ce qui
# manque est fait, le reste est mis à jour. Ensuite, tout passe par « sudo iretro-web ». Détail : docs/acces-distance.md.
set -euo pipefail

REPO=https://github.com/Quentin0312/iracing-retro.git
CODE=/opt/iretro
DATA=/var/lib/iretro
NOTES=/etc/iretro               # l'adresse de la page, celle donnée au PC, et ce qu'il faudra défaire pour tout retirer
CADDY=/etc/caddy

fail() { echo "Arrêt : $*" >&2; exit 1; }
packages() { DEBIAN_FRONTEND=noninteractive apt-get -qq -o DPkg::Lock::Timeout=600 -o Dpkg::Options::=--force-confold "$@" >/dev/null; }

# Un VPS neuf installe ses propres mises à jour au démarrage : on attend son tour. Un dépôt en panne n'arrête rien ici.
refresh_packages() {
  local said tries
  for tries in $(seq 60); do
    said=$(LC_ALL=C apt-get update -qq 2>&1) && return 0
    [[ $said == *"Could not get lock"* ]] || break
    [ "$tries" -gt 1 ] || echo "Le VPS installe ses mises à jour : j'attends qu'il ait fini."
    sleep 5
  done
  echo "$said" >&2
}

get_code() {
  local branch=${IRETRO_BRANCH:-}
  if [ -d "$CODE/.git" ]; then
    branch=${branch:-$(git -C "$CODE" symbolic-ref --short HEAD)}
    git -C "$CODE" fetch -q --depth 1 origin "$branch" || fail "GitHub ne répond pas. Rien n'est changé, relance plus tard."
    git -C "$CODE" checkout -q -f -B "$branch" FETCH_HEAD
  else
    rm -rf "$CODE.neuf"
    git clone -q --depth 1 --branch "${branch:-main}" "$REPO" "$CODE.neuf" || fail "GitHub ne répond pas. Relance plus tard."
    mv -T "$CODE.neuf" "$CODE"
  fi
}

# ---------------------------------------------------------------- l'adresse de la page
is_public() {
  [[ $1 =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] \
    && [[ ! $1 =~ ^(0|10|127|169\.254|192\.168|172\.(1[6-9]|2[0-9]|3[01])|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7]))\. ]]
}

public_ip() {
  local ip
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p') || true
  # Derrière une traduction d'adresses, le VPS ne connaît pas la sienne : un site la lui dit.
  is_public "$ip" || ip=$(curl -4fsS --max-time 15 https://api.ipify.org 2>/dev/null) || true
  is_public "$ip" && echo "$ip"
}

choose_domain() {
  local domain=${1,,} ip
  domain=${domain#http://} domain=${domain#https://} domain=${domain%%/*}
  [ -n "$domain" ] || domain=$(cat "$NOTES/adresse" 2>/dev/null) || true
  if [ -z "$domain" ]; then
    ip=$(public_ip) || fail "adresse IP du VPS introuvable. Donne un nom de domaine : sudo bash install.sh retro.exemple.fr"
    domain=${ip//./-}.sslip.io
  fi
  [[ $domain =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]([a-z0-9-]*[a-z0-9])?$ ]] || fail "« $domain » n'est pas un nom de domaine."
  echo "$domain"
}

# ---------------------------------------------------------------- le service
install_service() {
  # Il tourne sous son propre utilisateur, sans mot de passe ni accès au reste de la machine.
  id iretro >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin iretro
  install -d -m 0700 -o iretro -g iretro "$DATA"
  if [ -n "$(ss -Hltn 'sport = :8787')" ] && ! systemctl -q is-active iretro-web; then
    fail "un autre programme tient déjà le port 8787 de ce VPS."
  fi
  install -m 0644 "$CODE"/installer/vps/iretro-web{.service,-maj.service,-maj.timer} /etc/systemd/system/
  install -m 0755 "$CODE/installer/vps/iretro-web" /usr/local/bin/iretro-web
  systemctl daemon-reload
  systemctl -q enable iretro-web iretro-web-maj.timer
  systemctl restart iretro-web iretro-web-maj.timer
  iretro-web repond || fail "la page ne démarre pas. Ce qu'elle en dit : sudo journalctl -u iretro-web -n 30"
}

# ---------------------------------------------------------------- HTTPS
open_firewall() {
  command -v ufw >/dev/null || return 0
  local port rules
  rules=$(LC_ALL=C ufw status)
  [[ $rules == *"Status: active"* ]] || return 0
  for port in 80/tcp 443; do
    if [[ ! $rules =~ $'\n'$port\ +ALLOW ]]; then
      ufw allow "$port" >/dev/null
      echo "$port" >> "$NOTES/ufw"
      echo "Pare-feu : port ${port%/*} ouvert."
    fi
  done
}

# La première version de ce script (12/2026) écrivait la page dans le Caddyfile même : elle est reprise, avec son adresse.
adopt_first_version() {
  local file=$CADDY/Caddyfile
  grep -q ' { # iretro$' "$file" 2>/dev/null || return 0
  sed -n 's/ { # iretro$//p' "$file" | tee "$NOTES/pc" > "$NOTES/adresse"
  sed -i -e '/^# La page web privée de Rétro iRacing/d' -e '/ { # iretro$/,/^}$/d' "$file"
  grep -q '[^[:space:]]' "$file" || touch "$NOTES/caddy"
}

# Celui de Debian et d'Ubuntu date de 2022 et ne reçoit plus toutes les corrections : le dépôt officiel d'abord, essayé de
# nouveau à chaque mise à jour tant qu'il a manqué. Un Caddy qui était là avant la page reste comme il est.
install_caddy() {
  local key=/usr/share/keyrings/caddy-stable.asc list=/etc/apt/sources.list.d/caddy-stable.list site=https://dl.cloudsmith.io/public/caddy/stable
  if command -v caddy >/dev/null && { [ ! -f "$NOTES/caddy" ] || [ -f "$list" ]; }; then return; fi
  touch "$NOTES/caddy"
  if curl -fsSL --max-time 30 "$site/gpg.key" -o "$key" 2>/dev/null; then
    chmod 0644 "$key"
    echo "deb [signed-by=$key] $site/deb/debian any-version main" > "$list"
    # Ses corrections s'installent seules, avec celles du système.
    echo 'Unattended-Upgrade::Origins-Pattern:: "site=dl.cloudsmith.io";' > /etc/apt/apt.conf.d/52caddy-stable
    refresh_packages
    ! packages install caddy || return 0
  fi
  rm -f "$key" "$list" /etc/apt/apt.conf.d/52caddy-stable
  refresh_packages
  packages install caddy || fail "Caddy ne s'installe pas (voir au-dessus)."
}

# La page a son fichier à elle, que le Caddyfile lit : les autres sites de ce VPS n'y sont jamais touchés. C'est Caddy
# qui juge : tant qu'il refuse, il continue avec ses réglages d'avant.
configure_caddy() {
  local file=$CADDY/Caddyfile page=$CADDY/iretro.caddy shipped said
  touch "$file"
  cp -p "$file" "$file.avant"
  [ ! -f "$page" ] || cp -p "$page" "$page.avant"
  if ! grep -q '^import iretro\.caddy' "$file"; then
    # Le fichier livré avec Caddy, jamais modifié, ne montre qu'une page d'accueil : il est mis de côté.
    shipped=$(dpkg-query -W -f='${Conffiles}\n' caddy 2>/dev/null | awk '$1 == "/etc/caddy/Caddyfile" { print $2 }')
    if [ "$(md5sum < "$file" | cut -d' ' -f1)" = "$shipped" ]; then
      cp -p "$file" "$file.origine"
      : > "$file"
    fi
    [ ! -s "$file" ] || echo >> "$file"
    echo 'import iretro.caddy  # la page web privée de Rétro iRacing' >> "$file"
  fi
  sed "s/DOMAINE/$1/" "$CODE/installer/vps/Caddyfile" > "$page"
  systemctl -q enable caddy
  if ! systemctl reload-or-restart caddy 2>/dev/null; then
    said=$(journalctl -u caddy -n 50 -o cat --no-pager | grep '^Error' | tail -1) || true
    mv "$file.avant" "$file"
    rm -f "$page"
    [ ! -f "$page.avant" ] || mv "$page.avant" "$page"
    systemctl reload-or-restart caddy 2>/dev/null || true
    echo "$said" >&2
    fail "Caddy refuse d'ajouter $1 à ses sites. Ses réglages sont remis comme avant."
  fi
  rm -f "$file.avant" "$page.avant"
}

page_answers() { curl -fsS --max-time 5 --resolve "$1:443:127.0.0.1" "https://$1/api/session" >/dev/null 2>&1; }

READY=                          # oui quand la page répond en HTTPS
serve_https() {
  local domain=$1 ip tries
  if ! systemctl -q is-active caddy && [ -n "$(ss -Hltn 'sport = :80 or sport = :443')" ]; then
    echo "$domain" > "$NOTES/adresse"
    ! page_answers "$domain" || { READY=oui; return; }
    echo
    echo "Un autre serveur web tient déjà les ports 80 et 443 : rien n'y est changé. S'il s'agit de nginx :"
    echo
    echo "  sudo iretro-web nginx | sudo tee /etc/nginx/conf.d/iretro.conf"
    echo "  sudo apt install -y python3-certbot-nginx && sudo certbot --nginx -d $domain"
    echo
    echo "Un autre : lui faire envoyer https://$domain vers http://127.0.0.1:8787, sans rien mettre en tampon."
    return
  fi
  install_caddy
  configure_caddy "$domain"
  echo "$domain" > "$NOTES/adresse"
  for tries in $(seq 45); do
    ! page_answers "$domain" || { READY=oui; return; }
    [ "$tries" != 3 ] || echo "Certificat HTTPS de $domain : une minute au plus…"
    sleep 2
  done
  ip=$(public_ip) || ip="l'adresse IP du VPS"
  echo
  echo "Pas encore de certificat. Caddy réessaie tout seul, mais il faut :"
  echo "- que $domain mène à $ip ;"
  echo "- que les ports 80 et 443 soient ouverts chez l'hébergeur du VPS."
  if [[ $domain == *.sslip.io && $(journalctl -u caddy -n 300 --no-pager) == *rateLimited* ]]; then
    echo "Let's Encrypt a déjà donné trop de certificats cette semaine. Une autre adresse : sudo iretro-web adresse $ip.nip.io"
  fi
  echo "Ce qu'en dit Caddy : sudo journalctl -u caddy -n 20"
}

# ---------------------------------------------------------------- mot de passe, jeton
# Chaque étape se refait si elle manque : une installation coupée en route reprend où elle en était.
first_password() {
  local code
  [[ $(iretro-web manque) == *mot-de-passe* ]] || return 0
  # Sans terminal, personne ne peut répondre : la page reste fermée en attendant.
  { : < /dev/tty; } 2>/dev/null || return 0
  echo
  while :; do
    code=0
    iretro-web mot-de-passe < /dev/tty || code=$?
    [ "$code" = 1 ] || return 0       # 1 : refusé, on redemande ; Ctrl+C : ce sera pour plus tard
  done
}

# Le PC a besoin de l'adresse et d'un jeton : la première fois, et quand l'adresse n'est plus celle qu'il connaît.
link_pc() {
  [[ $(iretro-web manque) == *jeton* ]] || ! cmp -s "$NOTES/adresse" "$NOTES/pc" || return 0
  echo
  iretro-web jeton pc
}

# ---------------------------------------------------------------- tout retirer
uninstall() {
  local answer='' caddy_gone='' port
  echo "La page, ses accès et ce qu'elle garde ici seront effacés. Tes données restent sur le PC."
  read -r -p "Tout retirer de ce VPS ? (oui/non) " answer || true
  [ "$answer" = oui ] || fail "rien n'est retiré."
  systemctl -q disable --now iretro-web iretro-web-maj.timer 2>/dev/null || true
  if [ -f "$CADDY/iretro.caddy" ]; then
    rm -f "$CADDY/iretro.caddy"
    sed -i -e '/^$/{N;/\nimport iretro\.caddy/d}' -e '/^import iretro\.caddy/d' "$CADDY/Caddyfile"
    if [ -f "$NOTES/caddy" ] && ! grep -q '[^[:space:]]' "$CADDY/Caddyfile"; then
      # Installé pour la page, et rien d'autre ne s'en sert.
      caddy_gone=oui
      systemctl -q disable --now caddy || true
      packages purge caddy
      rm -rf /var/lib/caddy
      rm -f "$CADDY"/Caddyfile{,.origine} /usr/share/keyrings/caddy-stable.asc /etc/apt/sources.list.d/caddy-stable.list \
        /etc/apt/apt.conf.d/52caddy-stable /var/lib/apt/lists/dl.cloudsmith.io_public_caddy_*
      rmdir "$CADDY" 2>/dev/null || true
    else
      grep -q '[^[:space:]]' "$CADDY/Caddyfile" || [ ! -f "$CADDY/Caddyfile.origine" ] || mv "$CADDY/Caddyfile.origine" "$CADDY/Caddyfile"
      systemctl reload-or-restart caddy || true
    fi
  elif [ -f /etc/nginx/conf.d/iretro.conf ]; then
    echo "Le réglage de nginx reste : /etc/nginx/conf.d/iretro.conf"
  fi
  if [ -n "$caddy_gone" ] && [ -f "$NOTES/ufw" ]; then
    while read -r port; do
      ufw delete allow "$port" >/dev/null || true
    done < "$NOTES/ufw"
  elif [ -f "$NOTES/ufw" ]; then
    echo "Ouverts dans le pare-feu pour la page, ces ports le restent, pour l'autre site : $(paste -sd' ' "$NOTES/ufw")"
  fi
  rm -f /etc/systemd/system/iretro-web{.service,-maj.service,-maj.timer} /var/lib/systemd/timers/stamp-iretro-web-maj.timer /usr/local/bin/iretro-web
  systemctl daemon-reload
  ! id iretro >/dev/null 2>&1 || userdel iretro
  rm -rf "$DATA" "$CODE" "$NOTES"
  echo "Tout est retiré."
}

main() {
  [ "$(id -u)" = 0 ] || fail "à lancer avec sudo."
  command -v apt-get >/dev/null || fail "ce script est fait pour Debian ou Ubuntu."
  umask 022
  case "${1:-}" in
    --desinstaller) uninstall; return ;;
    --mise-a-jour) shift ;;
    -*) fail "option inconnue : $1" ;;
  esac
  if [ "${IRETRO_SUITE:-}" != oui ]; then
    refresh_packages
    packages install git python3 curl iproute2
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail "il faut Python 3.11 au moins (ici : $(python3 --version))."
    get_code
    # Un vieux script gardé sur le VPS ne fait que ces lignes : la suite est toujours celle de la version installée.
    IRETRO_SUITE=oui exec bash "$CODE/installer/vps/install.sh" "$@"
  fi
  install -d "$NOTES"
  adopt_first_version
  local domain
  domain=$(choose_domain "${1:-}")
  [ -f "$NOTES/adresse" ] || echo "$domain" > "$NOTES/adresse"      # retenue même si la suite est coupée
  install_service
  open_firewall
  first_password
  serve_https "$domain"
  link_pc
  echo
  [[ $(iretro-web manque) != *mot-de-passe* ]] || echo "Il reste à choisir le mot de passe de la page : sudo iretro-web mot-de-passe"
  if [[ $(apt-config dump APT::Periodic::Unattended-Upgrade) != *'"1"'* ]]; then
    echo "Conseil : les corrections de sécurité de ce VPS ne s'installent pas seules. Pour ça : sudo apt install unattended-upgrades"
  fi
  [ -n "$READY" ] || fail "la page est installée, mais https://$domain ne répond pas encore (voir au-dessus)."
  echo "La page répond : https://$domain"
}

main "$@"
exit
