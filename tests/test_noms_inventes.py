"""Le dépôt est public : aucun vrai pilote dans les données de test, les exemples ni les commentaires.

Le contrôle part des noms inventés (liste ci-dessous), jamais des vrais, qu'on ne publie pas :
tout autre nom de pilote fait échouer le test. Si c'est ton cas :
- le nom vient d'une vraie course : l'anonymiser, avec un nom de la liste si possible ;
- il est inventé : l'ajouter à INVENTED ;
- ce n'est pas un nom de pilote (circuit, voiture) : l'ajouter à NOT_DRIVERS.
Les captures des tests visuels sont dessinées à partir de ces mêmes données : elles suivent.
"""
from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

INVENTED = {
    # Course d'Oulton Park (tests/donnees) et page « Une course »
    "Andrés Ruiz Navarro", "Carlos Vidal", "Gonçalo Ferreira Costa", "Hugo Lemaire", "Jan Vermeulenberg",
    "Luka Novak", "Mark Dawson", "Max Durand", "Pablo Moreno", "Pieter Smit", "Søren Holm", "Tom Walker",
    # Page « La semaine »
    "Anna Keller", "Bruno Salinas", "Emil Lindgren", "Felix Brandt", "Guillaume Renaud", "Ivan Petrovic",
    "Javier Molina", "Karim Nasser", "Ken Tao", "Lee Junseo", "Lorenzo Fabbricini", "Louis Garnier",
    "Marco Bellandini", "Mateo Ferrero", "Matteo Conti", "Min Jae Park", "Oliver Banks",
    "Paulo Eduardo Barros Teixeira", "Pavel Orlenko", "Peter Harding", "Rafael Ortega", "Ryan Cole",
    "Simon Fowler", "Stefan Krause", "Tiago Mendes", "Tomáš Dvořák", "Wenhao Liang", "Willem Van Dorp",
    # Courses synthétiques et documentation
    "Alice Martin", "Bruno Petit", "Carla Rossi", "Emma Durand", "Félix Roy", "Hugo Blanc", "Inès Faure",
    "Jules Noir", "Léo Leader", "Rémi Gros",
}
NOT_DRIVERS = {"Oulton Park", "Oulton Park Circuit", "Ray Formula", "BMW M4 GT3", "Pace Car", "Far Chase", "Rear Chase",
               "Program Files", "Old Hall", "Shell Oils", "Island Bend", "Deer Leap", "Red Bull Ring", "Grand Prix",
               "Toyota GR86", "Sports Car"}

DATA = [*sorted((ROOT / "app/tests/visual/fixtures").glob("*.json")),
        *sorted((ROOT / "tests/donnees").rglob("*.json")),
        *sorted((ROOT / "tests/donnees").rglob("*.jsonl.gz"))]
TEXTS = [p for folder in ("iretro", "tests", "docs", "app/src", "app/tests", "app/electron")
         for p in sorted((ROOT / folder).rglob("*"))
         if p.suffix in {".py", ".ts", ".tsx", ".md"} and p != Path(__file__).resolve()]

NAME_KEYS = {"UserName", "TeamName", "adversaire", "opponent", "ahead", "behind", "pilote", "meilleur_semaine_pilote"}
ID_KEYS = {"UserID", "cust_id"}
INVENTED_IDS = range(900_001, 901_000)
SMALLEST_REAL_ID = 10_000   # en dessous : numéro de course synthétique

WORD = r"[^\W\d_](?:[\w.-]|['’](?=\w))*"
FULL_NAME = re.compile(rf"{WORD}(?: {WORD})+")
# Dans le code et la documentation, un nom de pilote suit une clé (« opponent: 'A B' ») ou un mot du
# vocabulaire (« Bataille avec A B »).
CONTEXT = re.compile(
    r"(?:\b(?:adversaire|opponent|ahead|behind|pilote|driver|UserName|TeamName|name|nom)[\"']?\s*(?:===?|[:=])\s*[\"'`]"
    r"|\b(?:Car|Pilote)\([\"']"
    r"|\b(?:avec|contre|dépasse|derrière|devant|incident de|dépassement de|Attaque sur|Défense sur)\s)"
    rf"(?P<name>{WORD}(?: {WORD})+)")
