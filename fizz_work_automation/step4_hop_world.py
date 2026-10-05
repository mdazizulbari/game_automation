import sys
import time

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

# CHANGED: same constant as step 1, no window lookup (works on a VPS).
# Its top-left corner must sit on the game viewport's top-left corner.
GAME_REGION = (38, 90, 515, 335)   # (x, y, width, height)

# CHANGED: derived from GAME_REGION by calculation, so there is nothing else to calibrate
STRIP = (GAME_REGION[0], GAME_REGION[1], 260, 36)   # top-left area where the black boxes appear

# ADDED: optional focus click. Set to a point on RuneLite's TITLE BAR (never on the game view,
# a click there would walk your character), e.g. (GAME_REGION[0] + 250, GAME_REGION[1] - 15).
# Leave None to click into the game yourself during the countdown.
FOCUS_CLICK = None

# Box widths in px, from your screenshots: "Please wait..." ~78, "Loading - please wait." ~129.
# Tune with --monitor.
PLEASE_MIN_W = 55
LOADING_MIN_W = 105

START_TIMEOUT = 6     # seconds to see ANY box after the hotkey
TOTAL_TIMEOUT = 30    # seconds for the whole hop
ABSENT_POLLS = 3      # consecutive polls without the Loading box = it really vanished
SETTLE = 1.0          # extra wait so players render after the scene loads
POLL = 0.05           # the Loading box can be brief, so poll fast


def grab(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


# finds the black box with white text and returns its width (0 if none)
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


def hop_world():
    # CHANGED: no find_window()/focus(); optional title-bar click instead
    if FOCUS_CLICK:
        pyautogui.click(*FOCUS_CLICK)
        time.sleep(0.3)

    # don't start while an old box is still showing, or we'd misread it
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


# prints the live box width whenever it changes, to tune the thresholds
def monitor():
    print(f"Watching {STRIP}. Hop manually (Ctrl+Shift+Right in-game). Ctrl+C to stop.")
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


# ADDED: live 4x view of the strip, to verify the region actually contains the box
def preview():
    print("Live strip view (4x). Trigger a hop and check the box is fully inside. Press q to quit.")
    while True:
        img = grab(STRIP)
        big = cv2.resize(img, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        cv2.putText(big, f"width={tooltip_box_width(img)}", (5, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)
        cv2.imshow("strip", big)
        if cv2.waitKey(30) == ord("q"):
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    if "--monitor" in sys.argv:
        monitor()
    elif "--preview" in sys.argv:
        preview()
    else:
        print("Click into RuneLite now. Starting in 5s (Ctrl+C or slam the mouse into a corner to abort)...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)