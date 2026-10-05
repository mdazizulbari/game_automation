import sys
import time

import cv2
import numpy as np
import pyautogui

from osrs_layout import find_window, focus, get_regions, grab

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

# CHANGED: no more chat/green logic. We watch the top-left corner of the game view instead.
STRIP_W, STRIP_H = 260, 36   # area (anchored at the game region's top-left) to inspect

# Box widths in px, from your screenshots: "Please wait..." ~78, "Loading - please wait." ~129.
# Tune these with --monitor.
PLEASE_MIN_W = 55
LOADING_MIN_W = 105

START_TIMEOUT = 6     # seconds to see ANY box after the hotkey (else the hop didn't start)
TOTAL_TIMEOUT = 30    # seconds for the whole hop
ABSENT_POLLS = 3      # consecutive polls without the Loading box = it really vanished
SETTLE = 1.0          # extra wait so players/tags render after the scene loads
POLL = 0.05           # the Loading box can be brief, so poll fast


# ADDED: finds the black box with white text and returns its width (0 if none)
def tooltip_box_width(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    dark = (gray < 25).astype(np.uint8) * 255
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = 0
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 or not (12 <= h <= 26):    # box-shaped, one text line tall
            continue
        box = gray[y:y + h, x:x + w]
        has_text = (box > 200).sum() >= 15   # white text pixels inside
        mostly_black = (box < 25).mean() > 0.6
        if has_text and mostly_black:        # rejects plain dark scene areas
            best = max(best, w)
    return best


def classify(w):
    if w >= LOADING_MIN_W:
        return "loading"
    if w >= PLEASE_MIN_W:
        return "please"
    return None


def send_hop_hotkey():
    keys = ("ctrl", "shift")
    try:
        for k in keys:
            pyautogui.keyDown(k)
        time.sleep(0.05)
        pyautogui.press("right")
        time.sleep(0.05)
    finally:
        for k in reversed(keys):   # never leave Ctrl/Shift stuck down
            pyautogui.keyUp(k)


def get_strip():
    game, _ = get_regions()        # recomputed from the window's current position
    return (game[0], game[1], STRIP_W, STRIP_H)


def hop_world():
    win = find_window()
    if win is None:
        print("[FAIL] RuneLite window not found.")
        return False
    focus(win)
    strip = get_strip()

    # ADDED: don't start while an old box is still showing, or we'd misread it
    t = time.time()
    while classify(tooltip_box_width(grab(strip))) and time.time() - t < 10:
        time.sleep(POLL)

    print("[ACTION] Sending hop hotkey...")
    send_hop_hotkey()
    t0 = time.time()

    state = "WAIT_START"    # -> WAIT_LOADING -> LOADING -> done
    absent = 0
    max_w = 0

    while True:
        elapsed = time.time() - t0
        w = tooltip_box_width(grab(strip))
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
                      "Check focus / combat / hotkey / width thresholds.")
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


# ADDED: prints the live box width whenever it changes, so you can tune the thresholds
def monitor():
    strip = get_strip()
    print(f"Watching {strip}. Hop manually (Ctrl+Shift+Right in-game). Ctrl+C to stop.")
    last = -99
    try:
        while True:
            w = tooltip_box_width(grab(strip))
            if abs(w - last) > 3:
                print(f"{time.strftime('%H:%M:%S')}  box width={w:3d}  -> {classify(w) or 'none'}")
                last = w
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    if "--monitor" in sys.argv:
        monitor()
    else:
        print("Starting in 3s (Ctrl+C or slam the mouse into a corner to abort)...")
        time.sleep(3)
        sys.exit(0 if hop_world() else 1)