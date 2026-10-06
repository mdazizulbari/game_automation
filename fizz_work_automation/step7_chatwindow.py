# =====================================================================================
#  scout_chat.py  -  STEP 7 (test file)   VERSION 1
#  "Greet the green player in the game chat, then wait for ANY reply -> only then alarm"
# =====================================================================================
#
#  >>> NOTE TO ANY AI ASSISTANT READING THIS FILE <<<
#  This header is the memory of this file. The user often pastes ONLY this file. Rules for every new version:
#    1. Bump the version (title + VERSION below) and add a CHANGELOG line.
#    2. Add each new user requirement/decision below. Mark changed code with  "# V<n>:".
#    3. Return the COMPLETE file, syntax-check it, and say honestly what you could NOT test
#       (you cannot see the user's screen/game).
#    4. Every tunable value goes into CONFIG and must work with  --set NAME=VALUE.
#    5. Keep full debug lines in the FILE log, keep the terminal readable. Never delete this header.
#
# -------------------------------------------------------------------------------------
#  PROJECT CONTEXT (short)
# -------------------------------------------------------------------------------------
#  Main program: scout_bot.py (v6+). A Windows screen-reading bot for RuneLite (Old School RuneScape) on a VPS
#  the user cannot change, so it only uses SCREEN PIXELS (pyautogui, OpenCV, Tesseract OCR, SendInput).
#  It counts cyan name tags, double-right-clicks players, reads the "Scouting by Louten" plugin window
#  (box border GREEN = target, WHITE/RED = not), hops worlds, runs 24/7 on several PCs.
#  Currently on GREEN the main bot raises an alarm and stops. THIS FILE adds the next step.
#
# -------------------------------------------------------------------------------------
#  STEP 7 REQUIREMENTS (from the user, keep them working)
# -------------------------------------------------------------------------------------
#   * Calculate the coordinates of the CHAT TYPING LINE and the CHAT MESSAGE AREA (see CONFIG, they are
#     RELATIVE to GAME_REGION so that moving the window only needs GAME_REGION to change).
#   * When a GREEN player is found: type ONE greeting in the game chat with <name> = the player's name.
#   * A DIFFERENT greeting every time. The list is in GREETINGS. The script REMEMBERS which one it used last
#     (file logs/chat_state.json, git-ignored with the other logs) so the next green player gets the next one,
#     even after the program was restarted. MESSAGE_ORDER = "sequential" (default) or "shuffle".
#   * Typing must look human-ish: random delay before typing, random time between keys, occasional longer
#     pauses, small random typos that are corrected, random delay before pressing Enter.
#   * After sending, WATCH the chat message area. Only when someone REPLIES -> ALARM. Finding green alone
#     must NOT alarm any more (main bot change, see INTEGRATION).
#   * The user wants to test the messaging here in a SEPARATE file first, then merge it into scout_bot.py.
#   * No images saved, everything printed in the terminal; debug lines go into the shared log file.
#
# -------------------------------------------------------------------------------------
#  INTEGRATION INTO scout_bot.py (do this only after the tests below work)
# -------------------------------------------------------------------------------------
#   In main_loop, where the green target is handled (currently  alert_and_wait("TARGET FOUND ...")):
#       from scout_chat import greet_and_wait
#       res = greet_and_wait(result_name(greens[0], tag_name))
#       if res["result"] == "replied":      alert_and_wait("REPLY from " + res["reply"])
#       elif res["result"] == "send_failed": alert_and_wait("green found but could NOT type the greeting")
#       else:                                # "no_reply" -> log it, keep the player in the checked list, continue
#   (Or paste the functions into scout_bot.py; scout_chat.py is written so both ways work.)
#
# -------------------------------------------------------------------------------------
#  HOW TO TEST (in this order)
# -------------------------------------------------------------------------------------
#   python scout_chat.py --greetings                 prints the greeting list and which one is NEXT
#   python scout_chat.py --next-greeting Endoflife   shows the exact text that would be sent (no sending)
#   python scout_chat.py --chat-calibrate            draws the chat rectangles over a live screenshot (any key closes)
#                                                    -> adjust CHAT_AREA_REL / CHAT_INPUT_REL with --set until they fit
#   python scout_chat.py --chat-read                 prints the chat lines OCR can read, every 2 s (Ctrl+C stops)
#   python scout_chat.py --type-test                 types a harmless test text in the chat line, checks it with OCR,
#                                                    then erases it (NOTHING is sent)
#   python scout_chat.py --reply-test                just watches for replies (ask a friend to type something)
#   python scout_chat.py --send-test Endoflife       REALLY sends the next greeting, then waits for a reply
#   python scout_chat.py --reset-state               forgets which greeting was used last
#   Overrides:  python scout_chat.py --send-test Bob --set REPLY_TIMEOUT=60 --set MESSAGE_ORDER="shuffle"
#
# -------------------------------------------------------------------------------------
#  KNOWN LIMITS
# -------------------------------------------------------------------------------------
#   * The coordinates were estimated from one screenshot, NOT measured on the live screen. Use --chat-calibrate.
#   * ENTER TOGGLES the chat line. If it is already open (shows "Name: *") pressing Enter again would break it,
#     so the script reads the line first and only presses Enter when it is closed ("Press Enter to Chat").
#   * Replies are found with OCR on the chat area. Lobby chat from OTHER players also counts as a reply unless
#     REPLY_FROM_TARGET_ONLY = True. OCR can misread names, tune with the tests above.
#   * Typing needs the chat tab on "All" or "Public" and the game window focused.
#   * Automating typing/clicking in the game is against the game's rules (account risk), and random timing does
#     not make it undetectable. Use accounts you can afford to lose.
#
# -------------------------------------------------------------------------------------
#  HOW TO INSTALL (Windows). Same as scout_bot.py:
#   winget install --id UB-Mannheim.TesseractOCR -e
#   python -m pip install opencv-python numpy pyautogui pytesseract pillow
# -------------------------------------------------------------------------------------
#  CHANGELOG
#   v1  first version of step 7 (greeting list + memory, human typing, prompt check, reply watcher, test modes).
# =====================================================================================

