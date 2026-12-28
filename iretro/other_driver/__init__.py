"""Lire le pilotage d'un autre pilote dans le replay : où il freine, garde du frein en tournant (trail braking), reprend
l'accélérateur, et par où il passe. Un replay n'en montre ni les pédales, ni la vitesse, ni la place en largeur.

Tout s'apprend sur mes propres enregistrements (.ibt), avec la même voiture et sur le même circuit :

    model = learn([from_ibt(path) for path in my_recordings])
    other = seen(frame, t, lap_pct, steering_deg, gear, track_surface, lap, model.track.length_m)     # une autre voiture
    drive = read(model, other)
    if drive.familiar:                          # sinon ce n'est pas la même voiture, ou elle est abîmée
        marks = usual_marks(drive_channels(other, drive), corners, model.track.length_m)

  recording.py    une voiture image par image : vue par le replay, ou enregistrée par moi
  track.py        le repère de la piste, tiré de mes tours
  smoother.py     la trajectoire, d'après l'avancement et le volant
  regression.py   la régression apprise
  pedals.py       apprendre une voiture, puis lire ses pédales
  marks.py        ses gestes habituels par virage, dans les mots et les repères de ma télémétrie

Ce que la lecture vaut, mesuré sur des séances jamais regardées : docs/connaissances-appliquees.md, « Lire un autre pilote
dans le replay ». Rien ne l'affiche dans l'appli : la chaîne de capture ne relève pas encore les autres voitures 60 fois par
seconde (la trace d'une course ne les voit que 4 fois par seconde). Demande numpy ; ni iRacing, ni Windows.
"""
from __future__ import annotations

from .marks import drive_channels, my_channels, usual_line, usual_marks
from .pedals import Drive, Model, learn, read
from .recording import Recording, Seen, from_ibt, seen
from .track import NotEnoughLaps

__all__ = ["Drive", "Model", "NotEnoughLaps", "Recording", "Seen", "drive_channels", "from_ibt", "learn", "my_channels",
           "read", "seen", "usual_line", "usual_marks"]
