# Accès à distance (V2) : la page web privée

Mes courses, La semaine et Mes moments, depuis un portable ou un téléphone. Décisions de Quentin (spec, « Accès à
distance (V2) ») : **toutes les vidéos restent sur le PC**, allumé à la demande, et rien n'est à payer (25/12). Le reste,
quelques Mo de données et d'images, est gardé sur son VPS et se consulte PC éteint. L'allumage du PC et la lecture
de ses vidéos sont l'autre moitié de la V2 (`iretro.remote_pc`, `docs/allumage-a-distance.md`).

| | PC éteint | PC allumé |
| --- | --- | --- |
| Mes courses, La semaine | Tout, images comprises | Idem, avec les vidéos |
| Une course | Chiffres, carte, graphique, classement | Et la course en vidéo |
| Mes moments | La liste, les filtres, les étoiles, une image par moment | Et les vidéos, en boucle |

**Sans réglage, rien ne quitte le PC** : tout part de la section `[distance]` de config.toml, vide par défaut.

```
PC (iretro.remote.sync) ── données, interface, images ──> VPS (iretro.remote.server) ──> navigateur
PC (ses vidéos, allumé à la demande) ──────────> VPS, sans rien garder ──────────────────> navigateur
PC                      <── étoiles posées à distance ── VPS
```

## Mise en route (5 minutes, une fois)

1. **Sur le VPS** (Debian 12, Ubuntu 24.04 ou plus récent) :

   ```
   curl -fsSL https://raw.githubusercontent.com/Quentin0312/iracing-retro/main/installer/vps/install.sh -o install.sh
   sudo bash install.sh
   ```

   Il demande le mot de passe de la page (Entrée : il en tire un au hasard, à noter), puis montre une commande et un
   jeton.
2. **Sur le PC**, dans PowerShell : coller cette commande, puis le jeton. Le premier envoi part aussitôt.
3. **Sur le téléphone et le portable** : ouvrir l'adresse montrée, taper le mot de passe. Une fois par appareil.

Ensuite tout est automatique : à la fin de chaque analyse de nuit, et dès qu'une course ou une étoile change quand
l'appli est ouverte. Journal : `iRacingRetro/logs/distance.log`.

- **Un nom de domaine à soi**, au lieu d'une adresse faite avec l'IP du VPS (`203-0-113-7.sslip.io`) : le faire mener
  au VPS, puis `sudo bash install.sh retro.exemple.fr`.
- **Un site déjà sur ce VPS** n'est jamais touché. Avec Caddy, la page s'ajoute à côté ; avec nginx, deux lignes à
  coller s'affichent.
- **Un pare-feu chez l'hébergeur** : y ouvrir les ports 80 et 443. Celui du VPS (ufw) est réglé tout seul.
- **Installation coupée en route, ou un doute** : relancer. Ce qui manque est fait, rien n'est perdu ni redemandé.

### Sur le VPS, après