import ast
import ctypes
import difflib
import json
import os
import random
import re
import socket
import sys
import time
import traceback
from ctypes import wintypes

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True   # slam the mouse into a screen corner = emergency stop

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# =====================================================================================
#  CONFIG   (everything can be changed on the command line:  --set NAME=VALUE)
# =====================================================================================

VERSION = "1"

# ---- identity + logging (same log file as scout_bot.py so everything is in one place) -------------
PC_NAME = ""                       # "" = Windows computer name
LOG_DIR = "logs"
LOG_FILE_NAME = "scout_log.txt"
STATE_FILE_NAME = "chat_state.json"   # remembers which greeting was used last (inside LOG_DIR)
USE_COLOR = True

# ---- screen regions ------------------------------------------------------------------
GAME_REGION = (38, 90, 515, 335)   # (x, y, w, h) on the SCREEN. Same value as scout_bot.py
# Chat areas are RELATIVE to the top-left corner of GAME_REGION: (dx, dy, width, height).
# Estimated from the screenshot: chat box starts ~340px below the game view top, the typing line is just under it.
CHAT_AREA_REL = (4, 340, 482, 112)    # where chat messages show up (scrollbar on the right excluded)
CHAT_INPUT_REL = (4, 453, 482, 15)    # the typing line ("ZootyB: *" / "Press Enter to Chat")
CHAT_CLICK_REL = (250, 460)           # a point inside the typing line (only used if FOCUS_FALLBACK_CLICK)
FOCUS_FALLBACK_CLICK = False          # True = if Enter fails, click the typing line. WARNING: this closes an open right-click menu

# ---- who am I ------------------------------------------------------------------------
OWN_NAME = ""                      # "" = read it from the typing line when it is open (e.g. "ZootyB")

# ---- the greetings -------------------------------------------------------------------
# {name} is replaced by the green player's name. One greeting per green player, in this order (or shuffled).
GREETINGS = [
    "Yooo {name}",
    "yoyo {name}",
    "ayoo {name}",
    "ayoo sup {name}",
    "yoo what good {name}",
    "whats good {name}",
    "howdy {name}",
    "ayoo howdy {name}",
    "hello {name}",
    "{name} you there?",
    "{name} whats up man",
    # extra lines added by the assistant, edit or delete freely:
    "hey {name}",
    "sup {name}",
    "heya {name}",
    "oi {name}",
    "yo {name} hows it going",
    "hows it going {name}",
    "yo {name} u around?",
]
MESSAGE_ORDER = "sequential"       # "sequential" or "shuffle" (shuffle never repeats until all were used)
NAME_CASE = "as_is"                # "as_is" or "lower"
CHAT_MAX_LEN = 80                  # the game cuts messages at 80 characters

