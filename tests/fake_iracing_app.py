"""Une fausse application iRacing en vraies fenêtres Windows, pour tests/test_display_mode_windows.py : une fenêtre
« iRacing », des lignes de texte, un bouton « Display » et le menu qu'il ouvre, réglé sur OpenXR. Une ligne redit le choix
pour les tests. Des fenêtres de Windows ont toutes la même classe : l'entrée choisie est cochée.

  python fake_iracing_app.py          (lancé par une copie de python.exe nommée iRacingUI.exe)

Elle écrit « prête » une fois affichée. Elle ne prend jamais le clavier et ne sort pas de son coin d'écran.
"""
import ctypes

DISPLAY, CHOICE = 1, 8                       # numéros du bouton et de la ligne qui redit le choix
MODES = {2: "Monitor", 3: "OpenXR", 4: "OpenVR"}
WS_WINDOW, WS_CHILD, WS_VISIBLE = 0x00C00000, 0x40000000, 0x10000000
WS_EX_QUIET = 0x08000000 | 0x00000080        # NOACTIVATE | TOOLWINDOW
WM_COMMAND, SW_HIDE, SW_SHOWNA = 0x0111, 0, 8
BS_RADIOBUTTON, BM_SETCHECK = 0x4, 0x00F1
LINES = 25


def main() -> None:
    from ctypes import wintypes as w
    user32 = ctypes.WinDLL("user32")
    window_proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    user32.DefWindowProcW.argtypes, user32.DefWindowProcW.restype = [w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t
    user32.CreateWindowExW.restype = w.HWND
    user32.CreateWindowExW.argtypes = ([w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4
                                       + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID])
    user32.GetDlgItem.restype, user32.GetDlgItem.argtypes = w.HWND, [w.HWND, ctypes.c_int]
    user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user32.SetWindowTextW.argtypes = [w.HWND, w.LPCWSTR]
    user32.SendMessageW.restype, user32.SendMessageW.argtypes = ctypes.c_ssize_t, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]

    class WndClass(ctypes.Structure):
        _fields_ = [("style", w.UINT), ("proc", window_proc), ("cls_extra", ctypes.c_int), ("wnd_extra", ctypes.c_int),
                    ("instance", w.HINSTANCE), ("icon", w.HANDLE), ("cursor", w.HANDLE), ("brush", w.HANDLE),
                    ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

    state = {"open": False}

    def choose(hwnd, chosen):
        user32.SetWindowTextW(user32.GetDlgItem(hwnd, CHOICE), f"choix {MODES[chosen]}")
        for i in MODES:
            user32.SendMessageW(user32.GetDlgItem(hwnd, i), BM_SETCHECK, i == chosen, 0)

    def on_message(hwnd, message, wparam, lparam):
        if message != WM_COMMAND:
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)
        button = wparam & 0xFFFF
        if button in MODES:
            choose(hwnd, button)
        state["open"] = button == DISPLAY and not state["open"]
        for i in MODES:
            user32.ShowWindow(user32.GetDlgItem(hwnd, i), SW_SHOWNA if state["open"] else SW_HIDE)
        return 0

    proc = window_proc(on_message)
    user32.RegisterClassW(ctypes.byref(WndClass(proc=proc, name="iretro-fausse-appli")))
    top = user32.CreateWindowExW(WS_EX_QUIET, "iretro-fausse-appli", "iRacing", WS_WINDOW | WS_VISIBLE, 20, 20, 420, 640,
                                 None, None, None, None)

    def add(kind, text, y, number=0, style=WS_VISIBLE):
        user32.CreateWindowExW(0, kind, text, WS_CHILD | style, 10, y, 200, 20, top, number, None, None)
    for i in range(LINES):
        add("STATIC", f"course {i}", 140 + 20 * i)
    add("BUTTON", "Display", 5, DISPLAY)
    for i, name in MODES.items():
        add("BUTTON", name, 5 + 22 * (i - 1), i, BS_RADIOBUTTON)
    add("EDIT", "", 95, 9)
    add("STATIC", "", 118, CHOICE)
    choose(top, 3)
    print("prête", flush=True)
    message = w.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))


if __name__ == "__main__":
    main()
