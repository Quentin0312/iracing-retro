# Allumage du PC à distance (V2)

Voir ses vidéos hors de chez soi, courses entières et Mes moments : la page web demande au VPS d'allumer le PC
fixe, lit la vidéo d'origine depuis le PC, et le PC s'éteint quand plus personne ne regarde. Décidé par Quentin :
Wake on LAN envoyé par un ESP32 (M5Stack Atom Lite) resté branché chez lui (23/12) ; aucune vidéo stockée en
ligne (25/12).

**Rien ne tourne sans réglage** : pas d'adresse ni de jeton dans `[reveil]` de config.toml, pas de tâche
Windows. L'appli ne charge jamais ce code (`tests/test_architecture.py`).

## Vue d'ensemble

La box 5G ne laisse entrer aucune connexion. L'ESP32 et le PC appellent donc eux-mêmes le VPS, en HTTPS sur le
port 443, et attendent sa réponse (attente longue).

```
page web ── /api/pc/*, /media/ ──> VPS (iretro/remote_pc/hub.py)
                                    ▲           ▲
                 GET /device/wake   │           │  GET /device/pc/next, POST /device/pc/answer
                                  ESP32        PC (iretro/remote_pc/agent.py)
                                    └─ paquet Wake on LAN ─> carte réseau du PC
```

| Brique | Rôle |
|---|---|
| `iretro/remote_pc/hub.py` | Sur le VPS : `WakeHub`, monté dans le serveur de la page web. Bibliothèque standard seule, n'écrit rien sur le disque |
| `iretro/remote_pc/agent.py` | Sur le PC : envoie les morceaux de vidéo demandés, décide de l'extinction. N'écoute sur aucun port |
| `iretro/remote_pc/power.py` | Session Windows ouverte ?, analyse en cours ?, arrêt (tenir le PC éveillé : `iretro/awake.py`) |
| `iretro/remote_pc/boot.py` | Tâche du Planificateur qui lance l'agent au démarrage, sans ouvrir la session |
| `firmware/atom-wake/` | Programme de l'ESP32 ; `wake_core.h` (sa logique) est aussi compilé pour les tests ; `configure.py` le règle par USB |

Pourquoi pas un tunnel SSH ou un VPN : il faudrait un compte et une clé sur le VPS, ou un pilote réseau sur le
PC. Ici, un seul port et les mêmes jetons partout. Et le tunnel exposerait un serveur entier, alors que le VPS
ne peut demander au PC qu'un morceau de vidéo.

## Adresses

Pour la page, derrière la connexion par appareil du serveur web :

| Adresse | Réponse |
|---|---|
| `GET /api/pc` | `{"state", "since", "relay_online", "eta_s"}` |
| `POST /api/pc/wake` | Demande le réveil, rend le nouvel état. Sans effet si le PC est là ou en route |
| `POST /api/pc/watching` | Quelqu'un regarde : à envoyer toutes les 60 s tant qu'un lecteur est ouvert, même en pause |
| `WakeHub.media(request, chemin)` | La vidéo, `GET` ou `HEAD`, `Range` compris ; 503 si le PC ne répond pas |

`state` : `off`, `waking` (réveil demandé), `on`, `stopping` (le PC vient de dire au revoir), `failed` (muet
5 minutes après la demande). `eta_s` : secondes restantes d'après le dernier démarrage mesuré, ou `null`.

Pour les appareils, avec `Authorization: Bearer <jeton>`, un jeton par appareil et par rôle (`relay`, `pc`) :

| Adresse | Réponse |
|---|---|
| `GET /device/wake?wait=50` (`relay`) | `wake` : envoyer le paquet ; `wait` : rien, redemander. L'ordre est redonné toutes les 15 s tant que le PC ne répond pas |
| `GET /device/pc/next?wait=25` (`pc`) | `{"woken", "idle_s", "job"}` ; `job` : `{"id", "path", "start", "length"}`, un morceau de 4 Mo au plus |
| `POST /device/pc/answer` (`pc`) | Les octets, avec `X-Job`, `X-Status` (200 ou 404), `X-Size` (taille de la vidéo), `X-Type`. 410 si le lecteur est parti |
| `POST /device/pc/bye?idle=900` (`pc`) | Le PC s'éteint, faute de spectateur depuis `idle` secondes ; 409 si quelqu'un est revenu entre-temps : il reste allumé |

