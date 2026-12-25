"""Accès à distance (V2) : mes courses sur une page web privée.

Deux côtés, reliés par HTTPS (contrat : docs/acces-distance.md) :

- **le PC** prépare ce que montre la page et l'envoie : `publication` (les réponses du serveur local,
  l'interface, les images), `sync` (l'envoi, et le retour des étoiles) ;
- **le VPS** range et sert : `server` (la page, les données, les images), `store` (ce que le PC a envoyé, les
  étoiles posées à distance), `access` (mot de passe, appareils), `admin` (installation).

Les vidéos restent sur le PC, allumé à la demande (décision de Quentin du 25/12) : rien n'est stocké ailleurs, rien
n'est à payer. Aucune règle métier côté VPS : il sert les vues déjà calculées par le PC. Tout est éteint tant que la
section [distance] de config.toml est vide. Bibliothèque standard seulement.
"""
