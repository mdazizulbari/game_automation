# =====================================================================================
#  scout_bot.py  -  steps 1-6 in ONE file   (VERSION 2: verbose + name logging)
#
#  Everything marked  "# NEW:"  or  "# CHANGED:"  is what I modified this time.
#
#  YOUR RULES:
#   1. Count the players on screen (cyan name tags).
#   2. No players, or more than MAX_PLAYERS -> hop (Ctrl+Shift+Right) and wait until the
#      "Please wait" / "Loading - please wait." boxes are gone.
#   3. Otherwise check players one by one: double right-click the body, watch the scouting
#      window for a NAME CHANGE.
#   4. Name changed -> remember the player (never check again).
#        border white/red -> next player.   border GREEN -> ALARM and stop everything.
#   5. No name change -> next player.   Nobody left to check -> hop.
#   6. Anything unexpected -> ALARM and stop.
#
#  MODES:
#   python scout_bot.py                real loop (5 s countdown first)
#   python scout_bot.py --show         STEP 1  live view of GAME_REGION (press q to quit)
#   python scout_bot.py --step2        STEP 2  show detected cyan tags + mask (any key closes)
#   python scout_bot.py --dry          STEP 3  detect + show click points, NO clicks, NO hops
#   python scout_bot.py --clicktest    STEP 3  one real double right-click on the first player
#   python scout_bot.py --hop-once     STEP 4  hop one world and report OK/FAIL
#   python scout_bot.py --monitor-hop  STEP 4  live width of the "please wait" box
#   python scout_bot.py --record-hop   STEP 4  record a hop you do by hand (+ montage image)
#   python scout_bot.py --step5        STEP 5  list the scouting window's boxes + colors
#   python scout_bot.py --watch-scout  STEP 5  click players by hand; prints name changes + color
#   python scout_bot.py --ocr-test     NEW:    test whether name reading (OCR) works on your screen
#   python scout_bot.py --alarm-test   test the alarm sound and push notification
# =====================================================================================

import csv                      # NEW: for checks.csv
import ctypes
import difflib                  # NEW: compares the two names
import hashlib
import json
import os
import sys
import time
import traceback
import urllib.request
import wave
from ctypes import wintypes
from types import SimpleNamespace

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True   # slam the mouse into a screen corner = emergency stop

BASE_DIR = os.path.dirname(os.path.abspath(__file__))   # output files go next to this script
LOG_FILE = os.path.join(BASE_DIR, "scout_log.txt")      # everything printed is also saved here
CHECKS_CSV = os.path.join(BASE_DIR, "checks.csv")       # NEW: one row per checked player


# =====================================================================================
#  CONFIG - everything you may want to change lives here
# =====================================================================================

# ---- screen regions, (x, y, width, height) in SCREEN pixels --------------------------
GAME_REGION = (38, 90, 515, 335)
SCOUT_REGION = (29, 596, 465, 373)

SELF_TAG_REGION = None

# ---- player counting rules (STEP 6) --------------------------------------------------
MAX_PLAYERS = 5                # MORE than this -> hop (exactly 5 is checked)
MIN_PLAYERS = 1
RECHECK_COUNT_EVERY_LOOP = False
COUNT_SAMPLES = 3
COUNT_GAP = 0.15

# ---- cyan tag detection (STEP 2) -----------------------------------------------------
CYAN_LOWER = (85, 120, 150)
CYAN_UPPER = (98, 255, 255)
MERGE_KERNEL = (9, 3)
TAG_MIN_W, TAG_MAX_W = 15, 140
TAG_MIN_H, TAG_MAX_H = 5, 25
TAG_MIN_PIXELS = 15

# ---- clicking (STEP 3) ---------------------------------------------------------------
CLICK_OFFSETS_Y = (15, 22)
MAX_ATTEMPTS_PER_PLAYER = 2
RIGHT_CLICKS = 2
MOVE_DURATION = 0.15
CLICK_GAP = 0.05
CLICK_EDGE_MARGIN = 6
CHECK_PAUSE = 0.3

# ---- scouting window / name change (STEP 5) ------------------------------------------
COLOR_RANGES = {
    "green": [((35, 50, 50), (85, 255, 255))],
    "red":   [((0, 100, 50), (15, 255, 255)), ((165, 100, 50), (180, 255, 255))],
    "white": [((0, 0, 170), (180, 50, 255))],
}
ENTRY_MIN_W = 120
ENTRY_MIN_H, ENTRY_MAX_H = 20, 60
SCOUT_WAIT = 3.0
SCOUT_POLL = 0.1
SCOUT_SETTLE = 1.5
PIXEL_DIFF = 40
MIN_CHANGED_PIXELS = 30

