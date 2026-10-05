import ctypes
import os
import sys
import time
from ctypes import wintypes

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

GAME_REGION = (38, 90, 515, 335)   # (x, y, width, height), same as step 1
STRIP = (GAME_REGION[0], GAME_REGION[1], 260, 36)   # top-left area where the black boxes appear

# Optional: a point on RuneLite's TITLE BAR (never the game view) to click for focus
FOCUS_CLICK = None

PLEASE_MIN_W = 55
LOADING_MIN_W = 105

START_TIMEOUT = 6
TOTAL_TIMEOUT = 30
ABSENT_POLLS = 3
SETTLE = 1.0
POLL = 0.05

# ---------- CHANGED: key sending via SendInput (method 2, the one that worked) ----------
MODS = ("ctrl", "shift")
KEY = "right"

user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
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


class _U(ctypes.Union):   # all three members are needed or sizeof(INPUT) is wrong
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send_key(vk, up=False):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, scan, flags, 0, None)))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_hop_hotkey():
    seq = [VK[m] for m in MODS] + [VK[KEY]]
    try:
        for vk in seq:
            _send_key(vk)
            time.sleep(0.05)
        time.sleep(0.15)              # hold the combo briefly, like a human
    finally:
        for vk in reversed(seq):      # never leave modifiers stuck down
            _send_key(vk, up=True)
            time.sleep(0.05)


# ---------- detection (unchanged) ----------
def grab(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def tooltip_box_width(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    dark = (gray < 25).astype(np.uint8) * 255
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = 0
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 or not (12 <= h <= 26):
            continue
        box = gray[y:y + h, x:x + w]
        if (box > 200).sum() >= 15 and (box < 25).mean() > 0.6:
            best = max(best, w)
    return best


def classify(w):
    if w >= LOADING_MIN_W:
        return "loading"
    if w >= PLEASE_MIN_W:
        return "please"
    return None


def hop_world():
    if FOCUS_CLICK:
        pyautogui.click(*FOCUS_CLICK)
        time.sleep(0.3)

    t = time.time()
    while classify(tooltip_box_width(grab(STRIP))) and time.time() - t < 10:
        time.sleep(POLL)

    print("[ACTION] Sending hop hotkey...")
    send_hop_hotkey()
    t0 = time.time()

    state = "WAIT_START"    # -> WAIT_LOADING -> LOADING -> done
    absent = 0
    max_w = 0

    while True:
        elapsed = time.time() - t0
        w = tooltip_box_width(grab(STRIP))
        kind = classify(w)
        max_w = max(max_w, w)

        if elapsed > TOTAL_TIMEOUT:
            print(f"[FAIL] Timed out in state {state} (widest box seen: {max_w}px).")
            return False

        if state == "WAIT_START":
            if kind == "loading":
                state = "LOADING"
                print("[..] Loading box seen.")
            elif kind == "please":
                state = "WAIT_LOADING"
                print("[..] 'Please wait...' seen, waiting for the loading box...")
            elif elapsed > START_TIMEOUT:
                print(f"[FAIL] Hop never started (widest box seen: {max_w}px). "
                      "Run --record and hop by hand to check the detector.")
                return False

        elif state == "WAIT_LOADING":
            if kind == "loading":
                state = "LOADING"
                print("[..] Loading box seen, waiting for it to vanish...")

        elif state == "LOADING":
            absent = 0 if kind == "loading" else absent + 1
            if absent >= ABSENT_POLLS:
                time.sleep(SETTLE)
                print(f"[OK] Hop complete in {time.time() - t0:.1f}s")
                return True

        time.sleep(POLL)


# ---------- debug modes ----------
def monitor():
    print(f"Watching {STRIP}. Hop manually. Ctrl+C to stop.")
    last = -99
    try:
        while True:
            w = tooltip_box_width(grab(STRIP))
            if abs(w - last) > 3:
                print(f"{time.strftime('%H:%M:%S')}  box width={w:3d}  -> {classify(w) or 'none'}")
                last = w
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass


# records box widths + a 1 fps screenshot montage while YOU hop by hand
def record(seconds=20):
    print(f"Recording {seconds}s. Hop by hand within the next 20s.")
    time.sleep(2)
    t0 = time.time()
    last_w, next_frame, frames = -99, 0.0, []
    while time.time() - t0 < seconds:
        now = time.time() - t0
        w = tooltip_box_width(grab(STRIP))
        if abs(w - last_w) > 3:
            print(f"{now:5.1f}s  box width={w}")
            last_w = w
        if now >= next_frame:
            frames.append((now, grab(GAME_REGION)))
            next_frame += 1.0
        time.sleep(POLL)

    tiles = []
    for t, f in frames:
        small = cv2.resize(f, None, fx=0.5, fy=0.5)
        cv2.putText(small, f"{t:.0f}s", (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        tiles.append(small)
    cols = 5
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    montage = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    cv2.imwrite("debug_montage.png", montage)
    print("Saved", os.path.abspath("debug_montage.png"))


if __name__ == "__main__":
    if "--record" in sys.argv:
        record()
    elif "--monitor" in sys.argv:
        monitor()
    else:
        print("Click into RuneLite now. Starting in 5s (slam the mouse into a corner to abort)...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)