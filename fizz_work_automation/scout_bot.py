# =====================================================================================
#  scout_bot.py  -  steps 1-6 in ONE file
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
#  MODES (all in this one file):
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
#   python scout_bot.py --alarm-test   test the alarm sound and push notification
# =====================================================================================

import ctypes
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


# =====================================================================================
#  CONFIG - everything you may want to change lives here
# =====================================================================================

# ---- screen regions, (x, y, width, height) in SCREEN pixels --------------------------
GAME_REGION = (38, 90, 515, 335)      # STEP 1: the game viewport (top-left must be its corner)
SCOUT_REGION = (29, 596, 465, 373)    # STEP 5: the scouting window with the name boxes

# Your own name tag, if it ever shows, would be counted/clicked. Give its area in GAME-region
# coordinates (x, y, w, h) to ignore it. None = off (your tag isn't shown right now).
SELF_TAG_REGION = None

# ---- player counting rules (STEP 6) --------------------------------------------------
MAX_PLAYERS = 5                # MORE than this -> hop (exactly 5 is checked)
MIN_PLAYERS = 1                # FEWER than this (i.e. nobody) -> hop
RECHECK_COUNT_EVERY_LOOP = False   # False: count once on arrival. True: re-apply the rule every loop.
COUNT_SAMPLES = 3              # frames used per count (median = ignores flicker)
COUNT_GAP = 0.15               # seconds between those frames

# ---- cyan tag detection (STEP 2) -----------------------------------------------------
CYAN_LOWER = (85, 120, 150)    # HSV lower bound of the tag color
CYAN_UPPER = (98, 255, 255)    # HSV upper bound
MERGE_KERNEL = (9, 3)          # horizontal blur width that merges letters into one name blob
TAG_MIN_W, TAG_MAX_W = 15, 140     # allowed tag width in px (exclusive)
TAG_MIN_H, TAG_MAX_H = 5, 25       # allowed tag height in px (exclusive)
TAG_MIN_PIXELS = 15            # real cyan pixels needed inside a blob (rejects specks)

# ---- clicking (STEP 3) ---------------------------------------------------------------
CLICK_OFFSETS_Y = (15, 22)     # px below the tag's BOTTOM edge: attempt 1, attempt 2, ...
MAX_ATTEMPTS_PER_PLAYER = 2    # tries per player per world (1 = never retry). Uses the offsets above.
RIGHT_CLICKS = 2               # your "double right-click"
MOVE_DURATION = 0.15           # seconds the mouse takes to glide to the target
CLICK_GAP = 0.05               # seconds between the two right-clicks
CLICK_EDGE_MARGIN = 6          # never click closer than this to the viewport edge (stay off the chat/UI)
CHECK_PAUSE = 0.3              # pause after finishing one player

# ---- scouting window / name change (STEP 5) ------------------------------------------
COLOR_RANGES = {               # HSV ranges of the name-box border colors
    "green": [((35, 50, 50), (85, 255, 255))],
    "red":   [((0, 100, 50), (15, 255, 255)), ((165, 100, 50), (180, 255, 255))],
    "white": [((0, 0, 170), (180, 50, 255))],
}
ENTRY_MIN_W = 120              # a name box is at least this wide (px)
ENTRY_MIN_H, ENTRY_MAX_H = 20, 60  # and this tall
SCOUT_WAIT = 3.0               # max seconds to wait for a name change after the clicks
SCOUT_POLL = 0.1               # how often to look at the scouting window
SCOUT_SETTLE = 1.5             # max seconds to wait for the new name to finish drawing
PIXEL_DIFF = 40               # a pixel counts as "changed" if any color channel moved more than this
MIN_CHANGED_PIXELS = 30        # changed pixels needed (inside one name box) to call it a name change