# ---- world hopping (STEP 4) ----------------------------------------------------------
HOP_MODIFIERS = ("ctrl", "shift")
HOP_KEY = "right"
STRIP = (GAME_REGION[0], GAME_REGION[1], 260, 36)
FOCUS_CLICK = None
PLEASE_MIN_W = 55
LOADING_MIN_W = 105
START_TIMEOUT = 6
TOTAL_TIMEOUT = 30
ABSENT_POLLS = 3
SETTLE = 1.0
POLL = 0.05

# ---- safety limits -------------------------------------------------------------------
MAX_FAILED_HOPS = 3
MAX_NO_CHANGE_STREAK = 10
MAX_HOPS_WITHOUT_CHECK = 60
BLACK_SCREEN_MEAN = 3

# ---- notification --------------------------------------------------------------------
ALARM_FILE = ""
ALARM_REPEAT_SECONDS = 3
ALARM_MAX_PLAY_SECONDS = 10
RENOTIFY_SECONDS = 300
DISCORD_WEBHOOK_URL = ""
NTFY_TOPIC = ""

# ---- extras --------------------------------------------------------------------------
SAVE_TAG_CROPS = True

# ---- NEW: name reading (OCR) + evidence ------------------------------------------------
# OCR needs:  1) install Tesseract for Windows   2) pip install pytesseract
# If it is missing, the bot still works: it just shows "?" for names and relies on the images.
OCR_ENABLED = True
TESSERACT_CMD = ""             # e.g. r"C:\Program Files\Tesseract-OCR\tesseract.exe"  ("" = found automatically)
NAME_MATCH_RATIO = 0.6         # 0..1: how similar the two names must be to count as "MATCH"
SAVE_EVIDENCE = True           # NEW: save ./evidence/<time>_<id>_<color>.png (game tag + scouting box side by side)


# =====================================================================================
#  SMALL HELPERS
# =====================================================================================

def out(name):
    return os.path.join(BASE_DIR, name)


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# =====================================================================================
#  NOTIFICATIONS
# =====================================================================================

