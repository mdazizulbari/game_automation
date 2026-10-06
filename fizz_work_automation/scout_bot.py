# =====================================================================================
#  scout_bot.py  -  steps 1-6 in ONE file   (VERSION 4: stacked players + fixed OCR)
#
#  What is new in version 4 (marked "# V4:" in the code):
#   * The right-click menu is now read from a bigger area centered on the click, and with a
#     text-color filter (menu text is always pure bright colors), so ALL people in it are read.
#   * The scouting window boxes have TWO lines (label + name). Now the LAST line is read as the name.
#   * Stacked players (many people standing on one tile = ONE tag on screen): after the double
#     right-click, the menu gives every person's name + level, the scouting window changes for
#     several boxes at once, and each box is matched to its menu entry (by name, else by order).
#   * Any GREEN box inside a stack triggers the alarm, and the alarm names the right person.
#   * New test mode:  --menu-test
#
#  Output files: ONLY scout_log.txt (everything printed in the terminal is appended there).
#
#  REQUIREMENTS (Windows only: the script uses ctypes.windll and winsound)
#   Python 3.10+  https://www.python.org/downloads/   (tick "Add python.exe to PATH")
#   Tesseract OCR (program):   winget install --id UB-Mannheim.TesseractOCR -e
#   Python packages:           python -m pip install opencv-python numpy pyautogui pytesseract pillow
#   Optional (mp3 alarm only): python -m pip install pygame        (a .wav alarm needs nothing extra)
#
#  MODES:
#   python scout_bot.py                real loop (5 s countdown first)
#   python scout_bot.py --show         STEP 1  live view of GAME_REGION (press q to quit)
#   python scout_bot.py --step2        STEP 2  show detected cyan tags + mask (any key closes)
#   python scout_bot.py --dry          STEP 3  detect + show click points, NO clicks, NO hops
#   python scout_bot.py --clicktest    STEP 3  one real double right-click on the first player
#   python scout_bot.py --hop-once     STEP 4  hop one world and report OK/FAIL
#   python scout_bot.py --monitor-hop  STEP 4  live width of the "please wait" box
#   python scout_bot.py --record-hop   STEP 4  record a hop you do by hand (prints box widths)
#   python scout_bot.py --step5        STEP 5  list the scouting window's boxes + colors
#   python scout_bot.py --watch-scout  STEP 5  click players by hand; prints name changes + color
#   python scout_bot.py --ocr-test     test name reading (tags, scouting boxes, menu at the mouse)
#   python scout_bot.py --menu-test    V4: right-click a player/stack by hand, parse the menu
#   python scout_bot.py --alarm-test   test the alarm sound and push notification
# =====================================================================================

import ctypes
import hashlib
import json
import os
import re
import sys
import time
import traceback
import difflib
import urllib.request
import wave
from ctypes import wintypes
from types import SimpleNamespace

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True   # slam the mouse into a screen corner = emergency stop

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "scout_log.txt")      # the ONLY file this script writes
                                                         # (plus ocr_debug_*.png if you switch on DEBUG_SAVE_OCR_IMAGES)


# =====================================================================================
#  CONFIG
# =====================================================================================

# ---- screen regions, (x, y, width, height) in SCREEN pixels --------------------------
GAME_REGION = (38, 90, 515, 335)
SCOUT_REGION = (29, 596, 465, 373)
SELF_TAG_REGION = None

# ---- player counting rules (STEP 6) --------------------------------------------------
MAX_PLAYERS = 5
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

# ---- name reading (OCR) --------------------------------------------------------------
OCR_ENABLED = True
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
NAME_MATCH_RATIO = 0.6

# V4: right-click menu reading.
# The OSRS menu is drawn roughly CENTERED on the mouse and goes DOWN, and it gets taller with every
# person in a stack (about 75 px per person). Offsets are relative to the click point, screen pixels.
# (left offset, top offset, width, height)
MENU_BOX = (-190, -40, 380, 400)
MENU_SCALE = 3                  # upscale factor before OCR
MENU_TEXT_THRESHOLD = 225       # menu text is pure bright colors (max channel ~255). Lower it if text is missed,
                                # raise it if scenery noise appears (see DEBUG_SAVE_OCR_IMAGES)