# ---- world hopping (STEP 4) ----------------------------------------------------------
HOP_MODIFIERS = ("ctrl", "shift")  # keys held while pressing the main key
HOP_KEY = "right"                  # main key  (Ctrl+Shift+Right = RuneLite quick-hop next world)
STRIP = (GAME_REGION[0], GAME_REGION[1], 260, 36)  # top-left of the game view, where the black boxes appear
FOCUS_CLICK = None             # optional (x, y) on RuneLite's TITLE BAR to click for focus. Never the game view.
PLEASE_MIN_W = 55              # box narrower than this = nothing; "Please wait..." is ~78 px
LOADING_MIN_W = 105            # box at least this wide = "Loading - please wait." (~129 px)
START_TIMEOUT = 6              # seconds to see ANY box after the hotkey, else the hop didn't start
TOTAL_TIMEOUT = 30             # seconds allowed for one whole hop
ABSENT_POLLS = 3               # polls in a row without the Loading box = it is really gone
SETTLE = 1.0                   # extra wait after loading so players render
POLL = 0.05                    # how often the hop watcher looks (fast: the Loading box can be brief)

# ---- safety limits: crossing one raises the ALARM and pauses the bot -----------------
MAX_FAILED_HOPS = 3            # hops that failed in a row
MAX_NO_CHANGE_STREAK = 10      # clicks in a row with no name change
MAX_HOPS_WITHOUT_CHECK = 60    # hops in a row without clicking a single player
BLACK_SCREEN_MEAN = 3          # average brightness below this = black screen (disconnected session?)

# ---- notification --------------------------------------------------------------------
ALARM_FILE = ""                # path to a .wav (built in) or .mp3/.ogg (needs: pip install pygame). "" = beeps
ALARM_REPEAT_SECONDS = 3       # pause between alarm repeats
ALARM_MAX_PLAY_SECONDS = 10    # cut each playback after this long
RENOTIFY_SECONDS = 300         # re-send the push message this often while waiting for you
DISCORD_WEBHOOK_URL = ""       # optional: Discord channel > Integrations > Webhooks > copy URL
NTFY_TOPIC = ""                # optional: ntfy.sh topic (use a long random name; install the ntfy phone app)

# ---- extras --------------------------------------------------------------------------
SAVE_TAG_CROPS = True          # save each checked player's tag image to ./checked_tags/ (so you can read names)


# =====================================================================================
#  SMALL HELPERS
# =====================================================================================

def out(name):
    """Path of an output file next to this script."""
    return os.path.join(BASE_DIR, name)


