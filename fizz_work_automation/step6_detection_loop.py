import hashlib
import sys
import time

import cv2
import numpy as np
import pyautogui

# CHANGED: single source of truth. GAME_REGION, grab() and the working hop (SendInput key sender
# + loading-box detection) live in step4_hop_world.py, same folder.
from step4_hop_world import GAME_REGION, grab, hop_world

pyautogui.FAILSAFE = True   # slam the mouse into a screen corner to abort

SCOUT_REGION = (29, 596, 465, 373)   # (x, y, w, h) of the scouting panel (from step 5)

CLICK_OFFSET_Y = 15            # px below the bottom of the name tag (the value that landed right in step 3)
RIGHT_CLICKS = 2               # your double right-click
MIN_PLAYERS, MAX_PLAYERS = 1, 5    # hop if fewer / more tags than this
MAX_FAILED_HOPS = 3            # stop after this many failed hops in a row
SCOUT_CHANGE_THRESHOLD = 0.3   # mean pixel change that counts as "panel updated" (tune)
SCOUT_WAIT = 3.0               # max seconds to wait for the panel to update after the clicks

DRY = "--dry" in sys.argv      # ADDED: detect + show targets, send no clicks and no hops

# ---------- step 5 (unchanged): scouting panel outline detection ----------
COLOR_RANGES = {
    'green': [((35, 50, 50), (85, 255, 255))],
    'red':   [((0, 100, 50), (15, 255, 255)), ((165, 100, 50), (180, 255, 255))],
    'white': [((0, 0, 170), (180, 50, 255))],
}


def color_mask(hsv, ranges):
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in ranges:
        mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    return mask