MENU_RENDER_WAIT = 0.25         # seconds to let the menu draw before reading it
MENU_READ_RETRIES = 2
DEBUG_SAVE_OCR_IMAGES = False   # True = saves ocr_debug_menu.png / ocr_debug_scout.png (what Tesseract sees)


# =====================================================================================
#  SMALL HELPERS
# =====================================================================================

def log(msg):
    """Print with a timestamp AND append to scout_log.txt."""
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
#  NAME READING (OCR)
# =====================================================================================

_ocr_warned = False


def ocr_status():
    """Tells you at startup whether name reading works. Returns True/False."""
    if not OCR_ENABLED:
        log("[OCR] switched OFF in the config. Names/levels will show '?'.")
        return False
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        log(f"[OCR] READY (Tesseract {pytesseract.get_tesseract_version()}). Names and levels can be read.")
        return True
    except Exception as e:
        log(f"[OCR] NOT WORKING -> names and levels will show '?'   ({type(e).__name__}: {e})")
        log("[OCR] FIX: install Tesseract (winget install --id UB-Mannheim.TesseractOCR -e), "
            "run 'python -m pip install pytesseract', and check TESSERACT_CMD in the config.")
        return False


def _ocr_raw(img, use_cyan_mask=False, psm=7, scale=4, bright_thresh=None, debug_name=None):
    """V4: core OCR. Returns the text WITH line breaks ('' if OCR is off/missing/unreadable).
    bright_thresh: keep only pixels whose brightest color channel >= this value (used for the menu,
    whose text is always a pure bright color on a dark box)."""
    global _ocr_warned
    if not OCR_ENABLED:
        return ""
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        if use_cyan_mask:
            gray = cyan_mask(img)
        elif bright_thresh is not None:
            gray = (img.max(axis=2) >= bright_thresh).astype(np.uint8) * 255
        else:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        if bright_thresh is not None:
            _, th = cv2.threshold(gray, 128, 255, cv2.THRESH_BINARY)
            th = 255 - th                                      # text is white on black here -> black on white
        else:
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            if th.mean() < 127:                                # tesseract likes dark text on white
                th = 255 - th
        th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        if DEBUG_SAVE_OCR_IMAGES and debug_name:
            cv2.imwrite(os.path.join(BASE_DIR, f"ocr_debug_{debug_name}.png"), th)
        return pytesseract.image_to_string(
            th, config=f"--psm {psm} -c tessedit_char_whitelist="
                       "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-()\\ ")
    except Exception as e:
        if not _ocr_warned:
            log(f"[OCR] read failed ({type(e).__name__}: {e}). Names will show '?'.")
            _ocr_warned = True
        return ""


def ocr_text(img, use_cyan_mask=False, psm=7):
    """Reads text in a small image as ONE line. Returns '' if unreadable."""
    return " ".join(_ocr_raw(img, use_cyan_mask=use_cyan_mask, psm=psm).split())


def norm_name(s):
    return "".join(ch for ch in s.lower() if ch.isalnum())


def compare_names(a, b):
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return "unknown"
    return "MATCH" if difflib.SequenceMatcher(None, a, b).ratio() >= NAME_MATCH_RATIO else "DIFFERENT"


# ---- V4: scouting window name -------------------------------------------------------

def read_scout_name(img, box):
    """V4: each scouting box has TWO lines: a label ('SHADOW TBOW', 'No good items', 'IN LEECHLIST!')
    and under it the player name. So we read the box as several lines and keep the LAST one."""
    x, y, w, h = box
    inner = img[y + 3:y + h - 3, x + 3:x + w - 6]
    if inner.size == 0:
        return ""
    raw = _ocr_raw(inner, psm=6, debug_name="scout")
    lines = [" ".join(l.split()) for l in raw.splitlines() if l.strip()]
    lines = [l for l in lines if norm_name(l)]
    return lines[-1] if lines else ""