def log(msg):
    """Print with a timestamp AND append to scout_log.txt (for reviewing a 24/7 run)."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# =====================================================================================
#  NOTIFICATIONS (alarm sound + optional push message)
# =====================================================================================

def push_notify(message):
    """Optional phone/desktop push via Discord webhook and/or ntfy.sh. Never raises."""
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
    """Plays ALARM_FILE (up to ALARM_MAX_PLAY_SECONDS). Falls back to beeps if that fails."""
    if ALARM_FILE and os.path.exists(ALARM_FILE):
        ext = os.path.splitext(ALARM_FILE)[1].lower()
        try:
            if ext == ".wav":                                   # .wav: built into Windows
                import winsound
                with wave.open(ALARM_FILE, "rb") as w:
                    length = w.getnframes() / float(w.getframerate())
                winsound.PlaySound(ALARM_FILE, winsound.SND_FILENAME | winsound.SND_ASYNC)
                time.sleep(min(length + 0.2, ALARM_MAX_PLAY_SECONDS))
                winsound.PlaySound(None, winsound.SND_PURGE)    # stop if it's longer than the max
                return
            import pygame                                       # .mp3/.ogg: needs pip install pygame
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
    try:                                                        # fallback: 4 beeps
        import winsound
        for _ in range(4):
            winsound.Beep(1300, 250)
            time.sleep(0.1)
    except Exception:
        print("\a", end="", flush=True)


def alert_and_wait(reason):
    """STOPS the bot: sends a push, then repeats the alarm until YOU press Ctrl+C. Never returns."""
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
#  STEP 1 (step1_capture.py) - screen capture
# =====================================================================================

def grab(region):
    """Screenshot of region=(x, y, w, h) as an OpenCV (BGR) image.  [STEP 1 capture_region]"""
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def live_view():
    """STEP 1 as a mode: live window of GAME_REGION. Use it to check the region. Press q to quit."""
    while True:
        cv2.imshow("Game View", grab(GAME_REGION))
        if cv2.waitKey(1) == ord("q"):
            break
    cv2.destroyAllWindows()


def ensure_screen_alive():
    """Unexpected-state check: a black game area usually means the remote session disconnected."""
    if grab(GAME_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("GAME_REGION is black (remote session disconnected? game closed? wrong region?)")


# =====================================================================================
#  STEP 2 (step2_detect_cyan.py) - find the cyan player name tags
# =====================================================================================

def cyan_mask(image):
    """White where a pixel is tag-cyan.  [STEP 2 build_cyan_mask]"""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, np.array(CYAN_LOWER), np.array(CYAN_UPPER))


def _inside(px, py, region):
    x, y, w, h = region
    return x <= px <= x + w and y <= py <= y + h


def find_cyan_name_tags(image):
    """Returns a list of tags: {"id", "box": (x, y, w, h) in game-region coords, "img": crop}.
    [STEP 2 find_cyan_name_tags] plus a per-player "id".

    "id" = hash of the tag's own cyan pixels. The game draws the same name with identical pixels
    wherever the player stands, so the same name always gives the same id. That is how a player
    is recognised again after moving, or in another world (no OCR needed)."""
    mask = cyan_mask(image)
    # NO morphological "open" here: it would erase the 1px-wide letter strokes (step 2 lesson).
    # Wide horizontal dilation glues the letters of one name into one blob.
    merged = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, MERGE_KERNEL))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    tags = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if not (TAG_MIN_W < w < TAG_MAX_W and TAG_MIN_H < h < TAG_MAX_H):
            continue                                            # wrong size for a name tag
        crop_mask = mask[y:y + h, x:x + w]
        if cv2.countNonZero(crop_mask) < TAG_MIN_PIXELS:
            continue                                            # too few real cyan pixels = a speck
        if SELF_TAG_REGION and _inside(x + w // 2, y + h // 2, SELF_TAG_REGION):
            continue                                            # your own tag
        ys, xs = np.nonzero(crop_mask)                          # tight crop around the letters only
        tight = crop_mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        ident = hashlib.md5(tight.tobytes() + str(tight.shape).encode()).hexdigest()[:8]
        tags.append({"id": ident, "box": (x, y, w, h), "img": image[y:y + h, x:x + w].copy()})

    tags.sort(key=lambda t: (t["box"][1], t["box"][0]))         # top to bottom, then left to right
    return tags


def preview_tags():
    """STEP 2 as a mode: shows detected tags and the raw mask. Any key closes."""
    frame = grab(GAME_REGION)
    tags = find_cyan_name_tags(frame)
    dbg = frame.copy()
    for t in tags:
        x, y, w, h = t["box"]
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (0, 255, 0), 1)
        cv2.putText(dbg, t["id"][:4], (x, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
    cv2.imshow("Detected Cyan Tags", dbg)
    cv2.imshow("Raw cyan mask", cyan_mask(frame))               # empty = color range is wrong
    log(f"[STEP2] found {len(tags)} tag(s): {[t['id'] for t in tags]}")
    cv2.waitKey(0)
    cv2.destroyAllWindows()


def detect_players():
    """Counts players robustly. Returns (tags_from_latest_frame, median_count).
    The COUNT decides hop/no-hop (median ignores flicker); the LATEST tags give fresh click positions."""
    frames = []
    for _ in range(COUNT_SAMPLES):
        frames.append(find_cyan_name_tags(grab(GAME_REGION)))
        time.sleep(COUNT_GAP)
    count = int(np.median([len(f) for f in frames]))
    return frames[-1], count


# =====================================================================================
#  STEP 3 (step3_click_simulation.py) - where and how to click
# =====================================================================================

def click_point(tag, attempt):
    """Tag box (game-region coords) -> absolute SCREEN point on the player's body.
    [STEP 3 tag_to_click_point]. Later attempts use a different height (CLICK_OFFSETS_Y)."""
    x, y, w, h = tag["box"]
    offset = CLICK_OFFSETS_Y[min(attempt, len(CLICK_OFFSETS_Y) - 1)]
    return GAME_REGION[0] + x + w // 2, GAME_REGION[1] + y + h + offset


def point_in_game(px, py):
    """True if the point is safely inside the viewport (never click the chat/UI below it)."""
    gx, gy, gw, gh = GAME_REGION
    m = CLICK_EDGE_MARGIN
    return gx + m <= px <= gx + gw - m and gy + m <= py <= gy + gh - m


def double_right_click(px, py):
    """Glide to the point and right-click RIGHT_CLICKS times. [STEP 6 double_right_click]"""
    pyautogui.moveTo(px, py, duration=MOVE_DURATION)
    time.sleep(0.05)
    for _ in range(RIGHT_CLICKS):
        pyautogui.rightClick()
        time.sleep(CLICK_GAP)


def park_mouse(px, py):
    """Move to the viewport corner farthest from the click, so the right-click menu closes."""
    gx, gy, gw, gh = GAME_REGION
    m = 30
    corners = [(gx + m, gy + m), (gx + gw - m, gy + m), (gx + m, gy + gh - m), (gx + gw - m, gy + gh - m)]
    cx, cy = max(corners, key=lambda c: (c[0] - px) ** 2 + (c[1] - py) ** 2)
    pyautogui.moveTo(cx, cy, duration=0.2)
    time.sleep(0.2)


def dry_run():
    """STEP 3 as a mode: detect and show what WOULD happen. No clicks, no hops."""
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
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 1)          # green = tag
        px, py = click_point(t, 0)
        cv2.drawMarker(frame, (px - GAME_REGION[0], py - GAME_REGION[1]),
                       (0, 0, 255), cv2.MARKER_CROSS, 10, 1)                  # red cross = click point
    cv2.imwrite(out("dry_detection.png"), frame)
    log(f"[DRY] saved dry_detection.png. Scouting window boxes right now: "
        f"{[e[4] for e in find_entries(grab(SCOUT_REGION))]}")
    if tags and MIN_PLAYERS <= count <= MAX_PLAYERS:
        px, py = click_point(tags[0], 0)
        pyautogui.moveTo(px, py, duration=0.3)
        log(f"[DRY] mouse moved to ({px}, {py}); no click sent")


def click_test():
    """STEP 3 as a mode: ONE real double right-click on the first player (to prove clicks work)."""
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
#  STEP 4 (step4_hop_world.py) - hop to the next world and wait until it has loaded
# =====================================================================================

# ---- sending keys with SendInput. pyautogui's arrow key did NOT work on your VPS, this does ----
user32 = ctypes.windll.user32
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001     # required for arrow keys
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


class _U(ctypes.Union):            # all three members are needed or sizeof(INPUT) is wrong
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _vk(name):
    """Key name -> Windows virtual-key code. Letters/digits work too (e.g. "h")."""
    if name in VK:
        return VK[name]
    if len(name) == 1:
        return ord(name.upper())
    raise ValueError(f"Unknown key name: {name}")


def _send_key(vk, up=False):
    """One key event with scan code + extended flag for arrows (what a real keyboard sends)."""
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    inp = INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, scan, flags, 0, None)))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_hop_hotkey():
    """Press and release the hop combo (Ctrl+Shift+Right)."""
    seq = [_vk(k) for k in HOP_MODIFIERS] + [_vk(HOP_KEY)]
    try:
        for vk in seq:
            _send_key(vk)
            time.sleep(0.05)
        time.sleep(0.15)                      # hold briefly, like a human
    finally:
        for vk in reversed(seq):              # ALWAYS release, so Ctrl/Shift never stay stuck down
            _send_key(vk, up=True)
            time.sleep(0.05)


def tooltip_box_width(img):
    """Width in px of the black box with white text ("Please wait..." etc.) in img; 0 if none."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    dark = (gray < 25).astype(np.uint8) * 255
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = 0
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w < 40 or not (12 <= h <= 26):     # must be box-shaped and one text line tall
            continue
        box = gray[y:y + h, x:x + w]
        if (box > 200).sum() >= 15 and (box < 25).mean() > 0.6:   # white text inside, mostly black
            best = max(best, w)
    return best