Le proxy devant le serveur doit accepter 75 s sans réponse et ne rien mettre en tampon sur `/device/` et
`/media/`.

## Extinction

Désactivée par défaut (`[reveil] extinction`). Le PC ne s'éteint que si **tout** est vrai :

- le VPS l'a réveillé, et il s'était allumé depuis moins de 15 minutes quand l'agent l'a appris ;
- plus personne ne regarde depuis `delai_extinction_min` (15 minutes) ;
- aucune session Windows n'est ouverte, même verrouillée ;
- aucune analyse ne tourne (verrou du lot).

Au moindre doute, il reste allumé. L'arrêt est complet (`shutdown /s`), sans démarrage rapide. Réveillé d'une
simple veille, il n'est jamais éteint : l'agent le tient éveillé tant que quelqu'un regarde, puis Windows le
rendort selon ses propres réglages.

## Mise en place

Chaque étape qui touche le PC, le BIOS ou le VPS se fait avec Quentin.

1. **Essai avant achat** : BIOS, démarrage rapide, réveil depuis son téléphone.
2. **Atom Lite** : télécharger `atom-wake.bin` (artefact du workflow « Atom »), brancher l'Atom en USB, lancer
   `python firmware/atom-wake/configure.py --port COM5 --bin atom-wake.bin --url https://…`. Il ne connaît que
   le Wi-Fi 2,4 GHz. Son bouton envoie le paquet sans passer par le VPS : premier essai à faire.
3. **PC** : `[reveil] adresse` et `jeton` sont déjà remplis si le PC est relié à la page web
   (`docs/acces-distance.md`) ; sinon les remplir. Puis, dans une invite de commandes administrateur,
   `python -m iretro.remote_pc.boot installer`. Journal : `iRacingRetro/logs/reveil.log`.

Voyant de l'Atom : violet, à régler ; rouge, pas de Wi-Fi ; orange, VPS injoignable ou jeton refusé ; vert
faible, prêt ; bleu, paquet envoyé.

## Vérifié, et ce qui reste à vérifier

`tests/test_remote_pc.py` joue la chaîne entière sur une machine : le programme de l'ESP32 compilé pour Linux,
le hub, un faux PC qui « démarre » en recevant le vrai paquet, la vidéo comparée octet par octet, l'extinction,
puis un second réveil. Le programme de l'Atom est compilé par la CI, jamais encore exécuté sur un vrai Atom.

La CI Windows crée la vraie tâche, la lance sans session, lit une vidéo à travers elle, vérifie son droit
d'éteindre le PC, puis l'arrête et la supprime depuis un compte sans droits d'administrateur
(`test_vraie_tache_windows`).

**Mises à jour de l'appli.** L'agent utilise le Python installé. L'installateur arrête la tâche avant de remplacer
les fichiers et la relance après ; la désinstallation la supprime (`app/installer.nsh`).

**Changement de réglages.** L'agent relit `[reveil]` pendant qu'il tourne : un nouveau jeton ou une nouvelle adresse
comptent tout de suite. Un PC délié (`python -m iretro.remote.sync --delier`) ne répond plus ; relié de nouveau, il relance
la tâche.

Ne se vérifie que chez Quentin :

- le réveil PC éteint (carte mère) et le passage du paquet du Wi-Fi vers le câble par la box ;
- le départ de la tâche à un vrai allumage, avant toute session, et l'extinction elle-même ;
- le débit réel à travers le VPS (la connexion envoie environ 75 Mbit/s, une vidéo en demande 15).
