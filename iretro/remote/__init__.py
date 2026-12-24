"""Accès à distance (V2) : mes courses sur une page web privée, PC éteint.

Deux côtés, reliés par HTTPS (contrat : docs/acces-distance.md) :

- **le PC** prépare ce que montre la page et l'envoie : `publication` (les réponses du serveur local,
  l'interface, les images), `clips` (la copie légère de Mes moments), `sync` (l'envoi, et le retour des étoiles) ;
- **le VPS** range et sert : `server` (la page, les données, les vidéos), `store` (ce que le PC a envoyé, les
  étoiles posées à distance), `access` (mot de passe, appareils), `s3` (le stockage en ligne), `admin` (installation).

Aucune règle métier côté VPS : il sert les vues déjà calculées par le PC. Tout est éteint tant que la
section [distance] de config.toml est vide. Bibliothèque standard seulement.
"""
