"""Lecture des fichiers de télémétrie d'iRacing (.ibt), sans iRacing.

Un .ibt est écrit par le simulateur quand l'enregistrement est activé (Alt+L,
ou automatiquement : `irsdkEnableDisk=1` dans app.ini), dans
Documents/iRacing/telemetry/. Il ne contient que **ma** voiture, mais avec
toutes ses voies à 60 Hz (accélérateur, frein, volant, rapport, vitesse...),
ce que le replay n'a pas.

Format (irsdk_defines.h du SDK iRacing, petit-boutiste) :

  0     en-tête (112 octets) : version, fréquence, emplacement et taille des
        informations de session (YAML), nombre de voies, emplacement de leurs
        descriptions, taille d'un enregistrement, emplacement des données ;
  112   sous-en-tête disque (32 octets) : date de début, nombre de tours et
        nombre d'enregistrements ;
  ...   descriptions des voies (144 octets chacune : type, position dans
        l'enregistrement, nombre de valeurs, nom, description, unité) ;
  ...   informations de session (YAML : circuit, voiture, pilotes, sessions) ;
  ...   les enregistrements, un tous les 1/60 s, tous de la même taille.

Ce module ne dépend que de la bibliothèque standard (PyYAML s'il est installé,
pour les informations de session) : il tourne sous Windows et Linux. Seule
porte d'entrée vers le format .ibt : s'il change, c'est le seul fichier à
adapter.
"""
from __future__ import annotations

import mmap
import re
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

TAMPON = struct.Struct("<2i8x")                  # varBuf : tickCount, bufOffset, pad[2]
SOUS_ENTETE = struct.Struct("<qddii")            # date (time_t), début, fin, tours, enregistrements
VOIE = struct.Struct("<3i?3x32s64s32s")          # type, offset, count, countAsTime, nom, description, unité
TAILLE_ENTETE = 112
POSITION_SOUS_ENTETE = 112

# type de voie -> code struct
TYPES = {0: "c", 1: "?", 2: "i", 3: "I", 4: "f", 5: "d"}


@dataclass(frozen=True)
class Voie:
    nom: str
    type: int
    position: int          # octet dans l'enregistrement
    nombre: int            # 1 pour une valeur simple, plus pour un tableau (CarIdx...)
    unite: str
    description: str


class FormatIbtInvalide(ValueError):
    pass


def _texte(b: bytes) -> str:
    return b.split(b"\0", 1)[0].decode("latin-1").strip()