CODE_ID = re.compile(r"\b(?:UserID|cust_id)[\"']?\s*[:=]\s*(\d{4,})")


def capitalized(text: str) -> str:
    """Les mots à majuscule du début (« Bruno Petit et moi » : « Bruno Petit »)."""
    words = []
    for word in text.split(" "):
        if not word[0].isupper():
            break
        words.append(word)
    return " ".join(words)


def is_invented(name: str) -> bool:
    name = name.rstrip(".-")
    return name in NOT_DRIVERS or re.sub(r"\d+$", "", name) in INVENTED   # iRacing numérote les homonymes


def strings_of(node, key: str = ""):
    """(clé, valeur) de toutes les valeurs d'un document JSON."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from strings_of(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from strings_of(v, key)
    else:
        yield key, node


def names_in_data(doc, sentences: bool = True) -> set[str]:
    """Noms et identifiants de pilotes d'un document qui ne sont pas inventés.

    `sentences=False` pour une trace : ses autres textes sont des réglages d'iRacing, pas des phrases.
    """
    found = set()
    for key, value in strings_of(doc):
        if key in ID_KEYS and isinstance(value, int) and value >= SMALLEST_REAL_ID and value not in INVENTED_IDS:
            found.add(f"{key} {value}")
        if not isinstance(value, str):
            continue
        if key in NAME_KEYS and value and not value.isdigit() and not is_invented(value):   # chiffres : n° de voiture
            found.add(value)
        if key == "AbbrevName" and value and not any(name.endswith(value) for name in INVENTED):
            found.add(value)
        if not sentences:
            continue
        for match in FULL_NAME.finditer(value):
            words = match.group().split(" ")
            for i, word in enumerate(words):   # « Attaque sur Bruno Petit » : on part de chaque majuscule
                if word[0].isupper() and (i == 0 or not words[i - 1][0].isupper()):
                    name = capitalized(" ".join(words[i:]))
                    if " " in name and not is_invented(name):
                        found.add(name)
    return found


def names_in_text(text: str) -> set[str]:
    names = {capitalized(m["name"]) for m in CONTEXT.finditer(text)}
    found = {n for n in names if " " in n and not is_invented(n)}
    return found | {f"identifiant {i}" for i in CODE_ID.findall(text)
                    if int(i) >= SMALLEST_REAL_ID and int(i) not in INVENTED_IDS}


def documents(path: Path):
    if path.suffix != ".gz":
        return [json.loads(path.read_text(encoding="utf-8"))]
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        docs = [json.loads(line) for line in lines if '"UserName"' in line or '"player"' in line]
    return [{**doc, "UserName": doc.get("player", {}).get("name", "")} for doc in docs]


@pytest.mark.parametrize("path", DATA, ids=lambda p: p.name)
def test_test_data_only_has_invented_drivers(path):
    docs = documents(path)
    assert docs
    found = set().union(*(names_in_data(doc, sentences=path.suffix != ".gz") for doc in docs))
    assert found == set(), "nom non inventé : voir l'en-tête de ce fichier"


def test_code_and_docs_only_have_invented_drivers():
    found = {str(p.relative_to(ROOT)): names for p in TEXTS if (names := names_in_text(p.read_text(encoding="utf-8")))}
    assert found == {}, "nom non inventé : voir l'en-tête de ce fichier"


def test_the_check_sees_an_unknown_driver():
    unknown = "Zoé Inconnue"
    assert names_in_data({"adversaire": unknown + "3"}) == {unknown + "3"}
    assert names_in_data({"adversaire": "zoé"}) == {"zoé"}
    assert names_in_data({"texte": f"Attaque sur {unknown} (n°3), tour 6"}) == {unknown}
    assert names_in_data({"cust_id": 123456}) == {"cust_id 123456"}
    assert names_in_text(f"// « Bataille avec {unknown}, tour 6 »") == {unknown}
    assert names_in_text(f"moment({{ opponent: '{unknown}' }})") == {unknown}
    assert names_in_data({"adversaire": "Mark Dawson3"}) == set()