def push_notify(message):
    try:
        if DISCORD_WEBHOOK_URL:
            data = json.dumps({"content": message}).encode("utf-8")
            req = urllib.request.Request(
                DISCORD_WEBHOOK_URL, data=data,
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
            urllib.request.urlopen(req, timeout=8).read()
        if NTFY_TOPIC:
            req = urllib.request.Request(
                "https://ntfy.sh/" + NTFY_TOPIC, data=message.encode("utf-8"),
                headers={"Title": "Scout bot"})
            urllib.request.urlopen(req, timeout=8).read()
    except Exception as e:
        log(f"[NOTIFY] push failed: {e}")


def play_alarm_once():
    if ALARM_FILE and os.path.exists(ALARM_FILE):
        ext = os.path.splitext(ALARM_FILE)[1].lower()
        try:
            if ext == ".wav":
                import winsound
                with wave.open(ALARM_FILE, "rb") as w:
                    length = w.getnframes() / float(w.getframerate())
                winsound.PlaySound(ALARM_FILE, winsound.SND_FILENAME | winsound.SND_ASYNC)
                time.sleep(min(length + 0.2, ALARM_MAX_PLAY_SECONDS))
                winsound.PlaySound(None, winsound.SND_PURGE)
                return
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(ALARM_FILE)
            pygame.mixer.music.play()
            start = time.time()
            while pygame.mixer.music.get_busy() and time.time() - start < ALARM_MAX_PLAY_SECONDS:
                time.sleep(0.2)
            pygame.mixer.music.stop()
            return
        except Exception as e:
            log(f"[ALARM] could not play {ALARM_FILE}: {e}  (using beeps instead)")
    try:
        import winsound
        for _ in range(4):
            winsound.Beep(1300, 250)
            time.sleep(0.1)
    except Exception:
        print("\a", end="", flush=True)


def alert_and_wait(reason):
    log(f"[ALERT] {reason}")
    push_notify(f"[scout bot] {reason}")
    log("[ALERT] bot is PAUSED (no clicks, no hops). The alarm repeats until you press Ctrl+C.")
    last_push = time.time()
    while True:
        play_alarm_once()
        time.sleep(ALARM_REPEAT_SECONDS)
        if time.time() - last_push >= RENOTIFY_SECONDS:
            push_notify(f"[scout bot] still waiting: {reason}")
            last_push = time.time()


# =====================================================================================
#  STEP 1 - screen capture
# =====================================================================================

def grab(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def live_view():
    while True:
        cv2.imshow("Game View", grab(GAME_REGION))
        if cv2.waitKey(1) == ord("q"):
            break
    cv2.destroyAllWindows()


def ensure_screen_alive():
    if grab(GAME_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("GAME_REGION is black (remote session disconnected? game closed? wrong region?)")


# =====================================================================================
#  NEW: NAME READING (OCR) - best effort. Never crashes the bot.
# =====================================================================================

_ocr_warned = False


def ocr_text(img, use_cyan_mask=False):
    """NEW: Tries to read the text in a small image. Returns '' if OCR is off/missing/unreadable.
    use_cyan_mask=True is for the GAME tag (keeps only the cyan letters -> much cleaner)."""
    global _ocr_warned
    if not OCR_ENABLED:
        return ""
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        if use_cyan_mask:
            gray = cyan_mask(img)                                   # letters white, rest black
        else:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)   # tiny font -> bigger
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if th.mean() < 127:                                         # tesseract likes dark text on white
            th = 255 - th
        th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        text = pytesseract.image_to_string(
            th, config="--psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-\\ ")
        return " ".join(text.split())
    except Exception as e:
        if not _ocr_warned:
            log(f"[OCR] not available ({type(e).__name__}: {e}). Names will show '?'. "
                "Install Tesseract + 'pip install pytesseract', or set OCR_ENABLED = False.")
            _ocr_warned = True
        return ""


def norm_name(s):
    """NEW: lower-case letters/digits only, so 'Bob_123' and 'bob 123' compare equal."""
    return "".join(ch for ch in s.lower() if ch.isalnum())


def compare_names(a, b):
    """NEW: returns 'MATCH', 'DIFFERENT' or 'unknown' (when one of the names could not be read)."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return "unknown"
    return "MATCH" if difflib.SequenceMatcher(None, a, b).ratio() >= NAME_MATCH_RATIO else "DIFFERENT"


def ocr_test():
    """NEW mode: shows what OCR reads from the tags on screen and from the scouting boxes."""
    tags = find_cyan_name_tags(grab(GAME_REGION))
    log(f"[OCR-TEST] {len(tags)} game tag(s):")
    for t in tags:
        log(f"   id {t['id']}  OCR reads: '{ocr_text(t['img'], True) or '?'}'")
    scout = grab(SCOUT_REGION)
    entries = find_entries(scout)
    log(f"[OCR-TEST] {len(entries)} scouting box(es):")
    for (x, y, w, h, color) in entries:
        log(f"   {color:5s} box OCR reads: '{ocr_text(scout[y:y + h, x:x + w]) or '?'}'")
    log("[OCR-TEST] If most names are '?' or garbage, tell me and we tune it. The evidence images still work.")


# =====================================================================================
#  STEP 2 - find the cyan player name tags
# =====================================================================================

def cyan_mask(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, np.array(CYAN_LOWER), np.array(CYAN_UPPER))


def _inside(px, py, region):
    x, y, w, h = region
    return x <= px <= x + w and y <= py <= y + h


def find_cyan_name_tags(image):
    mask = cyan_mask(image)
    merged = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, MERGE_KERNEL))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    tags = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if not (TAG_MIN_W < w < TAG_MAX_W and TAG_MIN_H < h < TAG_MAX_H):
            continue
        crop_mask = mask[y:y + h, x:x + w]
        if cv2.countNonZero(crop_mask) < TAG_MIN_PIXELS:
            continue
        if SELF_TAG_REGION and _inside(x + w // 2, y + h // 2, SELF_TAG_REGION):
            continue
        ys, xs = np.nonzero(crop_mask)
        tight = crop_mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        ident = hashlib.md5(tight.tobytes() + str(tight.shape).encode()).hexdigest()[:8]
        tags.append({"id": ident, "box": (x, y, w, h), "img": image[y:y + h, x:x + w].copy()})

    tags.sort(key=lambda t: (t["box"][1], t["box"][0]))
    return tags


def preview_tags():
    frame = grab(GAME_REGION)
    tags = find_cyan_name_tags(frame)
    dbg = frame.copy()
    for t in tags:
        x, y, w, h = t["box"]
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 255, 0), 1)
        cv2.putText(dbg, t["id"][:4], (x, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    cv2.imshow("Detected Cyan Tags", dbg)
    cv2.imshow("Raw cyan mask", cyan_mask(frame))
    log(f"[STEP2] found {len(tags)} tag(s): {[t['id'] for t in tags]}")
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def detect_players():
    frames = []
    for _ in range(COUNT_SAMPLES):
        frames.append(find_cyan_name_tags(grab(GAME_REGION)))
        time.sleep(COUNT_GAP)
    count = int(np.median([len(f) for f in frames]))
    return frames[-1], count


# =====================================================================================
#  STEP 3 - where and how to click
# =====================================================================================

def click_point(tag, attempt):
    x, y, w, h = tag["box"]
    offset = CLICK_OFFSETS_Y[min(attempt, len(CLICK_OFFSETS_Y) - 1)]
    return GAME_REGION[0] + x + w // 2, GAME_REGION[1] + y + h + offset


def point_in_game(px, py):
    gx, gy, gw, gh = GAME_REGION
    m = CLICK_EDGE_MARGIN
    return gx + m <= px <= gx + gw - m and gy + m <= py <= gy + gh - m


def double_right_click(px, py):
    pyautogui.moveTo(px, py, duration=MOVE_DURATION)
    time.sleep(0.05)
    for _ in range(RIGHT_CLICKS):
        pyautogui.rightClick()
        time.sleep(CLICK_GAP)


def park_mouse(px, py):
    gx, gy, gw, gh = GAME_REGION
    m = 30
    corners = [(gx + m, gy + m), (gx + gw - m, gy + m), (gx + m, gy + gh - m), (gx + gw - m, gy + gh - m)]
    cx, cy = max(corners, key=lambda c: (c[0] - px) ** 2 + (c[1] - py) ** 2)
    pyautogui.moveTo(cx, cy, duration=0.2)
    time.sleep(0.2)


def dry_run():
    tags, count = detect_players()
    log(f"[DRY] {count} tag(s), ids: {[t['id'] for t in tags]}")
    if count < MIN_PLAYERS:
        log("[DRY] rule: nobody here -> would HOP")
    elif count > MAX_PLAYERS:
        log(f"[DRY] rule: more than {MAX_PLAYERS} -> would HOP")
    else:
        log("[DRY] rule: OK -> would check players one by one")
    frame = grab(GAME_REGION)
    for t in tags:
        x, y, w, h = t["box"]
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 1)
        px, py = click_point(t, 0)
        cv2.drawMarker(frame, (px - GAME_REGION[0], py - GAME_REGION[1]),
                       (0, 0, 255), cv2.MARKER_CROSS, 10, 1)
    cv2.imwrite(out("dry_detection.png"), frame)
    log(f"[DRY] saved dry_detection.png. Scouting window boxes right now: "
        f"{[e[4] for e in find_entries(grab(SCOUT_REGION))]}")
    if tags and MIN_PLAYERS <= count <= MAX_PLAYERS:
        px, py = click_point(tags[0], 0)
        pyautogui.moveTo(px, py, duration=0.3)
        log(f"[DRY] mouse moved to ({px}, {py}); no click sent")


def click_test():
    tags, _ = detect_players()
    if not tags:
        log("[CLICKTEST] no tags visible")
        return
    px, py = click_point(tags[0], 0)
    log(f"[CLICKTEST] double right-click at ({px}, {py}) in 3 s ...")
    time.sleep(3)
    double_right_click(px, py)
    log("[CLICKTEST] done. Is a right-click menu open? Did the scouting window react?")
    time.sleep(4)
    park_mouse(px, py)


# =====================================================================================
#  STEP 4 - hop to the next world and wait until it has loaded
# =====================================================================================

user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0
VK = {"ctrl": 0x11, "shift": 0x10, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}
EXTENDED_VKS = {0x25, 0x26, 0x27, 0x28}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _vk(name):
    if name in VK:
        return VK[name]
    if len(name) == 1:
        return ord(name.upper())
    raise ValueError(f"Unknown key name: {name}")


def _send_key(vk, up=False):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, scan, flags, 0, None)))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_hop_hotkey():
    seq = [_vk(k) for k in HOP_MODIFIERS] + [_vk(HOP_KEY)]
    try:
        for vk in seq:
            _send_key(vk)
            time.sleep(0.05)
        time.sleep(0.15)
    finally:
        for vk in reversed(seq):
            _send_key(vk, up=True)
            time.sleep(0.05)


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


def classify_box(w):
    if w >= LOADING_MIN_W:
        return "loading"
    if w >= PLEASE_MIN_W:
        return "please"
    return None


def hop_world():
    """Hop and wait until the new world has loaded. Returns True on success."""
    if FOCUS_CLICK:
        pyautogui.click(*FOCUS_CLICK)
        time.sleep(0.3)

    t = time.time()
    while classify_box(tooltip_box_width(grab(STRIP))) and time.time() - t < 10:
        time.sleep(POLL)

    log("[HOP] sending hotkey (Ctrl+Shift+Right)...")
    send_hop_hotkey()
    t0 = time.time()
    state = "WAIT_START"
    absent = 0
    max_w = 0

    while True:
        elapsed = time.time() - t0
        w = tooltip_box_width(grab(STRIP))
        kind = classify_box(w)
        max_w = max(max_w, w)

        if elapsed > TOTAL_TIMEOUT:
            log(f"[HOP] FAIL: timed out in state {state} (widest box seen: {max_w}px)")
            return False

        if state == "WAIT_START":
            if kind == "loading":
                state = "LOADING"
                log("[HOP] saw 'Loading - please wait.' box")          # CHANGED: more detail
            elif kind == "please":
                state = "WAIT_LOADING"
                log("[HOP] saw 'Please wait...' box, waiting for 'Loading' box")   # CHANGED
            elif elapsed > START_TIMEOUT:
                log(f"[HOP] FAIL: hop never started (widest box seen: {max_w}px)")
                return False
        elif state == "WAIT_LOADING":
            if kind == "loading":
                state = "LOADING"
                log("[HOP] saw 'Loading - please wait.' box")          # CHANGED
        elif state == "LOADING":
            absent = 0 if kind == "loading" else absent + 1
            if absent >= ABSENT_POLLS:
                log("[HOP] 'Loading' box is gone, letting players render...")   # CHANGED
                time.sleep(SETTLE)
                log(f"[HOP] OK in {time.time() - t0:.1f}s")
                return True
        time.sleep(POLL)


def monitor_hop():
    log(f"[MONITOR] watching {STRIP}. Hop by hand. Ctrl+C to stop.")
    last = -99
    while True:
        w = tooltip_box_width(grab(STRIP))
        if abs(w - last) > 3:
            log(f"box width={w:3d} -> {classify_box(w) or 'none'}")
            last = w
        time.sleep(POLL)


def record_hop(seconds=20):
    log(f"[RECORD] {seconds}s. Hop by hand within the next 20 s.")
    time.sleep(2)
    t0, last_w, next_frame, frames = time.time(), -99, 0.0, []
    while time.time() - t0 < seconds:
        now = time.time() - t0
        w = tooltip_box_width(grab(STRIP))
        if abs(w - last_w) > 3:
            log(f"{now:5.1f}s box width={w}")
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
    cv2.imwrite(out("debug_montage.png"), montage)
    log(f"[RECORD] saved {out('debug_montage.png')}")


# =====================================================================================
#  STEP 5 - scouting window: name boxes + NAME CHANGE
# =====================================================================================

def color_mask(hsv, ranges):
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in ranges:
        mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    return mask


def find_entries(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    found = []
    for name, ranges in COLOR_RANGES.items():
        mask = cv2.dilate(color_mask(hsv, ranges), np.ones((3, 3), np.uint8))
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if w >= ENTRY_MIN_W and ENTRY_MIN_H <= h <= ENTRY_MAX_H:
                found.append((x, y, w, h, name))
    return sorted(found, key=lambda b: b[1])


def changed_mask_between(before, after):
    diff = cv2.absdiff(before, after)
    return diff.max(axis=2) > PIXEL_DIFF


def wait_for_name_change(before):
    t0 = time.time()
    while time.time() - t0 < SCOUT_WAIT:
        after = grab(SCOUT_REGION)
        if changed_mask_between(before, after).sum() >= MIN_CHANGED_PIXELS:
            prev, t1 = after, time.time()
            while time.time() - t1 < SCOUT_SETTLE:
                time.sleep(SCOUT_POLL)
                cur = grab(SCOUT_REGION)
                if changed_mask_between(prev, cur).sum() < 5:
                    return cur, True
                prev = cur
            return prev, True
        time.sleep(SCOUT_POLL)
    return before, False


def read_changed_entry(before, after):
    changed = changed_mask_between(before, after)
    entries = find_entries(after)
    best = None
    for (x, y, w, h, color) in entries:
        n = int(changed[y:y + h, x:x + w].sum())
        if n >= MIN_CHANGED_PIXELS and (best is None or n > best[0]):
            best = (n, color, (x, y, w, h))
    if best:
        return best[1], best[2], entries
    return None, None, entries


def save_name_change_debug(before, after, entries, chosen_box, path):
    dbg = after.copy()
    dbg[changed_mask_between(before, after)] = (0, 0, 255)
    for (x, y, w, h, color) in entries:
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (255, 0, 255), 1)
        cv2.putText(dbg, color, (x + 3, y + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    if chosen_box:
        x, y, w, h = chosen_box
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 255, 255), 2)
    cv2.imwrite(path, dbg)


def describe_scout():
    img = grab(SCOUT_REGION)
    cv2.imwrite(out("scout_capture.png"), img)
    entries = find_entries(img)
    dbg = img.copy()
    for (x, y, w, h, name) in entries:
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (255, 0, 255), 1)
        log(f"{name:5s} box x={x} y={y} w={w} h={h}")
    cv2.imwrite(out("debug_scout.png"), dbg)
    log(f"[STEP5] capture size {img.shape[1]}x{img.shape[0]}; boxes top to bottom: {[e[4] for e in entries]}")


def watch_scout():
    log("[WATCH] watching the scouting window. Check players by hand. Ctrl+C to stop.")
    before = grab(SCOUT_REGION)
    while True:
        after, changed = wait_for_name_change(before)
        if changed:
            color, box, entries = read_changed_entry(before, after)
            log(f"[WATCH] name change -> border: {color}")
            save_name_change_debug(before, after, entries, box, out("debug_name_change.png"))
            before = after


# =====================================================================================
#  NEW: record every check (terminal block + CSV row + evidence picture)
# =====================================================================================

def _pad_to_width(img, width):
    """NEW: pads an image with black on the right so two pictures can be stacked."""
    if img.shape[1] >= width:
        return img
    return cv2.copyMakeBorder(img, 0, 0, 0, width - img.shape[1], cv2.BORDER_CONSTANT, value=(0, 0, 0))


def record_check(st, tag, color, scout_box, after, changed_px):
    """NEW: logs ONE completed check: game name, scouting name, match, border color.
    Returns (game_name, scout_name, verdict)."""
    x, y, w, h = scout_box
    scout_crop = after[y:y + h, x:x + w].copy()

    game_name = ocr_text(tag["img"], use_cyan_mask=True)        # name read from the GAME tag
    scout_name = ocr_text(scout_crop)                           # name read from the SCOUTING box
    verdict = compare_names(game_name, scout_name)

    st.total_checked += 1
    st.color_counts[color] = st.color_counts.get(color, 0) + 1

    # ---- terminal block --------------------------------------------------------------
    log("+--------------------------- PLAYER CHECKED ---------------------------")
    log(f"| #{st.total_checked}  (world #{st.worlds_visited})   tag id: {tag['id']}")
    log(f"| name in GAME (above head)  : {game_name or '?'}")
    log(f"| name in SCOUTING window    : {scout_name or '?'}")
    log(f"| names compare              : {verdict}")
    log(f"| border color               : {color.upper()}   (changed pixels in box: {changed_px})")
    log(f"| totals so far              : {st.color_counts}")
    log("+----------------------------------------------------------------------")
    if verdict == "DIFFERENT":
        log("[WARN] The two names look DIFFERENT. Possible wrong player or bad OCR. Check the evidence image.")

    # ---- evidence picture: game tag (top) + scouting box (bottom) -----------------------
    stamp = time.strftime("%Y%m%d_%H%M%S")
    if SAVE_EVIDENCE:
        top = cv2.resize(tag["img"], None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        bot = cv2.resize(scout_crop, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
        wmax = max(top.shape[1], bot.shape[1])
        sheet = np.vstack([_pad_to_width(top, wmax), _pad_to_width(bot, wmax)])
        folder = out("evidence")
        os.makedirs(folder, exist_ok=True)
        cv2.imwrite(os.path.join(folder, f"{stamp}_{tag['id']}_{color}.png"), sheet)

    # ---- CSV row (open checks.csv in Excel) ----------------------------------------------
    new_file = not os.path.exists(CHECKS_CSV)
    try:
        with open(CHECKS_CSV, "a", newline="", encoding="utf-8") as f:
            wr = csv.writer(f)
            if new_file:
                wr.writerow(["time", "world_no", "tag_id", "game_name", "scout_name",
                             "names_compare", "border_color", "changed_pixels"])
            wr.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), st.worlds_visited, tag["id"],
                         game_name, scout_name, verdict, color, changed_px])
    except OSError as e:
        log(f"[WARN] could not write checks.csv: {e}")
    return game_name, scout_name, verdict


# =====================================================================================
#  STEP 6 - the main loop
# =====================================================================================

def remember_tag(tag, color):
    if not SAVE_TAG_CROPS:
        return
    folder = out("checked_tags")
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, f"{tag['id']}_{color}.png"), tag["img"])


def pick_target(tags, st):
    candidates = [t for t in tags
                  if t["id"] not in st.checked
                  and st.attempts.get(t["id"], 0) < MAX_ATTEMPTS_PER_PLAYER]
    if not candidates:
        return None
    return min(candidates, key=lambda t: (st.attempts.get(t["id"], 0), t["box"][1], t["box"][0]))


def do_hop(reason, st):
    log(f"[HOP] >>> going to the next world. Reason: {reason}")   # CHANGED: clearer
    if hop_world():
        st.failed_hops = 0
        st.attempts.clear()
        st.world_assessed = False
        st.hops_without_check += 1
        st.worlds_visited += 1                                    # NEW
        log(f"[HOP] arrived in world #{st.worlds_visited} of this run. "
            f"Total checked so far: {st.total_checked}")          # NEW
        if st.hops_without_check >= MAX_HOPS_WITHOUT_CHECK:
            alert_and_wait(f"{st.hops_without_check} hops in a row without checking anyone "
                           "(tags not detected? crowded/empty worlds?)")
    else:
        st.failed_hops += 1
        log(f"[WARN] hop failed ({st.failed_hops}/{MAX_FAILED_HOPS})")
        if st.failed_hops >= MAX_FAILED_HOPS:
            alert_and_wait(f"{st.failed_hops} failed hops in a row (disconnected? in combat? hotkey?)")


def startup_checks():
    if grab(GAME_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("GAME_REGION looks black at startup")
    if grab(SCOUT_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("SCOUT_REGION looks black at startup (scouting window not visible?)")


def main_loop():
    st = SimpleNamespace(
        checked=set(),
        attempts={},
        failed_hops=0,
        hops_without_check=0,
        no_change_streak=0,
        world_assessed=False,
        worlds_visited=1,         # NEW: counts the world you started in as #1
        total_checked=0,          # NEW: players checked this run
        color_counts={},          # NEW: how many white / red / green so far
    )
    log("[START] running. Ctrl+C or slam the mouse into a screen corner to stop.")
    log(f"[START] rules: hop if players < {MIN_PLAYERS} or > {MAX_PLAYERS}; "
        f"OCR names {'ON' if OCR_ENABLED else 'OFF'}")             # NEW

    while True:
        ensure_screen_alive()
        tags, count = detect_players()
        log(f"[LOOP] {count} player tag(s) on screen | checked list size: {len(st.checked)}")
        for t in tags:                                             # NEW: list what the bot sees
            state = ("ALREADY CHECKED" if t["id"] in st.checked
                     else f"attempts {st.attempts.get(t['id'], 0)}/{MAX_ATTEMPTS_PER_PLAYER}")
            log(f"[SEE]  tag {t['id']} at x={t['box'][0]} y={t['box'][1]}  -> {state}")

        # ---- RULES 1-3: count the people -------------------------------------------
        if not st.world_assessed or RECHECK_COUNT_EVERY_LOOP:
            if count < MIN_PLAYERS:
                do_hop("nobody in this world", st)
                continue
            if count > MAX_PLAYERS:
                do_hop(f"too many players ({count} > {MAX_PLAYERS})", st)
                continue
            st.world_assessed = True
            log(f"[WORLD] {count} player(s) = within the limit, I will check them one by one")   # CHANGED

        if count == 0:
            do_hop("no players visible any more", st)
            continue
        if not tags:
            log("[LOOP] flicker (count says players, last frame shows none) - looking again")   # CHANGED
            time.sleep(0.2)
            continue

        # ---- RULE 4: pick the next person ---------------------------------------------
        target = pick_target(tags, st)
        if target is None:
            do_hop("everyone visible is checked or out of attempts", st)
            continue

        tid = target["id"]
        attempt = st.attempts.get(tid, 0)
        st.attempts[tid] = attempt + 1
        px, py = click_point(target, attempt)
        if not point_in_game(px, py):
            log(f"[SKIP] player {tid}: click point ({px}, {py}) is outside the game view")
            continue

        # ---- RULE 5: double right-click + look for a NAME CHANGE ----------------------
        st.hops_without_check = 0
        game_name_preview = ocr_text(target["img"], use_cyan_mask=True)   # NEW: name before clicking
        log(f"[CLICK] checking '{game_name_preview or '?'}' (tag {tid}) "
            f"attempt {attempt + 1}/{MAX_ATTEMPTS_PER_PLAYER}, double right-click at ({px}, {py})")   # CHANGED
        before = grab(SCOUT_REGION)
        double_right_click(px, py)
        log(f"[WAIT] watching the scouting window for up to {SCOUT_WAIT}s ...")   # NEW
        after, changed = wait_for_name_change(before)

        color, box = None, None
        if changed:
            color, box, entries = read_changed_entry(before, after)
            if color is None:
                log("[WARN] scouting window changed, but no name box contains the change")
                save_name_change_debug(before, after, entries, None,
                                       out(time.strftime("debug_unclear_%H%M%S.png")))

        if color is None:
            st.no_change_streak += 1
            log(f"[RESULT] NO name change for '{game_name_preview or '?'}' (tag {tid}) "
                f"-> moving on ({st.no_change_streak} in a row)")   # CHANGED
            park_mouse(px, py)
            if st.no_change_streak >= MAX_NO_CHANGE_STREAK:
                alert_and_wait(f"{st.no_change_streak} clicks in a row without a name change "
                               "(scouting tool closed? wrong click offset? window moved?)")
            continue

        # ---- RULE 6-8: a name changed inside a box with this border color -------------
        st.no_change_streak = 0
        st.checked.add(tid)
        remember_tag(target, color)

        bx, by, bw, bh = box
        changed_px = int(changed_mask_between(before, after)[by:by + bh, bx:bx + bw].sum())   # NEW
        record_check(st, target, color, box, after, changed_px)       # NEW: the big report block

        if color == "green":
            stamp = time.strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(out(f"target_{stamp}_scout.png"), after)
            cv2.imwrite(out(f"target_{stamp}_game.png"), grab(GAME_REGION))
            alert_and_wait("TARGET FOUND: green border! Bot stopped. The right-click menu is still open "
                           "on the player.")

        log(f"[NEXT] {color} border -> not the target, next player")   # NEW
        park_mouse(px, py)
        time.sleep(CHECK_PAUSE)


# =====================================================================================
#  ENTRY POINT
# =====================================================================================

def alarm_test():
    log("[ALARM-TEST] playing the alarm once and sending a push message...")
    push_notify("[scout bot] alarm test")
    play_alarm_once()
    log("[ALARM-TEST] done")


def main():
    args = sys.argv[1:]

    modes = {
        "--show": live_view, "--step2": preview_tags, "--dry": dry_run, "--clicktest": click_test,
        "--monitor-hop": monitor_hop, "--record-hop": record_hop, "--step5": describe_scout,
        "--watch-scout": watch_scout, "--alarm-test": alarm_test,
        "--ocr-test": ocr_test,                                    # NEW
    }
    for flag, fn in modes.items():
        if flag in args:
            fn()
            return
    if "--hop-once" in args:
        log("Click into RuneLite now. Hopping in 5 s...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)

    try:
        print("Click into RuneLite now. Starting in 5 s (slam the mouse into a corner to abort)...")
        time.sleep(5)
        startup_checks()
        main_loop()
    except pyautogui.FailSafeException:
        log("[STOP] fail-safe triggered (mouse in a corner). Exiting.")
    except Exception as e:
        log(traceback.format_exc())
        alert_and_wait(f"Unexpected error: {type(e).__name__}: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("[STOP] stopped by you (Ctrl+C).")