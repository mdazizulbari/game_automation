import ctypes
import sys
import time
from ctypes import wintypes

import pyautogui

pyautogui.FAILSAFE = True   # slam the mouse into a corner to abort
pyautogui.PAUSE = 0         # no hidden 0.1s delays between key events

MODS = ("ctrl", "shift")
KEY = "right"

# ---------- raw SendInput with correct scan code + extended flag ----------
user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0

VK = {"ctrl": 0x11, "shift": 0x10, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}
EXTENDED_VKS = {0x25, 0x26, 0x27, 0x28}   # arrow keys must carry the extended flag


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):   # all three members are needed or sizeof(INPUT) is wrong and SendInput fails
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(vk, up=False, scancode_mode=False):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    if scancode_mode:                 # pure hardware-style: scan code only, no virtual key
        flags |= KEYEVENTF_SCANCODE
        wvk = 0
    else:                             # virtual key + scan code + extended flag
        wvk = vk
    inp = INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(wvk, scan, flags, 0, None)))
    if user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) != 1:
        print("  [warn] SendInput failed (error", ctypes.get_last_error(), ")")


def _combo_sendinput(scancode_mode):
    seq = [VK[m] for m in MODS] + [VK[KEY]]
    try:
        for vk in seq:
            _send(vk, False, scancode_mode)
            time.sleep(0.05)
        time.sleep(0.15)              # hold the combo briefly, like a human
    finally:
        for vk in reversed(seq):      # never leave modifiers stuck down
            _send(vk, True, scancode_mode)
            time.sleep(0.05)


# ---------- the four methods (same signature, no arguments) ----------
def m1_pyautogui_long_hold():
    try:
        for m in MODS:
            pyautogui.keyDown(m)
        time.sleep(0.1)
        pyautogui.keyDown(KEY)
        time.sleep(0.15)
        pyautogui.keyUp(KEY)
        time.sleep(0.1)
    finally:
        for m in reversed(MODS):
            pyautogui.keyUp(m)


def m2_sendinput_vk_extended():
    _combo_sendinput(scancode_mode=False)


def m3_sendinput_scancode_extended():
    _combo_sendinput(scancode_mode=True)


def m4_pydirectinput():
    import pydirectinput             # pip install pydirectinput
    try:
        for m in MODS:
            pydirectinput.keyDown(m)
        time.sleep(0.1)
        pydirectinput.keyDown(KEY)
        time.sleep(0.15)
        pydirectinput.keyUp(KEY)
        time.sleep(0.1)
    finally:
        for m in reversed(MODS):
            pydirectinput.keyUp(m)


METHODS = {1: m1_pyautogui_long_hold, 2: m2_sendinput_vk_extended,
           3: m3_sendinput_scancode_extended, 4: m4_pydirectinput}

if __name__ == "__main__":
    print("Click into the RuneLite game view. Starting in 5s...")
    print("Methods are tried 15s apart. When the world HOPS, press Ctrl+C and note the last method printed.")
    time.sleep(5)
    for n, fn in METHODS.items():
        print(f"METHOD {n}: {fn.__name__} ...")
        try:
            fn()
        except ImportError:
            print("  (skipped: pip install pydirectinput)")
        time.sleep(15)                # time for a hop to start/finish before the next attempt
    print("Done. No hop happened with any method.")