def classify_box(w):
    """Box width -> "loading" (wide), "please" (narrow) or None."""
    if w >= LOADING_MIN_W:
        return "loading"
    if w >= PLEASE_MIN_W:
        return "please"
    return None


def hop_world():
    """Hop and wait until the new world has loaded. Returns True on success.
    Sequence: "Please wait..." -> (login screen) -> "Loading - please wait." -> gone = DONE.
    The Loading box must be SEEN first: the login screen between the two also shows no box."""
    if FOCUS_CLICK:
        pyautogui.click(*FOCUS_CLICK)
        time.sleep(0.3)

    t = time.time()                           # don't start while an old box is still showing
    while classify_box(tooltip_box_width(grab(STRIP))) and time.time() - t < 10:
        time.sleep(POLL)

    log("[HOP] sending hotkey...")
    send_hop_hotkey()
    t0 = time.time()
    state = "WAIT_START"                      # WAIT_START -> WAIT_LOADING -> LOADING -> done
    absent = 0
    max_w = 0                                 # widest box seen (shown in failure messages)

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
            elif kind == "please":
                state = "WAIT_LOADING"
            elif elapsed > START_TIMEOUT:
                log(f"[HOP] FAIL: hop never started (widest box seen: {max_w}px)")
                return False
        elif state == "WAIT_LOADING":
            if kind == "loading":
                state = "LOADING"
        elif state == "LOADING":
            absent = 0 if kind == "loading" else absent + 1
            if absent >= ABSENT_POLLS:
                time.sleep(SETTLE)
                log(f"[HOP] OK in {time.time() - t0:.1f}s")
                return True
        time.sleep(POLL)