# ---- V4: right-click menu -----------------------------------------------------------

_MENU_RE = re.compile(
    r"(?:Walk\s*here|Follow|Trade\s*with|Lookup|Investigate|Report)\s*(.+?)\s*\(\s*level\W{0,3}(\d{1,3})", re.I)


def parse_menu_text(raw):
    """V4: turns the OCR text of the menu into [{'name':..., 'level':...}, ...] in menu order (top to bottom).
    Every person has 5-6 lines in the menu; we keep each person once."""
    players = []
    for line in raw.splitlines():
        m = _MENU_RE.search(line)
        if not m:
            continue
        name = m.group(1).strip(" _-")
        level = int(m.group(2))
        key = norm_name(name)
        if not key:
            continue
        same = False
        for p in players:
            k2 = norm_name(p["name"])
            if k2 == key or (p["level"] == level and difflib.SequenceMatcher(None, k2, key).ratio() >= 0.8):
                same = True
                break
        if not same:
            players.append({"name": name, "level": level})
    return players


def read_menu(px, py, retries=None):
    """V4: reads the open right-click menu around the click point.
    Returns (players, raw_one_line). players = [{'name', 'level'}, ...] top to bottom."""
    retries = MENU_READ_RETRIES if retries is None else retries
    sw, sh = pyautogui.size()
    x0 = max(0, px + MENU_BOX[0])
    y0 = max(0, py + MENU_BOX[1])
    w = min(MENU_BOX[2], sw - x0)
    h = min(MENU_BOX[3], sh - y0)
    players, raw = [], ""
    for _ in range(retries + 1):
        raw = _ocr_raw(grab((x0, y0, w, h)), psm=6, scale=MENU_SCALE,
                       bright_thresh=MENU_TEXT_THRESHOLD, debug_name="menu")
        players = parse_menu_text(raw)
        if players or not raw.strip():
            break
        time.sleep(0.3)
    return players, " | ".join(l.strip() for l in raw.splitlines() if l.strip())


def describe_menu(players, raw):
    if players:
        return f"{len(players)} person(s): " + "  |  ".join(
            f"{i + 1}. {p['name']} (lvl {p['level']})" for i, p in enumerate(players))
    return f"could not read any person (raw OCR: '{raw[:200]}')"


def ocr_test():
    """Shows what OCR reads from the tags, the scouting boxes, and (if open) the right-click menu."""
    ocr_status()
    tags = find_cyan_name_tags(grab(GAME_REGION))
    log(f"[OCR-TEST] {len(tags)} game tag(s):")
    for t in tags:
        log(f"   id {t['id']}  OCR reads: '{ocr_text(t['img'], True) or '?'}'")
    scout = grab(SCOUT_REGION)
    entries = find_entries(scout)
    log(f"[OCR-TEST] {len(entries)} scouting box(es):")
    for (x, y, w, h, color) in entries:
        log(f"   {color:5s} box name reads: '{read_scout_name(scout, (x, y, w, h)) or '?'}'")
    px, py = pyautogui.position()
    players, raw = read_menu(px, py, retries=0)
    log(f"[OCR-TEST] menu around the mouse ({px},{py}): {describe_menu(players, raw)}")
    log("[OCR-TEST] For the menu use:  python scout_bot.py --menu-test")


