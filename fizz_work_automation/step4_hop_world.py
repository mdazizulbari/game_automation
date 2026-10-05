import os
import sys
import time

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

GAME_REGION = (38, 90, 515, 335)   # (x, y, width, height), same as step 1
STRIP = (GAME_REGION[0], GAME_REGION[1], 260, 36)   # top-left area where the black boxes appear

# Optional: a point on RuneLite's TITLE BAR (never the game view) to click for focus
FOCUS_CLICK = None

# CHANGED: configurable keys; last item is the main key, the rest are held as modifiers.
# Must match RuneLite > World Hopper > "Quick-hop next world".
HOP_KEYS = ("ctrl", "shift", "h")

PLEASE_MIN_W = 55
LOADING_MIN_W = 105

START_TIMEOUT = 6
TOTAL_TIMEOUT = 30
ABSENT_POLLS = 3
SETTLE = 1.0
POLL = 0.05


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


# CHANGED: generic modifiers + key instead of hardcoded Right Arrow
def send_hop_hotkey():
    *mods, key = HOP_KEYS
    try:
        for m in mods:
            pyautogui.keyDown(m)
        time.sleep(0.05)
        pyautogui.press(key)
        time.sleep(0.05)
    finally:
        for m in reversed(mods):   # never leave modifiers stuck down
            pyautogui.keyUp(m)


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
                      "Run --keytest to check the key, --record to check the detector.")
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


# ADDED: test 1, key only. No detection involved.
def keytest():
    print("Click into RuneLite. Sending the hop keys ONCE in 5s.")
    print("Watch the chat for 'Quick-hopping to World ...' and see if the world changes.")
    time.sleep(5)
    send_hop_hotkey()
    print("Sent.")


# ADDED: test 2, detector only. YOU trigger the hop by hand while this records.
def record(seconds=20):
    print(f"Recording {seconds}s. Hop by hand (your own key, or click a world) within the next 20s.")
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


if __name__ == "__main__":
    if "--keytest" in sys.argv:
        keytest()
    elif "--record" in sys.argv:
        record()
    elif "--monitor" in sys.argv:
        monitor()
    else:
        print("Click into RuneLite now. Starting in 5s (slam the mouse into a corner to abort)...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)