# ---- typing behaviour ----------------------------------------------------------------
KEY_BACKEND = "sendinput"          # "sendinput" (scan codes, like the world hop) or "pyautogui"
PRE_TYPE_DELAY = (0.6, 1.8)        # seconds to wait before typing starts (random between)
TYPE_DELAY_MEAN = 0.11             # average seconds between keys
TYPE_DELAY_SD = 0.04
TYPE_DELAY_MIN = 0.04
TYPE_PAUSE_CHANCE = 0.08           # chance of a longer "thinking" pause after a key
TYPE_PAUSE_RANGE = (0.25, 0.7)
TYPO_CHANCE = 0.03                 # chance per letter of a wrong key that is erased again (0 = never)
PRE_SEND_DELAY = (0.4, 1.2)        # wait before pressing Enter
TYPE_VERIFY = True                 # read the typing line with OCR before pressing Enter
VERIFY_RATIO = 0.6                 # how similar OCR text must be to what we typed

# ---- reply watching ------------------------------------------------------------------
REPLY_TIMEOUT = 300                # seconds to wait for a reply (0 = wait forever)
REPLY_POLL = 0.5
CHAT_DIFF_PIXELS = 25              # pixels that must change before OCR is run
REPLY_MODE = "other_players"       # "other_players" = lines like "Name: text" from someone else (+ REPLY_EXTRA_PATTERNS)
                                   # "any"           = any new chat line that is not ours / not ignored
REPLY_FROM_TARGET_ONLY = False     # True = only count messages from the greeted player (name fuzzy-matched)
REPLY_EXTRA_PATTERNS = (r"wishes to trade", r"wishes to challenge", r"has sent you")
IGNORE_PATTERNS = (r"quick[- ]?hopping", r"did you know", r"loading", r"please wait", r"welcome to",
                   r"you can't", r"you cannot", r"world \d+")
LINE_MATCH_RATIO = 0.85            # two OCR lines this similar are "the same line"
OWN_MATCH_RATIO = 0.70
NAME_MATCH_RATIO = 0.60
REPLY_BEEP_IN_TESTS = True         # test modes beep once on a reply (the main bot uses its own alarm)

# ---- OCR -----------------------------------------------------------------------------
OCR_ENABLED = True
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_SCALE = 3


def apply_overrides(args):
    """Handles  --set NAME=VALUE  for any CONFIG value. Returns (remaining_args, applied_list)."""
    rest, applied, i = [], [], 0
    while i < len(args):
        if args[i] == "--set" and i + 1 < len(args):
            key, _, raw = args[i + 1].partition("=")
            key = key.strip()
            if key.isupper() and key in globals() and not key.startswith("_"):
                try:
                    val = ast.literal_eval(raw)
                except Exception:
                    val = raw
                globals()[key] = val
                applied.append(f"{key}={val!r}")
            else:
                print(f"[!] --set: unknown setting '{key}' (ignored)")
            i += 2
        else:
            rest.append(args[i])
            i += 1
    return rest, applied


# =====================================================================================
#  LOGGING  (say = terminal + file, debug = file only)
# =====================================================================================

_ANSI = {"red": "31", "green": "32", "yellow": "33", "cyan": "36", "grey": "90", "bold": "1"}
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_log_ready = False


def paint(text, *styles):
    if not USE_COLOR:
        return text
    return f"\033[{';'.join(_ANSI[s] for s in styles)}m{text}\033[0m"


def pc_name():
    return PC_NAME or socket.gethostname()


def _folder():
    return os.path.join(BASE_DIR, LOG_DIR) if LOG_DIR else BASE_DIR