| Besoin | Commande |
| --- | --- |
| Appareils connectés, en retirer un (téléphone perdu) | `sudo iretro-web appareils`, `sudo iretro-web retirer <id>` |
| Changer le mot de passe (déconnecte tous les navigateurs) | `sudo iretro-web mot-de-passe` |
| Relier le PC à nouveau (l'ancien jeton ne vaut plus rien) | `sudo iretro-web jeton pc`, puis l'étape 2 ; `relay` pour l'ESP32 |
| Changer de nom de domaine | `sudo iretro-web adresse <nom>`, puis l'étape 2 |
| Tout mettre à jour maintenant | `sudo iretro-web mise-a-jour` |
| Tout retirer | `sudo iretro-web desinstaller`, puis sur le PC la commande qu'il montre (`--delier`) |

**Mises à jour** : rien à faire. Chaque nuit vers 4 h 30, la page prend le code de `main`, qui tourne sans aucun droit ;
s'il ne démarre pas, elle revient à celui d'avant. Ce qui tourne en administrateur (l'installation, `iretro-web`, les
services) ne change que par `mise-a-jour`, à la main. Caddy vient de son dépôt officiel et reçoit ses corrections avec
celles du système. Pour ne plus rien prendre la nuit : `sudo systemctl disable --now iretro-web-maj.timer`.

**Sauvegarde** : aucune à faire. Un VPS perdu se réinstalle (étapes 1 et 2) et le PC renvoie tout. Seules les étoiles
posées à distance et pas encore reprises par le PC seraient perdues.

## Les briques

| Module | Rôle | Où il tourne |
| --- | --- | --- |
| `remote/publication.py` | Prépare ce qui est publié : les réponses de `docs/api.md`, calculées par les mêmes vues que l'appli, et une image de 640 px par course et par moment | PC |
| `remote/sync.py`, `one_send.py` | L'envoi, quand il part, et l'arrêter quand ses fichiers doivent être libres | PC |
| `remote/server.py` | La page : connexion, réponses publiées, aiguillage des vidéos | VPS |
| `remote/store.py` | Ce que le VPS garde, une publication à la fois ; les étoiles en attente | VPS |
| `remote/access.py` | Mot de passe, appareils, jetons, frein aux essais | VPS |
| `installer/vps/` | Installation (`install.sh`), commande `iretro-web`, services, réglages de Caddy et de nginx | VPS |
| `remote/admin.py` | Mot de passe, jetons et appareils, pour `iretro-web` | VPS |

Le VPS ne sait rien d'une course : il sert des réponses toutes faites. Une page de l'appli marche donc à distance sans
rien ajouter ici. Les modules du VPS n'utilisent que la bibliothèque standard de Python, `iretro.formats` et `iretro.remote_pc.hub`
(`tests/test_architecture.py`).

L'interface est celle de l'appli, envoyée par le PC avec le reste : la page web a toujours la même version. Le PC marque
son `index.html` de `data-remote` (`app/src/lib/remote.ts`), ce qui change cinq choses : l'écran de connexion, pas
d'Analyses ni de Réglages, Mes moments seulement sur un téléphone, l'allumage du PC à la place d'une vidéo qui y est, et
pas de bouton pour copier une action (la copie va dans le presse-papiers du PC).

## Échanges

Adresses de la page, derrière la connexion :

| Adresse | Réponse |
| --- | --- |
| `GET /api/session` | `{"signed_in": bool}`, sans connexion ; repousse la fin du cookie |
| `POST /api/session` `{"password"}` | Connecte cet appareil ; 401 mauvais mot de passe, 429 trop d'essais |
| `GET /api/races`, `/api/races/<id>`, `/api/weeks`, `/api/weeks/<clé>`, `/api/moments` | Comme le serveur local. `vignette` d'une course : une image `posters/…` ; `image` d'un moment : la sienne, ou `null` |
| `POST /api/moments/favorite` | Comme le serveur local ; montrée tout de suite, reprise par le PC à son prochain envoi |
| `GET /media/posters/…`, `GET /media/circuits/…` | L'image (d'une course, d'un moment ; la photo d'un circuit) |
| `GET /media/…` | Une vidéo : lue sur le PC, 503 s'il ne répond pas |
| `/api/pc`, `/api/pc/wake`, `/api/pc/watching` | Allumage du PC : `docs/allumage-a-distance.md` |

Du PC, avec `Authorization: Bearer <jeton du PC>` :

| Adresse | Rôle |
| --- | --- |
| `POST /sync/plan` `{"publication"}` | Ce qui manque : `files` (empreintes à envoyer) ; et `stars`, `stars_last` |
| `POST /sync/stars` `{"last"}` | Les étoiles jusqu'à ce numéro sont reprises : elles ne sont plus rendues, la page les montre toujours |
| `PUT /sync/files/<sha256>` | Un contenu ; refusé si l'empreinte ne correspond pas |
| `POST /sync/publish` `{"publication", "stars_last"}` | Sert cette publication, d'un coup ; 422 s'il manque quelque chose |

### Un envoi

1. Reprendre les étoiles posées à distance (`moments_view.apply_stars`) et le dire aussitôt : un envoi coupé ne les
   reprend pas deux fois.