def monitor_hop():
    """STEP 4 mode: prints the live box width. Hop by hand and watch the numbers."""
    log(f"[MONITOR] watching {STRIP}. Hop by hand. Ctrl+C to stop.")
    last = -99
    while True:
        w = tooltip_box_width(grab(STRIP))
        if abs(w - last) > 3:
            log(f"box width={w:3d} -> {classify_box(w) or 'none'}")
            last = w
        time.sleep(POLL)


def record_hop(seconds=20):
    """STEP 4 mode: records box widths + a 1 fps screenshot montage while YOU hop by hand."""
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
#  STEP 5 (step5_check_border_color.py) - scouting window: name boxes + NAME CHANGE
# =====================================================================================

def color_mask(hsv, ranges):
    """Union of several HSV ranges (red needs two)."""
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in ranges:
        mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    return mask


def find_entries(img):
    """Box-shaped colored outlines (the name boxes). Returns [(x, y, w, h, color)] top to bottom.
    [STEP 5 find_entries, unchanged]"""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    found = []
    for name, ranges in COLOR_RANGES.items():
        mask = cv2.dilate(color_mask(hsv, ranges), np.ones((3, 3), np.uint8))   # joins broken borders
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if w >= ENTRY_MIN_W and ENTRY_MIN_H <= h <= ENTRY_MAX_H:            # name-box-sized only
                found.append((x, y, w, h, name))
    return sorted(found, key=lambda b: b[1])


def changed_mask_between(before, after):
    """Boolean image: True where a pixel changed noticeably between two scouting-window shots."""
    diff = cv2.absdiff(before, after)
    return diff.max(axis=2) > PIXEL_DIFF