def menu_test():
    """V4: right-click a player (or a stack) by hand within 8 s, keep the mouse still, and see how the menu parses."""
    ocr_status()
    log("[MENU-TEST] In 8 s I read the menu around the mouse. Right-click a player/stack in the game NOW "
        "and do not move the mouse.")
    time.sleep(8)
    px, py = pyautogui.position()
    players, raw = read_menu(px, py)
    log(f"[MENU-TEST] mouse at ({px},{py}): {describe_menu(players, raw)}")
    if DEBUG_SAVE_OCR_IMAGES:
        log("[MENU-TEST] saved what Tesseract saw to ocr_debug_menu.png")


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
    cv2.imshow("Detected Cyan Tags", dbg)          # a window only, nothing is saved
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
    for t in tags:
        px, py = click_point(t, 0)
        log(f"[DRY] tag {t['id']} name OCR '{ocr_text(t['img'], True) or '?'}' box={t['box']} "
            f"-> would click ({px}, {py})")
    log(f"[DRY] Scouting window boxes right now: {[e[4] for e in find_entries(grab(SCOUT_REGION))]}")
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
    time.sleep(MENU_RENDER_WAIT)
    players, raw = read_menu(px, py)
    log(f"[CLICKTEST] menu: {describe_menu(players, raw)}")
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
                log("[HOP] saw 'Loading - please wait.' box")
            elif kind == "please":
                state = "WAIT_LOADING"
                log("[HOP] saw 'Please wait...' box, waiting for 'Loading' box")
            elif elapsed > START_TIMEOUT:
                log(f"[HOP] FAIL: hop never started (widest box seen: {max_w}px)")
                return False
        elif state == "WAIT_LOADING":
            if kind == "loading":
                state = "LOADING"
                log("[HOP] saw 'Loading - please wait.' box")
        elif state == "LOADING":
            absent = 0 if kind == "loading" else absent + 1
            if absent >= ABSENT_POLLS:
                log("[HOP] 'Loading' box is gone, letting players render...")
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
    t0, last_w = time.time(), -99
    while time.time() - t0 < seconds:
        w = tooltip_box_width(grab(STRIP))
        if abs(w - last_w) > 3:
            log(f"{time.time() - t0:5.1f}s box width={w}")
            last_w = w
        time.sleep(POLL)
    log("[RECORD] done")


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