def _prepare_log_dir():
    global _log_ready
    os.makedirs(_folder(), exist_ok=True)
    gi = os.path.join(_folder(), ".gitignore")
    if LOG_DIR and not os.path.exists(gi):
        with open(gi, "w", encoding="utf-8") as f:
            f.write("*\n")                       # git ignores logs + the chat state file
    _log_ready = True


def _file_write(level, text):
    try:
        if not _log_ready:
            _prepare_log_dir()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(_folder(), LOG_FILE_NAME), "a", encoding="utf-8") as f:
            for line in _ANSI_RE.sub("", str(text)).split("\n"):
                if line.strip():
                    f.write(f"{stamp} [{pc_name()}] {level:5s} {line}\n")
    except OSError:
        pass


def say(text, level="INFO"):
    print(paint(time.strftime("%H:%M:%S"), "grey") + "  " + str(text), flush=True)
    _file_write(level, text)


def debug(text):
    _file_write("DEBUG", text)


def setup_terminal():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        os.system("")
    except Exception:
        pass


# =====================================================================================
#  SCREEN + OCR
# =====================================================================================

def grab(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def region_abs(rel):
    """Chat rectangle (relative to GAME_REGION) -> absolute screen rectangle."""
    return (GAME_REGION[0] + rel[0], GAME_REGION[1] + rel[1], rel[2], rel[3])


def _ocr(img, psm=6):
    """OCR for the beige chat box (dark/colored text on a light background). Returns raw text ('' on failure)."""
    if not OCR_ENABLED:
        return ""
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if th.mean() < 127:
            th = 255 - th
        th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        return pytesseract.image_to_string(th, config=f"--psm {psm}")
    except Exception as e:
        debug(f"[OCR] failed: {type(e).__name__}: {e}")
        return ""


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def similar(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


_TIME_RE = re.compile(r"^\W{0,2}\d{1,2}\s*[:.]\s*\d{2}\W{0,2}\s*")   # "[00:41] " timestamp at the start


def clean_lines(raw):
    """Raw OCR text -> list of readable chat lines (timestamp removed, junk dropped)."""
    out = []
    for line in str(raw).splitlines():
        line = _TIME_RE.sub("", " ".join(line.split()))
        if sum(ch.isalnum() for ch in line) >= 3:
            out.append(line)
    return out


def read_chat_lines(img=None):
    img = grab(region_abs(CHAT_AREA_REL)) if img is None else img
    return clean_lines(_ocr(img, psm=6))


def read_input_line():
    return " ".join(_ocr(grab(region_abs(CHAT_INPUT_REL)), psm=7).split())


_own_name = None


def own_name():
    return OWN_NAME or _own_name or ""


def learn_own_name(input_text):
    """The open typing line looks like 'ZootyB: *' -> remember 'ZootyB'."""
    global _own_name
    if ":" in input_text:
        cand = re.sub(r"[^A-Za-z0-9 _\-]", "", input_text.split(":")[0]).strip()
        if 2 <= len(cand) <= 14:
            if _own_name != cand:
                debug(f"[CHAT] own name learned from the typing line: '{cand}'")
            _own_name = cand


def prompt_state():
    """Returns ('open' | 'closed' | 'unknown', ocr_text) for the typing line."""
    txt = read_input_line()
    low = txt.lower()
    if re.search(r"press|enter to|to chat", low):
        return "closed", txt
    if ":" in txt:
        learn_own_name(txt)
        return "open", txt
    return "unknown", txt


# =====================================================================================
#  GREETINGS + memory of the last one used
# =====================================================================================

def state_path():
    return os.path.join(_folder(), STATE_FILE_NAME)


def load_state():
    try:
        with open(state_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state):
    try:
        if not _log_ready:
            _prepare_log_dir()
        with open(state_path(), "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
    except OSError as e:
        say(f"[!] could not save {state_path()}: {e}", "WARN")


def clean_name(name):
    name = re.sub(r"[^A-Za-z0-9 _\-]", "", str(name)).strip()
    return name.lower() if NAME_CASE == "lower" else name


def next_greeting(name, state=None):
    """Returns (text, index, state). Does NOT save anything (commit_greeting saves)."""
    state = load_state() if state is None else state
    n = len(GREETINGS)
    if MESSAGE_ORDER == "shuffle":
        queue = [i for i in state.get("queue", []) if isinstance(i, int) and 0 <= i < n]
        if not queue:
            queue = list(range(n))
            random.shuffle(queue)
            if n > 1 and queue[0] == state.get("last_index"):
                queue[0], queue[-1] = queue[-1], queue[0]
        state["queue"] = queue
        idx = queue[0]
    else:
        idx = int(state.get("next", 0)) % n
    text = GREETINGS[idx].replace("{name}", clean_name(name) or "mate")
    return text, idx, state


def commit_greeting(state, idx, text):
    n = len(GREETINGS)
    if MESSAGE_ORDER == "shuffle":
        state["queue"] = state.get("queue", [])[1:]
    else:
        state["next"] = (idx + 1) % n
    state["last_index"] = idx
    state["last_text"] = text
    hist = state.get("history", [])
    hist.append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "pc": pc_name(), "index": idx, "text": text})
    state["history"] = hist[-50:]
    save_state(state)


def show_greetings():
    state = load_state()
    nxt = next_greeting("<name>", dict(state))[1]
    say(f"{len(GREETINGS)} greetings, order = {MESSAGE_ORDER}, last used: {state.get('last_text', '(none yet)')!r}")
    for i, g in enumerate(GREETINGS):
        mark = paint("  <- NEXT", "green", "bold") if i == nxt else ""
        long_ = paint("  (too long!)", "red") if len(g.replace("{name}", "x" * 12)) > CHAT_MAX_LEN else ""
        print(f"   {i + 1:2d}. {g}{mark}{long_}")


# =====================================================================================
#  KEYBOARD (human-ish typing)
# =====================================================================================

VK_NAMES = {"enter": 0x0D, "backspace": 0x08, "escape": 0x1B, "shift": 0x10}
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1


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


_user32 = None


def user32():
    global _user32
    if _user32 is None:
        _user32 = ctypes.windll.user32            # Windows only
        _user32.VkKeyScanW.restype = ctypes.c_short
    return _user32


def _send_vk(vk, up=False):
    scan = user32().MapVirtualKeyW(vk, 0)
    inp = INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, scan, KEYEVENTF_KEYUP if up else 0, 0, None)))
    user32().SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def tap_key(name):
    """Enter / Backspace / Escape."""
    if KEY_BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        try:
            pyautogui.press(name)
        finally:
            pyautogui.PAUSE = old
        return
    vk = VK_NAMES[name]
    _send_vk(vk)
    time.sleep(random.uniform(0.03, 0.08))
    _send_vk(vk, up=True)