def wait_for_name_change(before):
    """After the clicks: watch the scouting window for a change (up to SCOUT_WAIT seconds).
    Returns (image_after, changed). Waits until the new name stops being redrawn."""
    t0 = time.time()
    while time.time() - t0 < SCOUT_WAIT:
        after = grab(SCOUT_REGION)
        if changed_mask_between(before, after).sum() >= MIN_CHANGED_PIXELS:
            prev, t1 = after, time.time()
            while time.time() - t1 < SCOUT_SETTLE:          # wait until two shots in a row match
                time.sleep(SCOUT_POLL)
                cur = grab(SCOUT_REGION)
                if changed_mask_between(prev, cur).sum() < 5:
                    return cur, True
                prev = cur
            return prev, True
        time.sleep(SCOUT_POLL)
    return before, False


def read_changed_entry(before, after):
    """WHERE did the change happen? Finds the name box holding the most changed pixels.
    Returns (border_color or None, box or None, all_entries)."""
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
    """Debug picture: changed pixels red, every box magenta + its color, the chosen box yellow."""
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
    """STEP 5 as a mode: list the name boxes + colors the script sees right now."""
    img = grab(SCOUT_REGION)
    cv2.imwrite(out("scout_capture.png"), img)              # RAW capture: open this first
    entries = find_entries(img)
    dbg = img.copy()
    for (x, y, w, h, name) in entries:
        cv2.rectangle(dbg, (x, y), (x + w, y + h), (255, 0, 255), 1)
        log(f"{name:5s} box x={x} y={y} w={w} h={h}")
    cv2.imwrite(out("debug_scout.png"), dbg)
    log(f"[STEP5] capture size {img.shape[1]}x{img.shape[0]}; boxes top to bottom: {[e[4] for e in entries]}")


def watch_scout():
    """STEP 5 mode: right-click players BY HAND; prints each name change and which border color."""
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
#  STEP 6 (step6_detection_loop.py) - the main loop that ties everything together
# =====================================================================================

def remember_tag(tag, color):
    """Save the player's tag image (with the result color in the file name) so you can read names."""
    if not SAVE_TAG_CROPS:
        return
    folder = out("checked_tags")
    os.makedirs(folder, exist_ok=True)
    cv2.imwrite(os.path.join(folder, f"{tag['id']}_{color}.png"), tag["img"])


def pick_target(tags, st):
    """Next player to check: not checked, not out of attempts. Fewest attempts first (a player who
    failed once waits behind everybody else), then top-most on screen."""
    candidates = [t for t in tags
                  if t["id"] not in st.checked
                  and st.attempts.get(t["id"], 0) < MAX_ATTEMPTS_PER_PLAYER]
    if not candidates:
        return None
    return min(candidates, key=lambda t: (st.attempts.get(t["id"], 0), t["box"][1], t["box"][0]))


def do_hop(reason, st):
    """Hop, update the counters, raise the alarm if hops keep failing / nobody is ever checked."""
    log(f"[HOP] reason: {reason}")
    if hop_world():
        st.failed_hops = 0
        st.attempts.clear()              # attempts are per world; the CHECKED list is kept forever
        st.world_assessed = False        # the new world gets counted again
        st.hops_without_check += 1
        if st.hops_without_check >= MAX_HOPS_WITHOUT_CHECK:
            alert_and_wait(f"{st.hops_without_check} hops in a row without checking anyone "
                           "(tags not detected? crowded/empty worlds?)")
    else:
        st.failed_hops += 1
        log(f"[WARN] hop failed ({st.failed_hops}/{MAX_FAILED_HOPS})")
        if st.failed_hops >= MAX_FAILED_HOPS:
            alert_and_wait(f"{st.failed_hops} failed hops in a row (disconnected? in combat? hotkey?)")


