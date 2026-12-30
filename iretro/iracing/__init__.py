"""Brique iRacing : tout ce qui touche au jeu (son dossier de vidéos, et plus tard ses dossiers, ses
ini, ses processus et le SDK, voir l'audit du 19/12/2026). Les briques portables (détection, analyse,
montage, données) ne l'importent pas.

- `car_recorder` : toutes les voitures relevées 60 fois par seconde pendant un filmage.
- `videos` : les fichiers que la capture native d'iRacing dépose dans son dossier de vidéos.
- `running` : le simulateur est-il ouvert, sans lancer de programme ; la ligne de commande d'un programme.
- `app_ui` : l'application iRacing lue et actionnée sans souris.
- `display_mode` : le jeu ouvert à l'écran le temps du filmage, jamais dans le casque VR.
- `mode_selector` : le menu et la fenêtre de l'application où il se choisit.
"""