def type_char(ch):
    if KEY_BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        try:
            pyautogui.write(ch)
        finally:
            pyautogui.PAUSE = old
        return
    r = user32().VkKeyScanW(ord(ch))
    if r == -1 or (r & 0xFF) == 0xFF:
        raise ValueError(f"cannot type character {ch!r} with this keyboard layout")
    vk, shift = r & 0xFF, bool((r >> 8) & 1)
    if shift:
        _send_vk(VK_NAMES["shift"])
        time.sleep(random.uniform(0.02, 0.05))
    _send_vk(vk)
    time.sleep(random.uniform(0.03, 0.08))       # how long the key stays down
    _send_vk(vk, up=True)
    if shift:
        time.sleep(random.uniform(0.02, 0.05))
        _send_vk(VK_NAMES["shift"], up=True)


def _delay():
    return max(TYPE_DELAY_MIN, random.gauss(TYPE_DELAY_MEAN, TYPE_DELAY_SD))


def human_type(text):
    """Types the text with random timing, optional pauses and self-corrected typos."""
    for ch in text:
        if TYPO_CHANCE and ch.isalpha() and random.random() < TYPO_CHANCE:
            type_char(random.choice("abcdefghijklmnopqrstuvwxyz"))
            time.sleep(_delay() * random.uniform(1.5, 3.0))       # "notice the mistake"
            tap_key("backspace")
            time.sleep(_delay() * 1.2)
        type_char(ch)
        time.sleep(_delay())
        if random.random() < TYPE_PAUSE_CHANCE:
            time.sleep(random.uniform(*TYPE_PAUSE_RANGE))


def erase_typed(count):
    for _ in range(count + 3):
        tap_key("backspace")
        time.sleep(0.03)