2. Calculer les réponses et les images, avec un cache dans `iRacingRetro/distance/` (tout s'y refait).
3. Envoyer les contenus que le VPS n'a pas, puis publier le tout d'un coup.

Un seul envoi à la fois, en priorité basse. Il ne part pas si iRacing est ouvert, si une analyse tourne ou si le dossier
des données se déplace. En route, il s'arrête en une seconde ou deux, dès qu'iRacing s'ouvre ou que
l'appli a besoin de ses fichiers : déplacer les données, tout supprimer, installer une mise à jour
(`one_send.stop_running`). Ce qui est en ligne y reste, la suite part plus tard.

### `publication.json`

Format `iretro.publication`, schéma [publication.schema.json](schemas/publication.schema.json) : `files`, chemin servi vers
`sha256`, `type`, `gzip`. Un contenu qui ne sert plus est effacé une publication plus tard.

## Sécurité

- Mot de passe gardé par scrypt, jetons par leur empreinte SHA-256 : `access.json` volé n'ouvre rien. Un mot de passe que
  les robots essaient en premier est refusé.
- 5 mauvais mots de passe par abonné (une adresse IPv4, ou tout un /64 en IPv6) en 15 minutes, 100 par heure en tout,
  comptés avant d'être vérifiés.
- Cookie `__Host-`, `HttpOnly`, `Secure`, `SameSite=Strict`, valable 400 jours et repoussé à chaque visite. `SameSite` ne
  suffit pas : pour un navigateur, toutes les adresses en `sslip.io` sont le même site. Une action n'est donc acceptée
  que de la page elle-même (origine et contenu JSON), et rien n'est donné à une autre page (`Sec-Fetch-Site`,
  `Cross-Origin-Resource-Policy`).
- Caddy garde ses connexions au service ouvertes et y fait passer tous les visiteurs. Les deux doivent voir une demande
  finir au même endroit : une seule longueur, en chiffres, aucun corps là où rien n'est attendu, et une connexion où il
  reste quelque chose à lire se ferme. Une demande a 10 secondes pour arriver, et 200 passent à la fois au plus.
- Le service écoute sur 127.0.0.1 derrière HTTPS, sous un utilisateur sans droits. Il n'écrit que dans
  `/var/lib/iretro`, ne voit ni les dossiers personnels ni les autres programmes, et ne peut appeler personne, ni dehors
  ni sur le VPS (`iretro-web.service`). Il ne note ni adresses ni pages vues. Les moteurs de recherche sont tenus à
  l'écart (`noindex`).
- Le jeton du PC ne part qu'en HTTPS et ne suit aucune redirection. Le PC n'envoie que des vidéos de `iRacingRetro/` ; un
  chemin qui en sort est refusé sans être cherché (`media.py`).
- Une adresse en `sslip.io` dépend de ce service gratuit, comme tout nom dépend de qui le tient. Un nom à soi l'évite.

## Vérifié, et ce qui reste à vérifier

`tests/test_remote_sync.py` envoie une vraie course (Oulton Park) à un faux VPS, puis relit tout comme un navigateur.
`tests/visual/remote.spec.ts` couvre les écrans, téléphone compris.

`tests/vps/lancer.sh debian:12` installe la page pour de vrai sur une machine neuve et jetable (Docker), la relance, la met
à jour, la casse et la retire. La CI le fait sur Debian 12 et 13, Ubuntu 24.04 et 26.04 dès que ce qui tourne sur le VPS
change (`.github/workflows/vps.yml`).

Essayé en plus à la main sur Ubuntu 24.04, avec un faux PC, un faux Let's Encrypt et un vrai navigateur : coupure de la
connexion au VPS et Ctrl+C en route, ufw, nginx et certbot déjà en place, changement d'adresse, redémarrage du VPS, réseau
coupé, PC éteint pendant une vidéo, VPS perdu puis refait, Let's Encrypt et GitHub en panne.

Ne se vérifie qu'avec Quentin : son VPS et le pare-feu de son hébergeur, et la lecture des vidéos de son PC (HEVC, 15 Mb/s)
sur son téléphone et son portable.
