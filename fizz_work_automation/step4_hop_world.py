import json
import os
import sys
import time

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

CONFIG_FILE = "chat_line_roi.json"

# Green of the game-tip text (HSV, OpenCV scale). Tune with: python step4_hop_world.py --monitor
GREEN_LOWER = np.array([40, 100, 60])
GREEN_UPPER = np.array([85, 255, 255])
GREEN_MIN_PIXELS = 40      # green pixels needed in the bottom line to count as "tip visible"
CHANGE_THRESHOLD = 4.0     # mean abs pixel diff that counts as "the line changed"

START_TIMEOUT = 6          # seconds to see the hop message after pressing the hotkey
FINISH_TIMEOUT = 30        # seconds to wait for the tip after the hop started
POLL = 0.2
SETTLE = 1.5               # let the scene render after the tip appears


# ---------- screen helpers ----------
def grab(roi):
    """roi = (left, top, width, height) in screen pixels."""
    shot = pyautogui.screenshot(region=roi)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def green_pixels(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return cv2.countNonZero(cv2.inRange(hsv, GREEN_LOWER, GREEN_UPPER))


def line_changed(a, b):
    return float(cv2.absdiff(a, b).mean()) > CHANGE_THRESHOLD


# ---------- one-time calibration ----------
def calibrate():
    """Drag a tight box around the BOTTOM chat line only (the last line of text)."""
    full = pyautogui.screenshot()
    img = cv2.cvtColor(np.array(full), cv2.COLOR_RGB2BGR)

    scale = min(1.0, 1400 / img.shape[1])  # shrink for display if the screen is big
    shown = cv2.resize(img, None, fx=scale, fy=scale)

    x, y, w, h = cv2.selectROI("Select the bottom chat line, then press ENTER", shown)
    cv2.destroyAllWindows()
    if w == 0 or h == 0:
        print("[ERROR] No region selected.")
        return

    roi = [int(x / scale), int(y / scale), int(w / scale), int(h / scale)]
    with open(CONFIG_FILE, "w") as f:
        json.dump(roi, f)
    print(f"[OK] Saved chat line region: {roi}")


def load_roi():
    if not os.path.exists(CONFIG_FILE):
        print("[ERROR] Run with --calibrate first.")
        sys.exit(1)
    with open(CONFIG_FILE) as f:
        return tuple(json.load(f))


# ---------- live tuning tool ----------
def monitor(roi):
    """Prints green-pixel count and change amount live. Hop manually and watch the numbers."""
    print("Hop manually and watch the numbers. Ctrl+C to stop.")
    prev = grab(roi)
    try:
        while True:
            cur = grab(roi)
            diff = float(cv2.absdiff(cur, prev).mean())
            print(f"green={green_pixels(cur):4d}  diff={diff:6.2f}", end="\r")
            prev = cur
            time.sleep(POLL)
    except KeyboardInterrupt:
        print()


# ---------- the actual logic ----------
def hop_world(roi):
    """Returns True only if we saw: line change (hop started) -> green tip (hop finished)."""
    baseline = grab(roi)

    print("[ACTION] Sending hop hotkey...")
    pyautogui.hotkey('ctrl', 'shift', 'right')

    # Phase 1: the line must change AND have no green (the "Quick-hopping" message)
    t0 = time.time()
    started = False
    while time.time() - t0 < START_TIMEOUT:
        cur = grab(roi)
        if line_changed(cur, baseline) and green_pixels(cur) < GREEN_MIN_PIXELS:
            started = True
            break
        time.sleep(POLL)

    if not started:
        print("[FAIL] Hop never started (focus? combat? hotkey unset?)")
        return False
    print("[..] Hop started, waiting for the game tip...")

    # Phase 2: green tip text appears (require 2 consecutive hits to ignore flicker)
    t1 = time.time()
    hits = 0
    while time.time() - t1 < FINISH_TIMEOUT:
        cur = grab(roi)
        hits = hits + 1 if green_pixels(cur) >= GREEN_MIN_PIXELS else 0
        if hits >= 2:
            time.sleep(SETTLE)
            print(f"[OK] Hop complete in {time.time() - t0:.1f}s")
            return True
        time.sleep(POLL)

    print("[FAIL] Timed out waiting for the game tip.")
    return False


if __name__ == "__main__":
    if "--calibrate" in sys.argv:
        calibrate()
    elif "--monitor" in sys.argv:
        monitor(load_roi())
    else:
        roi = load_roi()
        print("Focus the RuneLite window now. Starting in 5s...")
        time.sleep(5)
        hop_world(roi)