class Ibt:
    """Un fichier .ibt ouvert en lecture.

        with Ibt(chemin) as f:
            f.session["WeekendInfo"]["TrackID"]
            t = f.voies(["SessionTime", "Throttle", "Brake"])     # {nom: [valeurs]}
    """

    def __init__(self, chemin: str | Path):
        self.chemin = Path(chemin)
        # projeté en mémoire plutôt que lu d'un bloc : un .ibt d'une longue course pèse des centaines de Mo
        self._fichier = open(self.chemin, "rb")
        try:
            self._data = mmap.mmap(self._fichier.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:          # fichier vide
            self._data = b""
        try:
            self._lire_entete()
        except struct.error as e:   # en-tête ou descriptions coupés (fichier tronqué, abîmé)
            self.fermer()
            raise FormatIbtInvalide(f"{self.chemin.name} : fichier abîmé ({e})") from e
        except BaseException:
            self.fermer()
            raise

    def _lire_entete(self) -> None:
        d = self._data
        if len(d) < TAILLE_ENTETE + SOUS_ENTETE.size:
            raise FormatIbtInvalide(f"{self.chemin.name} : fichier trop court pour un .ibt")
        (self.version, _statut, self.frequence_hz, _maj, self._yaml_taille, self._yaml_pos,
         nb_voies, pos_voies, _nb_tampons, self.taille_enregistrement) = struct.unpack_from("<10i", d, 0)
        _ticks, self._donnees_pos = TAMPON.unpack_from(d, 48)
        date, self.debut_s, self.fin_s, self.nb_tours, self.nb_enregistrements = SOUS_ENTETE.unpack_from(
            d, POSITION_SOUS_ENTETE)
        if self.version != 2 or not (0 < nb_voies < 10000) or self.taille_enregistrement <= 0:
            raise FormatIbtInvalide(f"{self.chemin.name} : en-tête .ibt inconnu (version {self.version})")
        try:
            self.date = datetime.fromtimestamp(date, tz=timezone.utc) if date > 0 else None
        except (OverflowError, OSError, ValueError):
            self.date = None
        # un fichier interrompu (plantage) peut annoncer plus d'enregistrements qu'il n'en contient
        dispo = max(0, (len(d) - self._donnees_pos) // self.taille_enregistrement)
        self.nb_enregistrements = min(self.nb_enregistrements, dispo) if self.nb_enregistrements > 0 else dispo
        self.descriptions: dict[str, Voie] = {}
        for k in range(nb_voies):
            typ, pos, nb, _temps, nom, desc, unite = VOIE.unpack_from(d, pos_voies + k * VOIE.size)
            if typ not in TYPES:
                raise FormatIbtInvalide(f"{self.chemin.name} : type de voie inconnu ({typ})")
            v = Voie(_texte(nom), typ, pos, nb, _texte(unite), _texte(desc))
            self.descriptions[v.nom] = v
        self._session: dict | None = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.fermer()

    def fermer(self) -> None:
        if isinstance(self._data, mmap.mmap):
            self._data.close()
        self._data = b""
        if self._fichier:
            self._fichier.close()
            self._fichier = None

    def __del__(self):
        try:
            self.fermer()
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------------- session

    @property
    def yaml(self) -> str:
        brut = self._data[self._yaml_pos:self._yaml_pos + self._yaml_taille]
        # UTF-8, avec parfois un nom coupé au milieu d'une lettre accentuée
        return brut.split(b"\0", 1)[0].decode("utf-8", "replace")

    @property
    def session(self) -> dict:
        """Informations de session (YAML d'iRacing) en dictionnaire."""
        if self._session is None:
            self._session = lire_yaml(self.yaml)
        return self._session

    # ---------------------------------------------------------------- voies

    def a(self, nom: str) -> bool:
        return nom in self.descriptions

    def voies(self, noms: list[str], debut: int = 0, fin: int | None = None) -> dict[str, list]:
        """Valeurs des voies demandées (celles qui existent), enregistrement
        par enregistrement. Un tableau (nombre > 1) donne une liste par
        enregistrement."""
        presentes = sorted((self.descriptions[n] for n in noms if n in self.descriptions), key=lambda v: v.position)
        fin = self.nb_enregistrements if fin is None else min(fin, self.nb_enregistrements)
        if not presentes or fin <= debut:
            return {v.nom: [] for v in presentes}
        # un seul format pour tout l'enregistrement : les octets inutiles sont sautés
        fmt, curseur = ["<"], 0
        for v in presentes:
            if v.position < curseur:
                raise FormatIbtInvalide(f"voies qui se chevauchent : {v.nom}")
            if v.position > curseur:
                fmt.append(f"{v.position - curseur}x")
            fmt.append(f"{v.nombre}{TYPES[v.type]}")
            curseur = v.position + v.nombre * struct.calcsize(TYPES[v.type])
        if self.taille_enregistrement > curseur:
            fmt.append(f"{self.taille_enregistrement - curseur}x")
        try:
            s = struct.Struct("".join(fmt))
        except struct.error as e:
            raise FormatIbtInvalide(f"{self.chemin.name} : description des voies incohérente ({e})") from e
        if s.size != self.taille_enregistrement:
            raise FormatIbtInvalide(f"{self.chemin.name} : voie hors de l'enregistrement")
        a = self._donnees_pos + debut * self.taille_enregistrement
        b = self._donnees_pos + fin * self.taille_enregistrement
        colonnes: dict[str, list] = {v.nom: [] for v in presentes}
        with memoryview(self._data) as tout, tout[a:b] as tranche:
            self._decouper(s.iter_unpack(tranche), presentes, colonnes)
        return colonnes

    @staticmethod
    def _decouper(lignes, presentes: list[Voie], colonnes: dict[str, list]) -> None:
        listes = [colonnes[v.nom] for v in presentes]
        if all(v.nombre == 1 for v in presentes):
            for ligne in lignes:
                for col, x in zip(listes, ligne):
                    col.append(x)
        else:
            for ligne in lignes:
                i = 0
                for v, col in zip(presentes, listes):
                    if v.nombre == 1:
                        col.append(ligne[i])
                    else:
                        col.append(list(ligne[i:i + v.nombre]))
                    i += v.nombre


# ---------------------------------------------------------------- YAML de session

def lire_yaml(texte: str) -> dict:
    """Le YAML de session d'iRacing en dictionnaire. PyYAML s'il est là (avec
    les corrections habituelles : noms d'équipe ou de pilote qui commencent par
    un caractère spécial) ; sinon, ou s'il échoue, les quelques champs utiles
    lus directement dans le texte."""
    try:
        import yaml
        Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
        # un caractère de contrôle dans le nom d'un pilote ferait tout refuser à PyYAML
        texte = re.sub("[^\t\n\r\x20-\x7e\x85\xa0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "\ufffd", texte)
        corrige = re.sub(r"^(\s*(?:\w+Name|AbbrevName|Initials|CarNumber|TeamName|CarScreenName\w*):) (.+)$",
                         lambda m: f"{m.group(1)} " + _quote(m.group(2)), texte, flags=re.M)
        doc = yaml.load(corrige, Loader=Loader)
        if isinstance(doc, dict):
            return doc
    except Exception:  # noqa: BLE001 - PyYAML absent ou YAML illisible : lecture minimale
        pass
    return _yaml_minimal(texte)


def _quote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v
    return "'" + v.replace("'", "''") + "'"


def _yaml_minimal(texte: str) -> dict:
    def champ(nom, bloc=texte, conv=str):
        m = re.search(rf"^\s*{nom}: *(.*?)\s*$", bloc, flags=re.M)
        if not m:
            return None
        try:
            return conv(m.group(1))
        except ValueError:
            return m.group(1)
    wk = {k: champ(k, conv=int) for k in ("SessionID", "SubSessionID", "TrackID", "SeriesID", "SeasonID")}
    wk.update({k: champ(k) for k in ("TrackName", "TrackDisplayName", "TrackConfigName", "TrackLength")})
    sessions = []
    for m in re.finditer(r"SessionNum: *(\d+)(.*?)(?=SessionNum:|\Z)", texte, flags=re.S):
        sessions.append({"SessionNum": int(m.group(1)), "SessionType": champ("SessionType", m.group(2))})
    drv = {"DriverCarIdx": champ("DriverCarIdx", conv=int)}
    return {"WeekendInfo": wk, "SessionInfo": {"Sessions": sessions}, "DriverInfo": drv}