def startup_checks():
    """Unexpected-state checks before the loop starts."""
    if grab(GAME_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("GAME_REGION looks black at startup")
    if grab(SCOUT_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("SCOUT_REGION looks black at startup (scouting window not visible?)")


def main_loop():
    st = SimpleNamespace(
        checked=set(),            # ids of players already checked (kept across worlds)
        attempts={},              # id -> tries in the CURRENT world
        failed_hops=0,            # consecutive failed hops
        hops_without_check=0,     # consecutive hops with no player clicked
        no_change_streak=0,       # consecutive clicks without a name change
        world_assessed=False,     # True once this world passed the player-count rule
    )
    log("[START] running. Ctrl+C or slam the mouse into a screen corner to stop.")

    while True:
        ensure_screen_alive()
        tags, count = detect_players()
        log(f"[LOOP] {count} player tag(s) | checked list: {len(st.checked)}")

        # ---- RULES 1-3: count the people -------------------------------------------
        if not st.world_assessed or RECHECK_COUNT_EVERY_LOOP:
            if count < MIN_PLAYERS:
                do_hop("nobody in this world", st)
                continue
            if count > MAX_PLAYERS:
                do_hop(f"too many players ({count} > {MAX_PLAYERS})", st)
                continue
            st.world_assessed = True
            log(f"[WORLD] {count} player(s): OK, checking them")

        if count == 0:                                   # everyone walked out of view
            do_hop("no players visible any more", st)
            continue
        if not tags:                                     # flicker: median says players, last frame none
            time.sleep(0.2)
            continue

        # ---- RULE 4: pick the next person (list re-built every loop: players move) ----
        target = pick_target(tags, st)
        if target is None:
            do_hop("everyone visible is checked or skipped", st)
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
        log(f"[CLICK] player {tid} attempt {attempt + 1}/{MAX_ATTEMPTS_PER_PLAYER} at ({px}, {py})")
        before = grab(SCOUT_REGION)                      # scouting window BEFORE the click
        double_right_click(px, py)
        after, changed = wait_for_name_change(before)

        color = None
        if changed:
            color, box, entries = read_changed_entry(before, after)
            if color is None:                            # window changed but not inside a name box
                log("[WARN] scouting window changed, but no name box contains the change")
                save_name_change_debug(before, after, entries, None,
                                       out(time.strftime("debug_unclear_%H%M%S.png")))

        if color is None:                                # RULE: no name change -> next person
            st.no_change_streak += 1
            log(f"[RESULT] no name change ({st.no_change_streak} in a row)")
            park_mouse(px, py)
            if st.no_change_streak >= MAX_NO_CHANGE_STREAK:
                alert_and_wait(f"{st.no_change_streak} clicks in a row without a name change "
                               "(scouting tool closed? wrong click offset? window moved?)")
            continue

        # ---- RULE 6-8: a name changed inside a box with this border color -------------
        st.no_change_streak = 0
        st.checked.add(tid)                              # never check this player again
        remember_tag(target, color)
        log(f"[RESULT] name changed, border = {color.upper()} -> player {tid} added to checked list")

        if color == "green":                             # TARGET: save evidence and STOP
            stamp = time.strftime("%Y%m%d_%H%M%S")
            cv2.imwrite(out(f"target_{stamp}_scout.png"), after)
            cv2.imwrite(out(f"target_{stamp}_game.png"), grab(GAME_REGION))
            alert_and_wait("TARGET FOUND: green border! Bot stopped. The right-click menu is still open "
                           "on the player.")             # never returns; Ctrl+C to stop

        park_mouse(px, py)                               # white / red -> close the menu, next person
        time.sleep(CHECK_PAUSE)


# =====================================================================================
#  ENTRY POINT
# =====================================================================================

def alarm_test():
    """Plays the alarm once and sends a push message."""
    log("[ALARM-TEST] playing the alarm once and sending a push message...")
    push_notify("[scout bot] alarm test")
    play_alarm_once()
    log("[ALARM-TEST] done")


def main():
    args = sys.argv[1:]

    # --- debug modes: errors show a normal traceback (no alarm) ---
    modes = {
        "--show": live_view, "--step2": preview_tags, "--dry": dry_run, "--clicktest": click_test,
        "--monitor-hop": monitor_hop, "--record-hop": record_hop, "--step5": describe_scout,
        "--watch-scout": watch_scout, "--alarm-test": alarm_test,
    }
    for flag, fn in modes.items():
        if flag in args:
            fn()
            return
    if "--hop-once" in args:
        log("Click into RuneLite now. Hopping in 5 s...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)

    # --- the real loop: any crash raises the alarm ---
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