# =====================================================================================
#  SENDING
# =====================================================================================

def open_prompt():
    """Makes sure the typing line is open. Presses Enter ONLY when it is closed. Returns True/False."""
    for attempt in range(1, 4):
        state, txt = prompt_state()
        debug(f"[CHAT] typing line state={state} (OCR '{txt}') attempt {attempt}")
        if state == "open":
            return True
        tap_key("enter")
        time.sleep(0.5)
        state, txt = prompt_state()
        debug(f"[CHAT] after Enter: state={state} (OCR '{txt}')")
        if state == "open":
            return True
        if state == "unknown" and attempt == 3:
            debug("[CHAT] typing line unreadable after Enter, trying to type anyway")
            return True
        if FOCUS_FALLBACK_CLICK and attempt == 2:
            x, y = region_abs((CHAT_CLICK_REL[0], CHAT_CLICK_REL[1], 0, 0))[:2]
            debug(f"[CHAT] clicking the typing line at ({x}, {y})")
            pyautogui.click(x, y)
            time.sleep(0.4)
    return False


def send_message(text):
    """Types `text` in the game chat and presses Enter.
    Returns a stage string:  'not_opened' | 'verify_failed' | 'sent' (seen in chat) | 'sent_unconfirmed'.
    Also returns the chat lines seen right after sending (to seed the reply watcher)."""
    if len(text) > CHAT_MAX_LEN:
        say(f"[!] message is {len(text)} chars, the game cuts at {CHAT_MAX_LEN}: '{text}'", "WARN")
    time.sleep(random.uniform(*PRE_TYPE_DELAY))
    if not open_prompt():
        say("[!] the chat typing line did not open (is the chat tab 'All'/'Public'? game window focused? "
            "calibrate with --chat-calibrate)", "WARN")
        return "not_opened", []
    debug(f"[CHAT] typing: '{text}'")
    try:
        human_type(text)
    except ValueError as e:
        say(f"[!] typing failed: {e}", "WARN")
        erase_typed(len(text))
        return "verify_failed", []

    if TYPE_VERIFY and OCR_ENABLED:
        time.sleep(0.2)
        seen = read_input_line()
        after_colon = seen.split(":", 1)[1] if ":" in seen else seen
        ok = norm(text) in norm(seen) or similar(text, after_colon) >= VERIFY_RATIO
        debug(f"[CHAT] typing line now reads '{seen}' -> verify {'OK' if ok else 'FAILED'}")
        if not ok:
            say(f"[!] typed text was not found in the typing line (OCR read '{seen}'). Erased it, nothing sent.", "WARN")
            erase_typed(len(text))
            return "verify_failed", []

    time.sleep(random.uniform(*PRE_SEND_DELAY))
    tap_key("enter")
    debug("[CHAT] Enter pressed")
    time.sleep(1.3)
    lines = read_chat_lines()
    body = norm(text)
    in_chat = any(body in norm(l) or similar(text, l.split(":", 1)[-1]) >= 0.7 for l in lines)
    debug(f"[CHAT] chat shows our line: {in_chat} | lines: {lines}")
    return ("sent" if in_chat else "sent_unconfirmed"), lines


# =====================================================================================
#  WATCHING FOR A REPLY
# =====================================================================================

_LINE_RE = re.compile(r"^(?P<name>[A-Za-z0-9 _\-]{1,24}?)\s*:\s*(?P<text>.+)$")


def _is_known(line, known):
    return any(similar(line, k) >= LINE_MATCH_RATIO for k in known)


def classify_line(line, sent_text, target_name):
    """Returns (is_reply, why)."""
    low = line.lower()
    for pat in IGNORE_PATTERNS:
        if re.search(pat, low):
            return False, "ignored pattern"
    m = _LINE_RE.match(line)
    speaker, said = (m.group("name").strip(), m.group("text").strip()) if m else ("", "")
    me = own_name()
    if speaker and me and similar(speaker, me) >= OWN_MATCH_RATIO:
        return False, "our own message"
    if similar(said or line, sent_text) >= OWN_MATCH_RATIO:
        return False, "looks like our own text"
    for pat in REPLY_EXTRA_PATTERNS:
        if re.search(pat, low):
            return True, "extra pattern"
    if REPLY_FROM_TARGET_ONLY:
        if speaker and similar(speaker, target_name) >= NAME_MATCH_RATIO:
            return True, f"from target '{speaker}'"
        return False, "not from the target"
    if REPLY_MODE == "any":
        return True, "new chat line"
    if speaker:
        return True, f"message from '{speaker}'"
    return False, "no 'Name: text' format"


