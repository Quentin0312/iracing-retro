"""Prépare l'Atom Lite branché en USB sur le PC de Quentin : programme, puis réglages.

    pip install esptool
    python firmware/atom-wake/configure.py --port COM5 --bin atom-wake.bin --url https://… [--mac AA:BB:…]

`--bin` : le programme construit par la CI (artefact « atom-wake » du workflow Atom) ; sans lui, seuls les
réglages changent. Le mot de passe du Wi-Fi et le jeton sont demandés sans s'afficher, et ne vont que dans
l'Atom. Sans `--mac`, c'est l'adresse de la carte réseau filaire de ce PC.
"""
from __future__ import annotations

import argparse
import getpass
import subprocess
import sys
import time

BAUD = 115200
WIRED_MAC = ("(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and $_.MediaType -eq '802.3' } "
             "| Select-Object -ExpandProperty MacAddress)")


def one_mac(text: str) -> str:
    """L'adresse rendue par PowerShell, s'il n'y a qu'une carte filaire branchée."""
    found = text.split()
    if len(found) != 1:
        raise SystemExit(f"{len(found)} carte(s) filaire(s) branchée(s) : donner la bonne adresse avec --mac.")
    return found[0]


def wired_mac() -> str:
    if sys.platform != "win32":
        raise SystemExit("Donner l'adresse de la carte réseau du PC avec --mac.")
    return one_mac(subprocess.run(["powershell", "-NoProfile", "-Command", WIRED_MAC], capture_output=True, text=True).stdout)


def exchange(port, line: str, wait_s: float = 5.0) -> str:
    """Envoie une ligne et rend « ok » ou « refuse » (l'Atom écrit aussi des messages de démarrage)."""
    port.write((line + "\n").encode("utf-8"))
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        answer = port.readline().decode("utf-8", "replace").strip()
        if answer in ("ok", "refuse"):
            return answer
    return "sans réponse"


def send_settings(port, settings: dict[str, str]) -> None:
    for name, value in settings.items():
        if "\n" in value or "\r" in value:
            raise SystemExit(f"{name} : une seule ligne est attendue.")
        answer = exchange(port, f"set {name} {value}")
        if answer != "ok":
            raise SystemExit(f"{name} : {answer}.")
    if exchange(port, "save") != "ok":
        raise SystemExit("Réglages pas enregistrés.")


def main() -> int:
    p = argparse.ArgumentParser(description="Programme et règle l'Atom Lite branché en USB.")
    p.add_argument("--port", required=True, help="port série, COM5 par exemple")
    p.add_argument("--bin", help="programme à écrire dans l'Atom")
    p.add_argument("--ssid", help="nom du Wi-Fi 2,4 GHz (demandé sinon)")
    p.add_argument("--url", required=True, help="adresse https:// du VPS")
    p.add_argument("--mac", help="carte réseau du PC à allumer")
    a = p.parse_args()
    if not a.url.startswith("https://"):
        raise SystemExit("--url : une adresse https:// est attendue.")
    settings = {"mac": a.mac or wired_mac(), "url": a.url, "ssid": a.ssid or input("Nom du Wi-Fi (2,4 GHz) : "),
                "password": getpass.getpass("Mot de passe du Wi-Fi : "), "token": getpass.getpass("Jeton de l'Atom : ")}
    if a.bin:
        subprocess.run([sys.executable, "-m", "esptool", "--chip", "esp32", "--port", a.port,
                        "write-flash", "0x0", a.bin], check=True)
    import serial            # pyserial, installé avec esptool
    with serial.Serial(a.port, BAUD, timeout=0.5) as port:
        time.sleep(2)        # l'ouverture du port redémarre l'Atom
        port.reset_input_buffer()
        send_settings(port, settings)
    print("Réglé. Le voyant passe au vert faible quand l'Atom est relié au VPS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