def find_entries(img, min_w=120, min_h=20, max_h=60):
    """Box-shaped outlines per color. Returns [(x, y, w, h, color)] sorted top to bottom."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    found = []
    for name, ranges in COLOR_RANGES.items():
        mask = cv2.dilate(color_mask(hsv, ranges), np.ones((3, 3), np.uint8))
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if w >= min_w and min_h <= h <= max_h:
                found.append((x, y, w, h, name))
    return sorted(found, key=lambda b: b[1])


# CHANGED: replaces get_scouting_entry_color() (whole-panel pixel counts)
def scout_colors():
    return [e[4] for e in find_entries(grab(SCOUT_REGION))]


# ---------- tag detection (the version that worked in step 2) ----------
# CHANGED: no MORPH_OPEN; horizontal dilation merges letters; raw-pixel filter.
# ADDED: "id" = hash of the tag's own cyan pixels. Bitmap text renders identically, so the same
# name gives the same id wherever the player stands (replaces the screen-cell hash).
def find_cyan_name_tags(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([85, 120, 150]), np.array([98, 255, 255]))
    merged = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tags = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        crop = mask[y:y + h, x:x + w]
        if 15 < w < 140 and 5 < h < 25 and cv2.countNonZero(crop) >= 15:
            ys, xs = np.nonzero(crop)
            tight = crop[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            ident = hashlib.md5(tight.tobytes()).hexdigest()[:10] + f"_{tight.shape[1]}x{tight.shape[0]}"
            tags.append({"box": (x, y, w, h), "id": ident})
    return sorted(tags, key=lambda t: t["box"][1])


# ADDED: 3 quick frames; decide on the MEDIAN count (ignores flicker), click using the LATEST positions
def detect_players(samples=3, gap=0.15):
    frames = []
    for _ in range(samples):
        frames.append(find_cyan_name_tags(grab(GAME_REGION)))
        time.sleep(gap)
    count = int(np.median([len(f) for f in frames]))
    return frames[-1], count


# ---------- clicking + reading the scouting result ----------
def click_point(tag):
    x, y, w, h = tag["box"]
    return GAME_REGION[0] + x + w // 2, GAME_REGION[1] + y + h + CLICK_OFFSET_Y


# ADDED: poll until the scouting panel visibly changes, instead of a blind sleep(0.5)
def wait_for_scout_change(before):
    t = time.time()
    while time.time() - t < SCOUT_WAIT:
        if float(cv2.absdiff(grab(SCOUT_REGION), before).mean()) > SCOUT_CHANGE_THRESHOLD:
            time.sleep(0.3)   # let the entry finish drawing
            return True
        time.sleep(0.1)
    return False


# ADDED: move to the farthest corner of the game view so the right-click menu closes
def park_mouse(px, py):
    gx, gy, gw, gh = GAME_REGION
    m = 30
    corners = [(gx + m, gy + m), (gx + gw - m, gy + m), (gx + m, gy + gh - m), (gx + gw - m, gy + gh - m)]
    cx, cy = max(corners, key=lambda c: (c[0] - px) ** 2 + (c[1] - py) ** 2)
    pyautogui.moveTo(cx, cy, duration=0.2)
    time.sleep(0.2)


def scout_player(tag):
    px, py = click_point(tag)
    before = grab(SCOUT_REGION)
    print(f"[CLICK] player {tag['id'][:6]} at ({px}, {py})")
    pyautogui.moveTo(px, py, duration=0.15)
    time.sleep(0.05)
    for _ in range(RIGHT_CLICKS):
        pyautogui.rightClick()
        time.sleep(0.05)
    changed = wait_for_scout_change(before)
    colors = scout_colors()
    park_mouse(px, py)
    return colors, changed


# ADDED: saves evidence and beeps (the beep may be silent on a VPS)
def announce_target():
    cv2.imwrite("target_scout.png", grab(SCOUT_REGION))
    cv2.imwrite("target_game.png", grab(GAME_REGION))
    print("[SUCCESS] GREEN entry found. Saved target_scout.png and target_game.png. NOT hopping.")
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(1200, 400)
    except Exception:
        pass


def dry_run_report(tags, count):
    frame = grab(GAME_REGION)
    for t in tags:
        x, y, w, h = t["box"]
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 1)
        cv2.drawMarker(frame, (x + w // 2, y + h + CLICK_OFFSET_Y), (0, 0, 255), cv2.MARKER_CROSS, 10, 1)
    cv2.imwrite("dry_detection.png", frame)
    print(f"[DRY] {count} tag(s). Saved dry_detection.png (green = tag, red cross = click point)")
    print(f"[DRY] Scouting panel entries right now: {scout_colors()}")
    if count < MIN_PLAYERS or count > MAX_PLAYERS:
        print("[DRY] Would HOP. No keys sent.")
    elif tags:
        px, py = click_point(tags[0])
        pyautogui.moveTo(px, py, duration=0.3)
        print(f"[DRY] Would right-click ({px}, {py}). Mouse moved there, no click sent.")


def main():
    # ADDED: an old green entry would stop the loop on the very first check
    if "green" in scout_colors():
        print("[STOP] The scouting panel already shows a green entry. Clear it first.")
        return

    if not DRY:
        print("Click into RuneLite now. Starting in 5s (slam the mouse into a corner to abort)...")
        time.sleep(5)

    checked = set()      # CHANGED: tag ids checked IN THIS WORLD; cleared after every successful hop
    failed_hops = 0

    while True:
        tags, count = detect_players()
        print(f"[LOOP] {count} player tag(s) visible, {len(checked)} already checked")

        if DRY:
            dry_run_report(tags, count)
            return

        target, reason = None, None
        if count < MIN_PLAYERS:
            reason = "no players"
        elif count > MAX_PLAYERS:
            reason = f"{count} players (max {MAX_PLAYERS})"
        elif not tags:                       # flicker: median said players, latest frame saw none
            time.sleep(0.2)
            continue
        else:
            target = next((t for t in tags if t["id"] not in checked), None)
            if target is None:
                reason = "all players checked"

        if reason:
            print(f"[HOP] {reason}")
            if hop_world():                  # CHANGED: working key + waits for the loading box
                failed_hops = 0
                checked.clear()
            else:
                failed_hops += 1
                print(f"[WARN] Hop failed ({failed_hops}/{MAX_FAILED_HOPS})")
                if failed_hops >= MAX_FAILED_HOPS:
                    print("[STOP] Too many failed hops in a row.")
                    return
            continue

        # CHANGED: one player per iteration, re-detected every time (positions go stale)
        colors, changed = scout_player(target)
        print(f"[RESULT] entries={colors} panel_changed={changed}")

        if "green" in colors:
            announce_target()                # CHANGED: stop here; the old code hopped away
            return
        if not colors:
            print("[WARN] No scouting entries detected (wrong SCOUT_REGION, or the tool didn't respond).")
        checked.add(target["id"])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[STOPPED]")
    print("[DONE]")