def wait_for_reply(sent_text, target_name="", known=None):
    """Watches the chat area. Returns (True, line) at the first reply, (False, None) on timeout."""
    area = region_abs(CHAT_AREA_REL)
    known = list(known if known is not None else read_chat_lines())
    prev = grab(area)
    t0 = time.time()
    last_note = t0
    say(f"watching the chat for a reply (timeout {REPLY_TIMEOUT or 'never'} s, mode {REPLY_MODE}"
        f"{', target only' if REPLY_FROM_TARGET_ONLY else ''}) ...")
    while True:
        if REPLY_TIMEOUT and time.time() - t0 > REPLY_TIMEOUT:
            return False, None
        time.sleep(REPLY_POLL)
        cur = grab(area)
        changed = int((cv2.absdiff(prev, cur).max(axis=2) > 40).sum())
        prev = cur
        if changed < CHAT_DIFF_PIXELS:
            continue
        time.sleep(0.25)                                  # let a new line finish drawing
        cur = grab(area)
        prev = cur
        lines = read_chat_lines(cur)
        fresh = [l for l in lines if not _is_known(l, known)]
        for l in fresh:
            known.append(l)
            is_reply, why = classify_line(l, sent_text, target_name)
            debug(f"[REPLY?] new chat line '{l}' -> {'REPLY' if is_reply else 'not a reply'} ({why})")
            if is_reply:
                return True, l
        if time.time() - last_note > 60:
            last_note = time.time()
            debug(f"[REPLY?] still waiting, {int(time.time() - t0)} s so far")


# =====================================================================================
#  THE ONE FUNCTION scout_bot.py WILL CALL
# =====================================================================================

def greet_and_wait(target_name, wait=True):
    """Greets `target_name` with the next greeting, then waits for a reply.
    Returns {'result': 'replied' | 'no_reply' | 'send_failed', 'message': text, 'reply': line or None}."""
    state = load_state()
    text, idx, state = next_greeting(target_name, state)
    say(f"greeting #{idx + 1} -> '{text}'")
    stage, lines = send_message(text)
    if stage in ("not_opened", "verify_failed"):
        return {"result": "send_failed", "message": text, "reply": None, "stage": stage}
    commit_greeting(state, idx, text)                     # remembered only when Enter was really pressed
    say(f"message sent ({'seen in chat' if stage == 'sent' else 'not confirmed by OCR, probably sent'})")
    if not wait:
        return {"result": "no_reply", "message": text, "reply": None, "stage": stage}
    got, line = wait_for_reply(text, target_name, known=lines or None)
    if got:
        say(paint(f"REPLY: {line}", "green", "bold"), "ALERT")
        return {"result": "replied", "message": text, "reply": line, "stage": stage}
    say("no reply before the timeout", "WARN")
    return {"result": "no_reply", "message": text, "reply": None, "stage": stage}


# =====================================================================================
#  TEST MODES
# =====================================================================================

def _beep():
    if REPLY_BEEP_IN_TESTS:
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1300, 250)
                time.sleep(0.1)
        except Exception:
            print("\a", end="", flush=True)


