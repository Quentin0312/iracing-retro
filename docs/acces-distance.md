# Accès à distance (V2) : la page web privée

Mes courses, La semaine et Mes moments, depuis un portable ou un téléphone, PC éteint compris. Décidé avec Quentin le
23/12 (spec, « Accès à distance (V2) »). Les courses entières se lisent sur le PC, allumé à la demande : c'est
l'autre moitié de la V2 (`iretro.remote_pc`, `docs/allumage-a-distance.md`).

**Sans réglage, rien ne quitte le PC** : tout part de la section `[distance]` de config.toml, vide par défaut.

```
PC (iretro.remote.sync) ── données, interface, images ──> VPS (iretro.remote.server) ──> navigateur
                        ── copies de Mes moments ──> stockage en ligne ──────────────────> navigateur
                        <── étoiles posées à distance ── VPS
```

## Mise en route (15 minutes, une fois)

1. **Backblaze** ([backblaze.com](https://www.backblaze.com/cloud-storage)) : ouvrir un compte B2, puis créer un seau
   **Private** (région Europe à l'ouverture du compte, elle ne se change plus). Dans ses « Lifecycle Settings », garder
   seulement la dernière version des fichiers. Noter son **Endpoint** (`s3.eu-central-003.backblazeb2.com`).
   Puis « Application Keys », ajouter une clé limitée à ce seau, en lecture et écriture : noter **keyID** et
   **applicationKey** (la clé principale du compte ne marche pas avec cette interface).
2. **VPS** (Debian 12, Ubuntu 24.04 ou plus récent) : si on a un nom de domaine, le faire pointer vers le VPS. Puis

   ```
   curl -fsSL https://raw.githubusercontent.com/Quentin0312/iracing-retro/main/installer/vps/install.sh -o install.sh
   sudo bash install.sh retro.exemple.fr      # sans nom : une adresse faite avec l'IP du VPS
   ```

   Il demande le mot de passe de la page (10 caractères au moins), les quatre valeurs de Backblaze, et montre le
   jeton du PC. Un serveur web déjà en place sur le port 443 n'est pas touché : le bloc nginx à lui ajouter s'affiche.
3. **PC** : `python -m iretro.remote.sync --regler https://retro.exemple.fr`, coller le jeton, puis
   `python -m iretro.remote.sync` pour le premier envoi.

Ensuite tout est automatique : à la fin de chaque analyse de nuit, et dès qu'une course ou une étoile change quand
l'appli est ouverte. Journal : `iRacingRetro/logs/distance.log`.

Coût : 10 Go gratuits chez Backblaze, puis 6,95 $ par To et par mois ; lecture gratuite jusqu'à trois fois ce qui est
stocké, puis 0,01 $ par Go ([tarif](https://www.backblaze.com/cloud-storage/pricing), lu le 24/12/2026). L'envoi
s'arrête à 9,5 Go (`max_gb` de `storage.json`), soit environ 600 moments : au-delà, mes préférés puis les plus récents
restent en ligne, les autres en sortent (ils se revoient dans leur course).

### Sur le VPS, après

| Besoin | Commande |
| --- | --- |
| Mettre à jour | relancer `sudo bash install.sh` |
| Appareils connectés, en retirer un (téléphone perdu) | `sudo iretro-web appareils`, `sudo iretro-web retirer <id>` |
| Changer le mot de passe (déconnecte tous les navigateurs) | `sudo iretro-web mot-de-passe` |
| Nouveau jeton (l'ancien ne vaut plus rien) | `sudo iretro-web jeton pc`, ou `relay` pour l'ESP32 |
| Changer de stockage (tout y est redéposé ; l'ancien seau se vide chez son hébergeur) | `sudo iretro-web stockage`, puis `sudo systemctl restart iretro-web` |
| Changer de nom de domaine | relancer `sudo bash install.sh <nom>`, puis l'étape 3 sur le PC |

Rien n'est à sauvegarder sur le VPS : s'il est perdu, on réinstalle et le PC renvoie tout. Seules les étoiles posées
à distance et pas encore reprises par le PC seraient perdues.

## Les briques

| Module | Rôle | Où il tourne |
| --- | --- | --- |
| `remote/publication.py` | Prépare ce qui est publié : les réponses de `docs/api.md`, calculées par les mêmes vues que l'appli | PC |
| `remote/clips.py` | La copie légère d'un moment (H.264 1080p, 8 Mb/s au plus, lisible partout) et l'image d'une course | PC |
| `remote/sync.py`, `one_send.py` | L'envoi, quand il part, et l'arrêter quand ses fichiers doivent être libres | PC |
| `remote/server.py` | La page : connexion, réponses publiées, aiguillage des vidéos | VPS |
| `remote/store.py` | Ce que le VPS garde, une publication à la fois ; les étoiles en attente | VPS |
| `remote/access.py` | Mot de passe, appareils, jetons, frein aux essais | VPS |
| `remote/s3.py` | Adresses signées du stockage | VPS |
| `remote/admin.py`, `installer/vps/` | Installation et gestion | VPS |

Le VPS ne sait rien d'une course : il sert des réponses toutes faites. Une page de l'appli marche donc à distance sans
rien ajouter ici. Les modules du VPS n'utilisent que la bibliothèque standard de Python et `iretro.formats`
(`tests/test_architecture.py`).

L'interface est celle de l'appli, envoyée par le PC avec le reste : la page web a toujours la même version. Le PC marque
son `index.html` de `data-remote` (`app/src/lib/remote.ts`), ce qui change quatre choses : l'écran de connexion, pas
d'Analyses ni de Réglages, Mes moments seulement sur un téléphone, et l'allumage du PC à la place d'une vidéo qui y est.

## Échanges

Adresses de la page, derrière la connexion :

| Adresse | Réponse |
| --- | --- |
| `GET /api/session` | `{"signed_in": bool}`, sans connexion ; repousse la fin du cookie |
| `POST /api/session` `{"password"}` | Connecte cet appareil ; 401 mauvais mot de passe, 429 trop d'essais |
| `GET /api/races`, `/api/races/<id>`, `/api/weeks`, `/api/weeks/<clé>`, `/api/moments` | Comme le serveur local. `vignette` d'une course : une image `posters/…` ; `video` d'un moment : sa copie `moments/…`. Un moment sans copie en ligne n'y est pas |
| `POST /api/moments/favorite` | Comme le serveur local ; montrée tout de suite, reprise par le PC à son prochain envoi |
| `GET /media/moments/…` | 302 vers le stockage, adresse signée valable 6 h |
| `GET /media/posters/…` | L'image |
| `GET /media/…` | Toute autre vidéo : lue sur le PC, 503 s'il ne répond pas |
| `/api/pc`, `/api/pc/wake`, `/api/pc/watching` | Allumage du PC : `docs/allumage-a-distance.md` |

Du PC, avec `Authorization: Bearer <jeton du PC>` :

| Adresse | Rôle |
| --- | --- |
| `POST /sync/plan` `{"publication"}` | Ce qui manque : `files` (empreintes à envoyer), `clips` (`path`, `url` où la déposer), et `stars`, `stars_last`, `used_bytes`, `max_bytes` (`null` sans stockage) |
| `POST /sync/stars` `{"last"}` | Les étoiles jusqu'à ce numéro sont reprises : elles ne sont plus rendues, la page les montre toujours |
| `PUT /sync/files/<sha256>` | Un contenu ; refusé si l'empreinte ne correspond pas |
| `POST /sync/clip` `{"path", "bytes"}` | Cette copie est dans le stockage |
| `POST /sync/publish` `{"publication", "stars_last"}` | Sert cette publication, d'un coup ; 422 s'il manque quelque chose |

### Un envoi

1. Reprendre les étoiles posées à distance (`moments_view.apply_stars`) et le dire aussitôt : un envoi coupé ne les
   reprend pas deux fois.
2. Calculer les réponses, avec un cache dans `iRacingRetro/distance/` (tout s'y refait).
3. Publier les données tout de suite, avec les copies déjà en ligne.
4. Encoder et déposer chaque copie qui manque, puis publier de nouveau. L'original n'est jamais modifié. Si la place
   manque, les copies qui ne servent plus sont effacées d'abord.

Un seul envoi à la fois, en priorité basse. Il ne part pas si iRacing est ouvert, si une analyse tourne ou si le dossier
des données se déplace. En route, il s'arrête en une seconde ou deux, copie en cours comprise, dès qu'iRacing s'ouvre ou que
l'appli a besoin de ses fichiers : déplacer les données, tout supprimer, installer une mise à jour
(`one_send.stop_running`). Ce qui est en ligne y reste, la suite part plus tard.

### `publication.json`

Format `iretro.publication`, schéma [publication.schema.json](schemas/publication.schema.json) : `files` (chemin servi vers
`sha256`, `type`, `gzip`) et `clips` (noms des copies en ligne). Le nom d'une copie porte l'empreinte de ce qu'elle montre :
un extrait qui change a un autre nom, et l'ancienne copie est effacée une publication plus tard. Le VPS efface à part : la page
répond pendant ce temps.

## Sécurité

- Mot de passe gardé par scrypt, jetons par leur empreinte SHA-256 : `access.json` volé n'ouvre rien.
- 5 mauvais mots de passe par adresse en 15 minutes, 100 par heure en tout, comptés avant d'être vérifiés ; cookie `HttpOnly`, `Secure`,
  `SameSite=Strict`, valable 400 jours et repoussé à chaque visite.
- Une action n'est acceptée que de la page elle-même (origine et contenu JSON).
- Le stockage est privé : chaque adresse est signée pour un fichier et un geste. Sa clé ne quitte pas le VPS.
- Le service écoute sur 127.0.0.1 derrière HTTPS (Caddy), sous un utilisateur sans droits, et n'écrit que dans
  `/var/lib/iretro`. Il ne note ni adresses ni pages vues. Les moteurs de recherche sont tenus à l'écart (`noindex`).
- Le jeton du PC ne part qu'en HTTPS et ne suit aucune redirection.

## Vérifié, et ce qui reste à vérifier

`tests/test_remote_sync.py` envoie une vraie course (Oulton Park) à un faux VPS et un faux stockage qui contrôle les
signatures, puis relit tout comme un navigateur. `tests/visual/remote.spec.ts` couvre les écrans, téléphone compris.
La signature est comparée à l'exemple publié par AWS. L'installation a été essayée sur Ubuntu 24.04 avec un vrai Caddy.

Ne se vérifie qu'avec Quentin : le dépôt chez Backblaze, la lecture HEVC des courses entières sur son portable, et la
qualité des copies sur ses vraies vidéos (réglages dans `clips.py`).
