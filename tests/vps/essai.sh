#!/usr/bin/env bash
# Installe pour de vrai la page web privée, la relance, la met à jour, la casse, la retire. Lancé par lancer.sh dans une
# machine neuve et jetable, où /srv/github.git joue GitHub ; jamais sur un vrai VPS.
set -euo pipefail
[ -d /srv/github.git ] || { echo "À lancer par tests/vps/lancer.sh." >&2; exit 1; }
SITE=https://retro.localhost        # en .localhost, Caddy fait lui-même son certificat
MOT_DE_PASSE="un mot de passe long"
FAIT=/root/fait.txt

etape() { echo; echo "--- $*"; }
verifie() {
  local quoi=$1
  shift
  if "$@" >/tmp/vu.txt 2>&1; then echo "ok   $quoi"; else echo "NON  $quoi"; cat /tmp/vu.txt; exit 1; fi
}
refuse() { ! "$@"; }
connait_le_certificat() {
  local racine=/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt
  until [ -s "$racine" ]; do sleep 0.2; done
  cp "$racine" /usr/local/share/ca-certificates/essai.crt
  update-ca-certificates >/dev/null 2>&1
}
installe() {
  connait_le_certificat &
  bash /srv/install.sh "$@" > "$FAIT" 2>&1 < /dev/null || { cat "$FAIT"; exit 1; }
  wait
}
statut() { curl -sS -o /tmp/corps -w '%{http_code}' --max-time 10 "$@"; }
repond() { [ "$(statut "$SITE/api/session")" = 200 ]; }
version() { git -C /opt/iretro rev-parse HEAD; }
demarre_a() { systemctl show -p ExecMainStartTimestampMonotonic --value iretro-web; }
publie() { git -C /root/code commit -q -am "$1" && git -C /root/code push -q origin main; }

printf '[url "file:///srv/github.git"]\n\tinsteadOf = https://github.com/Quentin0312/iracing-retro.git\n[safe]\n\tdirectory = *\n[user]\n\tname = essai\n\temail = essai@exemple.fr\n' > /etc/gitconfig

etape "Première installation, sans personne au clavier"
installe retro.localhost
verifie "elle le dit" grep -q "La page répond : $SITE" "$FAIT"
verifie "le PC a sa commande" grep -q "iretro.remote.sync --regler $SITE\$" "$FAIT"
verifie "et son jeton" grep -qE '^  [A-Za-z0-9_-]{43}$' "$FAIT"
verifie "le mot de passe reste à choisir" grep -q "Il reste à choisir le mot de passe" "$FAIT"
verifie "Caddy vient de son dépôt officiel" bash -c "apt-cache policy caddy | grep -A1 '\*\*\*' | grep -q dl.cloudsmith.io"
verifie "ses corrections s'installeront seules" bash -c "unattended-upgrade --dry-run --debug 2>&1 | grep -i 'allowed origins' | grep -q dl.cloudsmith.io"
verifie "le service est bien enfermé" systemd-analyze security --threshold=20 iretro-web
verifie "la mise à jour de nuit est prévue" systemctl is-active iretro-web-maj.timer

etape "Entrer"
verifie "le mot de passe se choisit" bash -c "printf '%s\n%s\n' '$MOT_DE_PASSE' '$MOT_DE_PASSE' | iretro-web mot-de-passe"
verifie "rien sans se connecter" [ "$(statut "$SITE/api/races")" = 401 ]
verifie "un faux mot de passe est refusé" [ "$(statut -H 'Content-Type: application/json' -d '{"password":"non"}' "$SITE/api/session")" = 401 ]
verifie "le vrai ouvre" [ "$(statut -c /root/cookies -H 'Content-Type: application/json' -d "{\"password\":\"$MOT_DE_PASSE\"}" "$SITE/api/session")" = 200 ]
verifie "la page est vide tant que le PC n'a rien envoyé" [ "$(statut -b /root/cookies "$SITE/api/races")" = 404 ]

etape "Relancer ne perd rien et ne demande rien"
cp /var/lib/iretro/access.json /root/avant.json
installe
verifie "accès inchangés" cmp /root/avant.json /var/lib/iretro/access.json
verifie "même adresse, sans la redonner" [ "$(iretro-web adresse)" = "$SITE" ]
verifie "pas de nouveau jeton" refuse grep -q PowerShell "$FAIT"
verifie "toujours connecté" [ "$(statut -b /root/cookies "$SITE/api/races")" = 404 ]

etape "Les mises à jour de la nuit"
git clone -q /srv/github.git /root/code
debut=$(demarre_a)
echo >> /root/code/README.md
publie "Un changement ailleurs"
verifie "un changement ailleurs est pris" iretro-web maj-auto
verifie "sans relancer la page" [ "$(demarre_a)" = "$debut" ]
echo "# correction" >> /root/code/iretro/remote/server.py
publie "Une correction de la page"
verifie "une correction de la page est prise" iretro-web maj-auto
verifie "la page est relancée" [ "$(demarre_a)" != "$debut" ]
bonne=$(version)
sed -i '1i raise RuntimeError("cassé")' /root/code/iretro/remote/server.py
publie "Une version cassée"
verifie "une version cassée est refusée" refuse iretro-web maj-auto
verifie "retour à celle d'avant" [ "$(version)" = "$bonne" ]
verifie "la page répond" repond
mv /srv/github.git/HEAD /srv/github.git/HEAD.panne
verifie "GitHub en panne : rien ne change" refuse iretro-web maj-auto
verifie "la page répond toujours" repond
mv /srv/github.git/HEAD.panne /srv/github.git/HEAD

etape "Tout retirer"
verifie "rien sans un oui" refuse bash -c "echo non | iretro-web desinstaller"
verifie "tout se retire" bash -c "echo oui | iretro-web desinstaller"
verifie "rien ne reste" bash -c '! find /etc /opt /usr/local /usr/share/keyrings /var/lib -path /var/lib/dpkg -prune -o \( -iname "*iretro*" -o -iname "*caddy*" \) -print | grep .'
verifie "les ports sont libres" bash -c "[ -z \"\$(ss -Hltn 'sport = :80 or sport = :443 or sport = :8787')\" ]"

etape "Un Caddy déjà en place, avec un autre site"
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq caddy >/dev/null 2>&1
printf 'autre.localhost {\n\trespond "mon autre site"\n}\n' > /etc/caddy/Caddyfile
systemctl reload-or-restart caddy
cp /etc/caddy/Caddyfile /root/Caddyfile
git -C /root/code revert --no-edit HEAD >/dev/null
git -C /root/code push -q origin main
installe retro.localhost
verifie "la page répond" repond
verifie "l'autre site aussi" [ "$(statut https://autre.localhost)$(cat /tmp/corps)" = "200mon autre site" ]
verifie "un nom déjà pris est refusé" refuse iretro-web adresse autre.localhost
verifie "et la page répond toujours" repond
verifie "tout se retire" bash -c "echo oui | iretro-web desinstaller"
verifie "l'autre site reste, réglages identiques" cmp /root/Caddyfile /etc/caddy/Caddyfile
verifie "et répond" [ "$(statut https://autre.localhost)" = 200 ]
echo
echo "Tout est bon."
