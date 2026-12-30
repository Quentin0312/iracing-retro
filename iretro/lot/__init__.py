"""Lot du soir : traite tous les nouveaux replays sans personne devant le PC.

Pour chaque nouveau replay (du plus ancien au plus récent) :
  1. archive    copie du .rpy dans iRacingRetro/replays/ (l'original n'est jamais
                touché), avec courses/<replay>/replay.json (taille, empreinte) ;
  2. retro      la chaîne habituelle, `python -m iretro.retro --reprendre --sans-montage`
                (ouverture, lecture, moments forts) ;
  3. course     la course entière filmée une seule fois avec le plan de caméras de toute
                la course, dans le même passage du simulateur : les
                moments y sont découpés (prise unique, décision du 20/12).
                La vidéo montée des moments n'est plus faite la nuit, mais à la demande
                (décision de Quentin du 20/12) : `python -m iretro.plan_montage
                courses/<course>/moments.json courses/<course>/clips --monter` ;
  4. compression la vidéo de la course entière recompressée en HEVC sur la carte
                graphique, environ 10 fois plus légère (`python -m iretro.compression`) ;
                la copie vérifiée remplace l'originale (--garder-original pour la garder) ;
  5. extraction les données de la course pour l'appli (`python -m iretro.course_data`),
                sans le simulateur ;
  6. analyse    l'analyse de performance (`python -m iretro.perf`) : virages, tour
                théorique, comparaison aux autres. Son échec n'empêche pas la course
                d'être « faite » : elle est refaite au lot suivant. Juste après, `comparaison` :
                moi face à un pilote plus rapide de la course (`python -m iretro.reference`) ;
  7. telemetrie la télémétrie de ma voiture (.ibt) rattachée à la course et découpée
                par virage (`python -m iretro.telemetrie`) : freinage, vitesse mini,
                remise des gaz, meilleur passage contre pire. Sautée (« ignoree »)
                s'il n'y a pas de .ibt pour cette course ; son échec n'empêche pas
                non plus la course d'être « faite ». Juste après, `tour` : mon meilleur
                tour dessiné sur la carte (`python -m iretro.driven_lap`) ;
  8. evenements les événements de ma course (`python -m iretro.events`, events.json), une
                fois par course, après l'extraction, l'analyse et la télémétrie qui les
                précisent. Son échec n'empêche pas la course d'être « faite » : seule cette
                étape est refaite au lot suivant.
Puis, en option, le PC s'éteint (avec 5 minutes pour annuler : `shutdown /a`),
seulement si le lot a eu des replays à traiter.

Quels replays : ceux du dossier des replays d'iRacing modifiés depuis le début du
dernier lot (le premier soir : depuis minuit), plus ceux qui ont échoué les soirs
précédents. Chaque course est lancée dans un processus à part : si elle échoue ou
dépasse le temps limite, iRacing est refermé et le lot passe à la suivante. Une
course ratée est retentée les soirs suivants (3 essais), en reprenant là où elle
s'était arrêtée. Aucune vidéo n'est jamais supprimée.

Si le simulateur est ouvert au lancement (course en cours), le lot attend qu'il
soit fermé (2 h au plus), sans jamais le fermer.

Une étape qui ne donne plus signe de vie (rien au journal, aucun fichier de la course ni du
dossier vidéo d'iRacing modifié depuis `[lot] silence_max_min`) est arrêtée net, la cause au
journal ; la capture est alors retentée une fois. Un lot mort en route (processus tué, PC coupé)
laisse son replay « en cours » : le lot suivant le voit, referme le simulateur s'il lit un replay,
remet écran et son, jette la vidéo et le son partiels et reprend la course.

Tout est noté dans iRacingRetro/lot/ : etat.json (où en est chaque replay, format
`iretro.batch-state`) et journal/<date>.log (ce qui s'est passé). L'état, le verrou et la demande
d'arrêt se lisent par `iretro.batch_state`, l'interface publique du lot : le serveur et la page
Analyses n'importent jamais ce module.

Usage :
  python -m iretro.lot                       traiter les nouveaux replays
  python -m iretro.lot --eteindre            ... puis éteindre le PC
  python -m iretro.lot --simulation          dire ce qui serait fait, sans rien faire
  python -m iretro.lot --replay "nom.rpy"    un replay précis (même déjà fait : reprise)
  python -m iretro.lot --replay "nom.rpy" --sans-rattrapage
                                             ... et rien d'autre : sans l'option, tout lot remet à jour
                                             à la fin les données périmées des autres courses
  python -m iretro.lot --depuis 2026-12-18   les replays depuis cette date
  python -m iretro.lot --etat                où en est chaque replay
  python -m iretro.lot --detache [options]   le lancer à part, sans fenêtre : il survit au terminal
                                             ou à la session qui le lance (toujours ainsi depuis
                                             une session de Claude sur le PC)
  python -m iretro.lot --replay "nom.rpy" --essai
                                             essai court : quelques clips seulement et
                                             2 minutes de course entière, sans toucher à l'état
                                             (refusé si la course est déjà analysée : il l'abîmerait)
Le déclenchement chaque soir se règle avec `python -m iretro.planification`.
"""
# Ce paquet, un module par sujet : `main` (options, choix des courses), `batch` (le déroulé d'un lot),
# `race` (une course, de l'archive aux événements), `steps` (les étapes et leurs commandes), `process`
# (lancer, surveiller, arrêter une étape), `recovery` (remise en ordre après un arrêt net), `progress`
# (etat.json), `archive`, `stop` (bouton Arrêter), `pc`, `paths`, `journal`.
# Rien n'est importé ici : `__main__` doit finir un déplacement des données avant de lire les dossiers.
