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

## Mise en route (10 minutes, une fois)

1. **VPS** (Debian 12, Ubuntu 24.04 ou plus récent) : si on a un nom de domaine, le faire pointer vers le VPS. Puis

   ```
   curl -fsSL https://raw.githubusercontent.com/Quentin0312/iracing-retro/main/installer/vps/install.sh -o install.sh
   sudo bash install.sh retro.exemple.fr      # sans nom : une adresse faite avec l'IP du VPS
   ```

   Il demande le mot de passe de la page (10 caractères au moins) et montre le jeton du PC. Un serveur web déjà en place sur le port 443 n'est pas touché : le bloc nginx à lui ajouter s'affiche.
2. **PC** : `python -m iretro.remote.sync --regler https://retro.exemple.fr`, coller le jeton, puis
   `python -m iretro.remote.sync` pour le premier envoi. La même commande règle l'allumage à distance (`[reveil]`),
   qui ne tourne que si on l'installe ensuite (`docs/allumage-a-distance.md`).

Ensuite tout est automatique : à la fin de chaque analyse de nuit, et dès qu'une course ou une étoile change quand
l'appli est ouverte. Journal : `iRacingRetro/logs/distance.log`.

### Sur le VPS, après

| Besoin | Commande |
| --- | --- |
| Mettre à jour | relancer `sudo bash install.sh` |
| Appareils connectés, en retirer un (téléphone perdu) | `sudo iretro-web appareils`, `sudo iretro-web retirer <id>` |
| Changer le mot de passe (déconnecte tous les navigateurs) | `sudo iretro-web mot-de-passe` |
| Nouveau jeton (l'ancien ne vaut plus rien) | `sudo iretro-web jeton pc`, ou `relay` pour l'ESP32 |
| Changer de nom de domaine | relancer `sudo bash install.sh <nom>`, puis l'étape 2 sur le PC |

Rien n'est à sauvegarder sur le VPS : s'il est perdu, on réinstalle et le PC renvoie tout. Seules les étoiles posées
à distance et pas encore reprises par le PC seraient perdues.

## Les briques

| Module | Rôle | Où il tourne |
| --- | --- | --- |
| `remote/publication.py` | Prépare ce qui est publié : les réponses de `docs/api.md`, calculées par les mêmes vues que l'appli, et une image de 640 px par course et par moment | PC |
| `remote/sync.py`, `one_send.py` | L'envoi, quand il part, et l'arrêter quand ses fichiers doivent être libres | PC |
| `remote/server.py` | La page : connexion, réponses publiées, aiguillage des vidéos | VPS |
| `remote/store.py` | Ce que le VPS garde, une publication à la fois ; les étoiles en attente | VPS |
| `remote/access.py` | Mot de passe, appareils, jetons, frein aux essais | VPS |
| `remote/admin.py`, `installer/vps/` | Installation et gestion | VPS |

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
| `GET /media/posters/…` | L'image |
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

- Mot de passe gardé par scrypt, jetons par leur empreinte SHA-256 : `access.json` volé n'ouvre rien.
- 5 mauvais mots de passe par adresse en 15 minutes, 100 par heure en tout, comptés avant d'être vérifiés ; cookie `HttpOnly`, `Secure`,
  `SameSite=Strict`, valable 400 jours et repoussé à chaque visite.
- Une action n'est acceptée que de la page elle-même (origine et contenu JSON).
- Le service écoute sur 127.0.0.1 derrière HTTPS (Caddy), sous un utilisateur sans droits, et n'écrit que dans
  `/var/lib/iretro`. Il ne note ni adresses ni pages vues. Les moteurs de recherche sont tenus à l'écart (`noindex`).
- Le jeton du PC ne part qu'en HTTPS et ne suit aucune redirection.

## Vérifié, et ce qui reste à vérifier

`tests/test_remote_sync.py` envoie une vraie course (Oulton Park) à un faux VPS, puis relit tout comme un navigateur.
`tests/visual/remote.spec.ts` couvre les écrans, téléphone compris. L'installation a été essayée sur Ubuntu 24.04 avec
un vrai Caddy.

Ne se vérifie qu'avec Quentin : la lecture des vidéos de son PC (HEVC, 15 Mb/s) sur son téléphone et son portable.
