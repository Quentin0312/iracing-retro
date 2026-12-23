"""Ce que le lot écrit : une ligne horodatée, à l'écran et dans son journal du soir."""
from __future__ import annotations

import time


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Double:
    """Écrit à la fois dans le journal et à l'écran.
    Le journal passe d'abord, et l'écran ne peut pas l'arrêter : un caractère qu'il refuse ou une
    console fermée coupait le journal pendant toute la capture (23/12)."""

    def __init__(self, journal, ecran):
        self.journal, self.ecran = journal, ecran

    def write(self, s):
        self.journal.write(s)
        try:
            self.ecran.write(s)
        except (OSError, ValueError):     # UnicodeEncodeError est une ValueError
            pass

    def flush(self):
        self.journal.flush()
        try:
            self.ecran.flush()
        except (OSError, ValueError):
            pass
