"""La base de connaissances (docs/connaissances/) décrit le sim racing, pas l'appli.

Ce qui parle de l'appli, du code ou d'un seuil va dans docs/connaissances-appliquees.md.
Le second contrôle suit les liens internes : page et titre doivent exister.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
BASE = DOCS / "connaissances"
PAGES = sorted(BASE.glob("*.md"))
LINKED = [*PAGES, DOCS / "connaissances-appliquees.md"]

APP_WORDS = re.compile(
    r"l['’]appli\b|\biretro\b|\w\.py\b|\w\.jsonl?\b|\[projet\]|ce dépôt|\.ibt\b"
    r"|CarIdx|claude\.ai|Quentin|docs/format-|\.\./",
    re.IGNORECASE,
)


def without_urls(text: str) -> str:
    return re.sub(r"https?://[^\s)]+", "", text)


def slug(title: str) -> str:
    """Ancre que GitHub donne à un titre."""
    title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title).replace("`", "").replace("*", "")
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


def anchors(page: Path) -> set[str]:
    return {slug(t) for t in re.findall(r"^#{1,6} (.+)$", page.read_text(encoding="utf-8"), re.MULTILINE)}


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_la_base_ne_parle_pas_de_l_appli(page):
    found = [
        f"{n}: {m.group(0)}"
        for n, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1)
        for m in APP_WORDS.finditer(without_urls(line))
    ]
    assert not found, f"{page.name} : à déplacer dans docs/connaissances-appliquees.md : {found}"


@pytest.mark.parametrize("page", LINKED, ids=lambda p: p.name)
def test_les_liens_internes_existent(page):
    broken = []
    for target in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
        if target.startswith("http"):
            continue
        file, _, anchor = target.partition("#")
        dest = (page.parent / file) if file else page
        if not dest.exists() or (anchor and anchor not in anchors(dest)):
            broken.append(target)
    assert not broken, f"{page.name} : {broken}"


def test_chaque_page_est_dans_l_index():
    index = (BASE / "README.md").read_text(encoding="utf-8")
    assert [p.name for p in PAGES if p.name != "README.md" and f"]({p.name})" not in index] == []