def chat_calibrate():
    gx, gy, gw, gh = GAME_REGION
    sw, sh = pyautogui.size()
    h = min(gh + 170, sh - gy)
    img = grab((gx, gy, gw, h))
    a = CHAT_AREA_REL
    i = CHAT_INPUT_REL
    cv2.rectangle(img, (a[0], a[1]), (a[0] + a[2], a[1] + a[3]), (0, 255, 0), 1)     # green = message area
    cv2.rectangle(img, (i[0], i[1]), (i[0] + i[2], i[1] + i[3]), (0, 255, 255), 1)   # yellow = typing line
    cv2.circle(img, CHAT_CLICK_REL, 3, (0, 0, 255), -1)                              # red = fallback click point
    cv2.rectangle(img, (0, 0), (gw - 1, gh - 1), (255, 128, 0), 1)                   # blue = GAME_REGION
    cv2.imshow("chat calibration: green=messages yellow=typing line red=click blue=game", img)
    say(f"message area abs={region_abs(a)}  typing line abs={region_abs(i)}")
    say("green box must cover ONLY the chat text lines, yellow box the 'Name: *' line. Adjust with e.g.  "
        "--set CHAT_AREA_REL=\"(4,340,482,112)\". Any key closes the window.")
    cv2.waitKey(0)
    cv2.destroyAllWindows()
    state, txt = prompt_state()
    say(f"typing line: state={state}, OCR reads '{txt}', own name = '{own_name() or '?'}'")


def chat_read():
    say("reading the chat area every 2 s. Ctrl+C stops.")
    last = None
    while True:
        lines = read_chat_lines()
        if lines != last:
            print("-" * 60)
            for l in lines:
                print("   " + l)
            last = lines
        time.sleep(2)


def type_test():
    say("TYPE-TEST: in 5 s I type a harmless text into the chat line, check it with OCR and erase it. "
        "Nothing is sent. Click into RuneLite now.")
    time.sleep(5)
    if not open_prompt():
        say("the typing line did not open.", "WARN")
        return
    text = "test hello"
    human_type(text)
    time.sleep(0.3)
    seen = read_input_line()
    say(f"typing line reads: '{seen}'   (typed: '{text}')   similarity {similar(text, seen.split(':', 1)[-1]):.2f}")
    time.sleep(2)
    erase_typed(len(text))
    say("erased. Does the typing line look clean again?")


def reply_test():
    say("REPLY-TEST: watching the chat. Ask someone to type something (or type from another account). Ctrl+C stops.")
    got, line = wait_for_reply("(nothing sent)", "", known=None)
    if got:
        say(paint(f"REPLY DETECTED: {line}", "green", "bold"), "ALERT")
        _beep()
    else:
        say("timeout, no reply seen")


def send_test(name):
    say(f"SEND-TEST: in 5 s I REALLY send the next greeting for '{name}' in the game chat. Click into RuneLite now.")
    time.sleep(5)
    res = greet_and_wait(name)
    say(f"result: {res['result']}  (stage: {res.get('stage')})  message: '{res['message']}'  reply: {res['reply']}")
    if res["result"] == "replied":
        _beep()


def next_greeting_cmd(name):
    text, idx, _ = next_greeting(name)
    say(f"next greeting is #{idx + 1}: '{text}'  ({len(text)} chars)")


def reset_state():
    try:
        os.remove(state_path())
        say("greeting memory cleared.")
    except OSError:
        say("nothing to clear.")


def main():
    setup_terminal()
    args, overrides = apply_overrides(sys.argv[1:])
    debug(f"[START] scout_chat v{VERSION} on {pc_name()} | overrides: {overrides or 'none'} | args: {args}")

    def arg_after(flag, default):
        i = args.index(flag)
        return args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else default

    if "--greetings" in args:
        show_greetings()
    elif "--next-greeting" in args:
        next_greeting_cmd(arg_after("--next-greeting", "Testname"))
    elif "--chat-calibrate" in args:
        chat_calibrate()
    elif "--chat-read" in args:
        chat_read()
    elif "--type-test" in args:
        type_test()
    elif "--reply-test" in args:
        reply_test()
    elif "--send-test" in args:
        send_test(arg_after("--send-test", "Testname"))
    elif "--reset-state" in args:
        reset_state()
    else:
        print(__doc__ or "")
        print("Usage: python scout_chat.py [--greetings | --next-greeting NAME | --chat-calibrate | --chat-read | "
              "--type-test | --reply-test | --send-test NAME | --reset-state] [--set NAME=VALUE ...]")


if __name__ == "__main__":
    try:
        main()
    except pyautogui.FailSafeException:
        say("fail-safe triggered (mouse in a corner). Exiting.")
    except KeyboardInterrupt:
        say("stopped by you (Ctrl+C).")
    except Exception as e:
        debug(traceback.format_exc())
        say(f"unexpected error: {type(e).__name__}: {e}", "ERROR")