def _overlap_ratio(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    return (ix * iy) / float(min(aw * ah, bw * bh) or 1)


def read_changed_entries(before, after):
    """V4: returns ALL scouting boxes that changed, top to bottom: [(changed_pixels, color, (x,y,w,h)), ...].
    One box = one person. A stack of 3 people changes 3 boxes at once."""
    changed = changed_mask_between(before, after)
    cands = []
    for (x, y, w, h, color) in find_entries(after):
        n = int(changed[y:y + h, x:x + w].sum())
        if n >= MIN_CHANGED_PIXELS:
            cands.append((n, color, (x, y, w, h)))
    cands.sort(key=lambda c: -c[0])
    kept = []
    for c in cands:                                   # drop duplicates (same box found by two color masks)
        if all(_overlap_ratio(c[2], k[2]) < 0.5 for k in kept):
            kept.append(c)
    return sorted(kept, key=lambda c: c[2][1])


def describe_scout():
    img = grab(SCOUT_REGION)
    entries = find_entries(img)
    for (x, y, w, h, name) in entries:
        log(f"{name:5s} box x={x} y={y} w={w} h={h}  name: '{read_scout_name(img, (x, y, w, h)) or '?'}'")
    log(f"[STEP5] capture size {img.shape[1]}x{img.shape[0]}; boxes top to bottom: {[e[4] for e in entries]}")


def watch_scout():
    log("[WATCH] watching the scouting window. Check players by hand. Ctrl+C to stop.")
    before = grab(SCOUT_REGION)
    while True:
        after, changed = wait_for_name_change(before)
        if changed:
            items = read_changed_entries(before, after)
            log("[WATCH] name change -> " + ", ".join(
                f"{c.upper()}: '{read_scout_name(after, b) or '?'}'" for (_, c, b) in items))
            before = after


# =====================================================================================
#  V4: MATCHING scouting boxes <-> menu entries, and the CHECK REPORT
# =====================================================================================

def pair_results(menu_players, scout_items):
    """V4: for every changed scouting box find the person in the right-click menu.
    1) best name similarity (>= NAME_MATCH_RATIO), 2) leftovers paired by ORDER if the counts are equal.
    Returns a list of dicts, one per scouting box (top to bottom)."""
    assign = {}                                           # scout index -> (menu index, how)
    used = set()
    pairs = []
    for si, s in enumerate(scout_items):
        for mi, m in enumerate(menu_players):
            a, b = norm_name(s["name"]), norm_name(m["name"])
            if a and b:
                pairs.append((difflib.SequenceMatcher(None, a, b).ratio(), si, mi))
    pairs.sort(reverse=True)
    for ratio, si, mi in pairs:
        if ratio < NAME_MATCH_RATIO:
            break
        if si in assign or mi in used:
            continue
        assign[si] = (mi, "MATCH")
        used.add(mi)
    left_s = [i for i in range(len(scout_items)) if i not in assign]
    left_m = [i for i in range(len(menu_players)) if i not in used]
    if left_s and len(left_s) == len(left_m):
        for si, mi in zip(left_s, left_m):
            assign[si] = (mi, "BY ORDER")
            used.add(mi)

    results = []
    for si, s in enumerate(scout_items):
        mi, how = assign.get(si, (None, "NO MENU ENTRY"))
        results.append({
            "color": s["color"],
            "scout_name": s["name"],
            "menu_index": mi,
            "menu_name": menu_players[mi]["name"] if mi is not None else "",
            "level": menu_players[mi]["level"] if mi is not None else None,
            "how": how,
        })
    return results


def result_name(r, fallback=""):
    return r["menu_name"] or r["scout_name"] or fallback or "?"


def record_check(st, tag, tag_name, menu_players, results):
    """V4: prints ALL info as a block (one line per person for stacks)."""
    st.total_checked += len(results)
    for r in results:
        st.color_counts[r["color"]] = st.color_counts.get(r["color"], 0) + 1

    log("+--------------------------- PLAYER(S) CHECKED ---------------------------")
    log(f"| world #{st.worlds_visited}   tag id: {tag['id']}   name read from head tag: {tag_name or '?'}")
    log(f"| people in the right-click menu: {len(menu_players)}   |   scouting boxes changed: {len(results)}")
    for i, r in enumerate(results, 1):
        lvl = r["level"] if r["level"] is not None else "?"
        log(f"| {i}) {r['color'].upper():5s} | menu: {r['menu_name'] or '?'} (lvl {lvl}) "
            f"| scouting: {r['scout_name'] or '?'} | pairing: {r['how']}")
    used = {r["menu_index"] for r in results if r["menu_index"] is not None}
    missing = [p["name"] for i, p in enumerate(menu_players) if i not in used]
    if missing:
        log(f"| in the menu but NO scouting change: {missing}")
    log(f"| totals so far: {st.color_counts}   (people checked: {st.total_checked})")
    log("+--------------------------------------------------------------------------")
    if menu_players and len(menu_players) != len(results):
        log(f"[WARN] menu shows {len(menu_players)} people but {len(results)} scouting box(es) changed "
            "(already-scouted names don't change the window; or OCR missed someone)")
    if not menu_players:
        log("[WARN] could not read the right-click menu (levels unknown). Try --menu-test and DEBUG_SAVE_OCR_IMAGES.")


# =====================================================================================
#  STEP 6 - the main loop
# =====================================================================================

def pick_target(tags, st):
    candidates = [t for t in tags
                  if t["id"] not in st.checked
                  and st.attempts.get(t["id"], 0) < MAX_ATTEMPTS_PER_PLAYER]
    if not candidates:
        return None
    return min(candidates, key=lambda t: (st.attempts.get(t["id"], 0), t["box"][1], t["box"][0]))


def do_hop(reason, st):
    log(f"[HOP] >>> going to the next world. Reason: {reason}")
    if hop_world():
        st.failed_hops = 0
        st.attempts.clear()
        st.world_assessed = False
        st.hops_without_check += 1
        st.worlds_visited += 1
        log(f"[HOP] arrived in world #{st.worlds_visited} of this run. Total checked so far: {st.total_checked}")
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
    ocr_status()


def main_loop():
    st = SimpleNamespace(
        checked=set(),
        attempts={},
        failed_hops=0,
        hops_without_check=0,
        no_change_streak=0,
        world_assessed=False,
        worlds_visited=1,
        total_checked=0,
        color_counts={},
    )
    log("[START] running. Ctrl+C or slam the mouse into a screen corner to stop.")
    log(f"[START] rules: hop if players < {MIN_PLAYERS} or > {MAX_PLAYERS}")

    while True:
        ensure_screen_alive()
        tags, count = detect_players()
        log(f"[LOOP] {count} player tag(s) on screen | checked list size: {len(st.checked)}")
        for t in tags:
            state = ("ALREADY CHECKED" if t["id"] in st.checked
                     else f"attempts {st.attempts.get(t['id'], 0)}/{MAX_ATTEMPTS_PER_PLAYER}")
            log(f"[SEE]  tag {t['id']} at x={t['box'][0]} y={t['box'][1]}  -> {state}")

        if not st.world_assessed or RECHECK_COUNT_EVERY_LOOP:
            if count < MIN_PLAYERS:
                do_hop("nobody in this world", st)
                continue
            if count > MAX_PLAYERS:
                do_hop(f"too many players ({count} > {MAX_PLAYERS})", st)
                continue
            st.world_assessed = True
            log(f"[WORLD] {count} player(s) = within the limit, I will check them one by one")

        if count == 0:
            do_hop("no players visible any more", st)
            continue
        if not tags:
            log("[LOOP] flicker (count says players, last frame shows none) - looking again")
            time.sleep(0.2)
            continue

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

        st.hops_without_check = 0
        tag_name = ocr_text(target["img"], use_cyan_mask=True)
        log(f"[CLICK] checking '{tag_name or '?'}' (tag {tid}) "
            f"attempt {attempt + 1}/{MAX_ATTEMPTS_PER_PLAYER}, double right-click at ({px}, {py})")
        before = grab(SCOUT_REGION)
        double_right_click(px, py)

        # V4: read the menu right away (everybody standing on this tile is listed in it)
        time.sleep(MENU_RENDER_WAIT)
        menu_players, menu_raw = read_menu(px, py)
        log(f"[MENU] {describe_menu(menu_players, menu_raw)}")

        log(f"[WAIT] watching the scouting window for up to {SCOUT_WAIT}s ...")
        after, changed = wait_for_name_change(before)

        changed_items = read_changed_entries(before, after) if changed else []
        if changed and not changed_items:
            log("[WARN] scouting window changed, but no name box contains the change")

        if not changed_items:
            st.no_change_streak += 1
            log(f"[RESULT] NO name change for '{tag_name or '?'}' (tag {tid}) "
                f"-> moving on ({st.no_change_streak} in a row)")
            park_mouse(px, py)
            if st.no_change_streak >= MAX_NO_CHANGE_STREAK:
                alert_and_wait(f"{st.no_change_streak} clicks in a row without a name change "
                               "(scouting tool closed? wrong click offset? window moved?)")
            continue

        st.no_change_streak = 0
        st.checked.add(tid)

        scout_items = [{"color": c, "box": b, "name": read_scout_name(after, b)} for (_, c, b) in changed_items]
        results = pair_results(menu_players, scout_items)
        record_check(st, target, tag_name, menu_players, results)

        greens = [r for r in results if r["color"] == "green"]
        if greens:
            log("*" * 70)
            for r in greens:
                lvl = r["level"] if r["level"] is not None else "? (not read - the menu is open, look at it)"
                log(f"*** TARGET FOUND (GREEN): {result_name(r, tag_name)}   LEVEL: {lvl}")
            if len(results) > 1:
                log(f"*** (this was a stack of {len(results)}; others: "
                    f"{[(result_name(r), r['color']) for r in results if r['color'] != 'green']})")
            log("*" * 70)
            who = ", ".join(f"{result_name(r, tag_name)} (level {r['level'] if r['level'] is not None else '?'})"
                            for r in greens)
            alert_and_wait(f"TARGET FOUND: {who} - green border! Bot stopped. "
                           "The right-click menu is still open on the player(s).")

        log(f"[NEXT] colors {[r['color'] for r in results]} -> not the target, next player")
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
        "--watch-scout": watch_scout, "--alarm-test": alarm_test, "--ocr-test": ocr_test,
        "--menu-test": menu_test,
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