# =====================================================================================
#  scout_bot.py  -  VERSION 7.1   (green player -> greeting -> alarm only on a reply, else hop)
# =====================================================================================
#
#  >>> NOTE TO ANY AI ASSISTANT READING THIS FILE <<<
#  This header is the project's MEMORY. The user will often paste ONLY this file, so everything you
#  need to know is here. Read it fully before changing anything. Every time you produce a NEW VERSION:
#    1. Bump the version number (title line above, VERSION in CONFIG) and add a CHANGELOG entry below.
#    2. Add every new user requirement / decision / preference to the sections below (keep them accurate).
#    3. Mark changed code with  "# V<n>:"  comments (n = the new version).
#    4. Return the COMPLETE file (never "rest unchanged"), then run a syntax check if you can and tell the
#       user honestly what you could NOT test (you cannot see their game or screen).
#    5. Keep ALL debug logging in the FILE log (the user needs it when something breaks) and keep the
#       TERMINAL clean and readable (see LOGGING DESIGN).
#    6. Every tunable number/flag/path goes into CONFIG and must be overridable with  --set NAME=VALUE.
#    7. Never delete this header. Keep the "how to install" section correct (Windows only).
#
# -------------------------------------------------------------------------------------
#  WHAT THIS PROJECT IS
# -------------------------------------------------------------------------------------
#  A screen-reading bot for RuneLite (Old School RuneScape) on Windows. The game runs on a VPS the user
#  cannot change (no window selection possible), so the bot works only with SCREEN PIXELS: it takes
#  screenshots of fixed screen regions, finds things with OpenCV, clicks/types with pyautogui/SendInput.
#  It runs 24/7 on several PCs until the user stops it (Ctrl+C or mouse into a screen corner).
#  The camera in the game is mostly fixed but moves a bit now and then.
#  The user uses the RuneLite plugin "Scouting by Louten": when you double right-click a player, the plugin's
#  window shows a box with the player's name; the box BORDER color means: WHITE or RED = not the target,
#  GREEN = THE TARGET (alarm!). Each box has 2 lines: a label ("SHADOW TBOW", "No good items",
#  "IN LEECHLIST!") and under it the player name.
#
# -------------------------------------------------------------------------------------
#  THE USER'S ORIGINAL RULES (verbatim intent, keep them working)
# -------------------------------------------------------------------------------------
#   1. Count how many people are in the lobby (people = the CYAN name tags above their heads; everyone
#      has a different name).
#   2. If more than 5 or no people at all, go to the next world by pressing Ctrl+Shift+Right Arrow
#      (look at the black "Please wait" box on the upper left of the game, then it says
#      "Loading - please wait." in that box; when it is gone the world has changed).
#   3. If 5 or fewer people, go to the next step.
#   4. Make a list of the people in the lobby and go through them one by one (players may move around
#      meanwhile).
#   5. When you run out of people to check in the lobby, hop to the next world and start checking there.
#   6. Double right-click on the person's BODY (a bit below their head, which is a bit below the cyan tag).
#   7. Look for a NAME CHANGE in the scouting window.
#   8. If a name change happened: add the player to the CHECKED list so they are never double-clicked again.
#        - border WHITE or RED -> move on to other people (step 4)
#        - border GREEN       -> ALARM (play a sound / push notification) and STOP everything; the user will
#                                talk to the player and restart the program by hand afterwards.
#   9. If NO name change happened -> move on to the other people.
#  10. ALSO alarm if anything else unexpected happens that is not in these steps.
#  Other answers from the user: do NOT auto-hop after a target is found (wait/stop for the user);
#  run 24/7 until the user turns it off.
#
#  EXTRA RULES ADDED LATER
#   * STACKS: many players often stand on the same tile; the game shows them as ONE cyan tag. When you
#     right-click that spot the menu lists EVERY person (5-6 lines each: Walk here / Follow / Trade with /
#     Lookup / Investigate / Report <name> (level-N)). The scouting plugin then updates SEVERAL boxes at
#     once, in the order they stand. The bot must pair each changed box with its menu entry (by name,
#     else by order) and check each person like a single player. A green box anywhere in a stack = alarm.
#   * PLAYER LIMIT: a stack counts as ONE player for the MAX_PLAYERS rule (stacks are normally 4-5 people at
#     most, so that is acceptable). More than MAX_PLAYERS tags -> hop.
#   * MINIMUM LEVEL (MIN_LEVEL, default 113): people with a level BELOW it are skipped completely (no
#     pairing needed, never alarm on them). If everyone in a click is below it, the bot does not even wait
#     for the scouting window. If the menu cannot be read, the level filter cannot be applied (a warning is
#     shown) and the bot checks normally.
#   * Many PCs run the same script: every log line carries the PC NAME; the log file name is changeable;
#     log files must NEVER be committed to git (see LOGGING DESIGN).
#   * The user wants EVERYTHING changeable to be in CONFIG (and overridable from the command line).
#   * No JSON config exists (not wanted). V7: the chat regions DO exist now (CHAT_AREA_REL / CHAT_INPUT_REL); the
#     only json file is the tiny greeting memory logs/chat_state.json.
#
#  GREETING + REPLY RULES (added in V7 = step 7 of the project; sub-steps 7.1-7.10 were built and tested one by one)
#   * When a GREEN player is found (and is at/above MIN_LEVEL) the bot does NOT alarm at once. It types a greeting into
#     the game chat, sends it (Enter) and watches the chat message area.
#   * The ALARM sounds only when somebody REPLIES in the chat (any player, unless REPLY_FROM_TARGET_ONLY = True).
#     Our own line, "Quick-hopping..." lines and other game spam do not count as a reply.
#   * No reply within REPLY_TIMEOUT (55 s) -> hop to the next world and carry on scouting.
#   * The greeting is the NEXT one of the GREETINGS list (Yooo <name>, yoyo <name>, ayoo <name> ...), so two greetings
#     in a row are never the same. The index of the next one is stored in logs/chat_state.json (survives restarts,
#     shared with the step 7.1 test script) and only advances after Enter was really pressed.
#   * Typing looks human: random gaps between keys, occasional longer pauses, rare wrong-letter + backspace
#     self-corrections, random waits before typing and before Enter. Keys go out through SendInput.
#   * The typing line is opened safely: if it already reads "Name: *" nothing is clicked (a click would close the
#     right-click menu); if it is closed the bot clicks it, then falls back to Enter.
#   * If the greeting cannot be sent (line cannot be opened, or the typed text does not show in the line) -> ALARM,
#     because a green target was found but not greeted.
#   * Chat coordinates: CHAT_AREA_REL = message lines only, CHAT_INPUT_REL = typing line only, both relative to
#     GAME_REGION. Find them with  python scout_bot.py --chat-coords  . The chat tab must be "All".
#   * OWN_NAME = the bot account's own chat name (OCR reads it badly, so it is compared loosely).
#   * GREET_ENABLED = False gives the old V6 behaviour (green = alarm immediately).
#
# -------------------------------------------------------------------------------------
#  LOGGING DESIGN (important)
# -------------------------------------------------------------------------------------
#   * FILE (logs/<LOG_FILE_NAME>): EVERYTHING, every step, with date, PC name and level. For debugging.
#       The logs/ folder gets its own .gitignore ("*") automatically, so git ignores all logs.
#   * TERMINAL (TERMINAL_MODE = "clean"): only what the user must watch, in a pretty format with icons,
#       colors and boxes: hop result in ONE line (with reason), players found, "checking <name>", the
#       CHECKED box (one row per person, stacks included), skips, no-name-change, warnings, ALERT.
#       NOT shown in the terminal: tag ids, world counters, totals, wait messages, hop sub-steps.
#       TERMINAL_MODE = "full" prints the debug lines too.
#   * Functions: say() = terminal + file, debug() = file only (terminal too in "full" mode).
#
# -------------------------------------------------------------------------------------
#  HOW THE CODE IS ORGANIZED (top to bottom)
# -------------------------------------------------------------------------------------
#   CONFIG ........ every tunable value + --set overrides
#   LOGGING ....... say / debug / banners / pretty check box
#   NOTIFICATIONS . push_notify, play_alarm_once, alert_and_wait (alarm repeats until Ctrl+C)
#   STEP 1 ........ grab() screenshots, live_view
#   OCR ........... Tesseract: tags, scouting names (last line of a box), right-click menu parsing
#   STEP 2 ........ find_cyan_name_tags (HSV mask -> boxes -> id = hash of the tag shape)
#   STEP 3 ........ click point below the tag, double right-click, park mouse
#   STEP 4 ........ hop_world (SendInput Ctrl+Shift+Right, watch the "please wait" box widths)
#   STEP 5 ........ scouting window: colored boxes, pixel-diff NAME CHANGE, all changed boxes
#   PAIRING ....... pair_results (changed boxes <-> menu people), level filter
#   CHAT (V7) ..... chat OCR, human typing, greeting memory, send, reply watching, greet_and_wait, test modes
#   STEP 6 ........ main_loop (the rules above) and the entry point with test modes
#
# -------------------------------------------------------------------------------------
#  HOW TO INSTALL (Windows only: uses ctypes.windll and winsound). Terminal is Git Bash/PowerShell.
# -------------------------------------------------------------------------------------
#   Tesseract program:   winget install --id UB-Mannheim.TesseractOCR -e      (then reopen the terminal)
#   Python packages:     python -m pip install opencv-python numpy pyautogui pytesseract pillow
#   Optional mp3 alarm:  python -m pip install pygame      (a .wav alarm needs nothing extra)
#   Manual installs:     Python https://www.python.org/downloads/ (tick "Add to PATH"),
#                        RuneLite https://runelite.net, plugin "Scouting by Louten" via RuneLite Plugin Hub.
#   Already committed old logs?  git rm --cached --ignore-unmatch scout_log.txt   (then commit once)
#
# -------------------------------------------------------------------------------------
#  USAGE
# -------------------------------------------------------------------------------------
#   python scout_bot.py                          real loop (5 s countdown first)
#   python scout_bot.py --set MIN_LEVEL=100 --set LOG_FILE_NAME=pc2_log.txt     override any CONFIG value
#   python scout_bot.py --show         STEP 1  live view of GAME_REGION (press q to quit)
#   python scout_bot.py --step2        STEP 2  show detected cyan tags + mask (any key closes)
#   python scout_bot.py --dry          STEP 3  detect + show click points, NO clicks, NO hops
#   python scout_bot.py --clicktest    STEP 3  one real double right-click on the first player
#   python scout_bot.py --hop-once     STEP 4  hop one world and report OK/FAIL
#   python scout_bot.py --monitor-hop  STEP 4  live width of the "please wait" box
#   python scout_bot.py --record-hop   STEP 4  record a hop you do by hand (prints box widths)
#   python scout_bot.py --step5        STEP 5  list the scouting window's boxes + colors + names
#   python scout_bot.py --watch-scout  STEP 5  click players by hand; prints name changes + color
#   python scout_bot.py --ocr-test     test name reading (tags, scouting boxes, menu at the mouse)
#   python scout_bot.py --menu-test    right-click a player/stack by hand, see how the menu parses
#   python scout_bot.py --alarm-test   test the alarm sound and push notification
#   --- V7 chat / greeting tests (the project's step 7; each sends NOTHING unless it says so) ---
#   python scout_bot.py --chat-coords  7.2   move the two chat boxes on a screenshot, prints the CONFIG lines
#   python scout_bot.py --read-chat    7.3   prints the chat lines whenever they change (--once = one read)
#   python scout_bot.py --line-state   7.4   shows whether the typing line reads open / closed
#   python scout_bot.py --timing-test  7.5-7.7  opens the line, types with typos, checks, erases (sends nothing)
#   python scout_bot.py --send-test Bob  7.8  REALLY sends the next greeting for "Bob", no waiting
#   python scout_bot.py --reply-test   7.9   sends nothing, watches REPLY_TIMEOUT s, alarm on a reply
#   python scout_bot.py --greet-list         shows the greeting list and which one is next
#   python scout_bot.py --greet-reset        forget the memory, start at greeting #1 again
#   python scout_bot.py --fake-green Bob  7.11  same path as a real green player, REALLY sends one message
#
# -------------------------------------------------------------------------------------
#  KNOWN LIMITS / IDEAS
# -------------------------------------------------------------------------------------
#   * OCR can misread a level (e.g. 122 -> 12) which would wrongly skip someone. Skips are always shown in
#     the terminal and logged so the user can notice. Tune MENU_TEXT_THRESHOLD / DEBUG_SAVE_OCR_IMAGES.
#   * Pairing assumes the menu order equals the scouting window order when names cannot be matched.
#   * Hop detection depends on the black "Please wait" box widths (PLEASE_MIN_W / LOADING_MIN_W).
#   * V7: the bot clicks the typing line (twice), and a click closes an open right-click menu. So after a
#     greeting the menu on the green player is usually gone (the alarm tells you the name anyway).
#   * V7: ANY player's chat message counts as a reply (also strangers), as requested. Set REPLY_FROM_TARGET_ONLY = True
#     to count only the greeted player (needs a good OCR read of the name).
#   * V7: a player who did not answer stays on the CHECKED list, so they are not greeted a second time in another world.
#   * V7: CLOSE_LINE_BEFORE_HOP presses Escape if the typing line is still open before hopping (an open line could
#     swallow the hop hotkey). Untested in the live game: switch it off with --set CLOSE_LINE_BEFORE_HOP=False.
#
# -------------------------------------------------------------------------------------
#  CHANGELOG
# -------------------------------------------------------------------------------------
#   v1-v3  steps 1-6 built one by one (capture, cyan tags, clicking, hopping, scouting window, main loop);
#          v3 = terminal-only reporting (no CSV / pictures).
#   v4     (earlier version, details not recorded).
#   v5     (was labelled "4" inside the file by mistake) menu read from a bigger crop centered on the click,
#          scouting names read as 2-line boxes (last line), stacked players, new --menu-test.
#   v6     PC name in every log line; logs go to logs/<LOG_FILE_NAME> with auto .gitignore;
#          clean pretty terminal + full debug in the file; MIN_LEVEL filter; stacks count as 1 player;
#          --set NAME=VALUE overrides; STRIP is automatic; this context header.
#   v7     merged chat steps 7.1-7.10 into the bot (7.11 integration). A GREEN player is now greeted
#          (rotating greeting list with memory, human-like typing), the chat is watched, ALARM only on a reply,
#          55 s without a reply -> hop on, send failure -> alarm. New CONFIG block "chat greeting", new test modes
#          (--chat-coords --read-chat --line-state --timing-test --send-test --reply-test --greet-list
#          --greet-reset --fake-green), emoji icon "chat".
#   v7.1   THIS VERSION: fix - v7 refused to type when OCR could not read "Name: *" in the typing line (live log:
#          send_failed / not_opened). Focus is now just a click (x2) on CHAT_INPUT_REL, then type, as in the tested
#          7.4-7.6 script. The OCR check happens AFTER typing (text must appear in the line before Enter).
# =====================================================================================

import ast
import ctypes
import difflib
import hashlib
import json
import os
import random
import re
import socket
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

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# =====================================================================================
#  CONFIG   (every value here can be changed on the command line:  --set NAME=VALUE)
# =====================================================================================

VERSION = "7.1"

# ---- identity + logging --------------------------------------------------------------
PC_NAME = ""                       # "" = automatic (the Windows computer name). Shown in every log line.
LOG_DIR = "logs"                   # folder next to this script ("" = same folder as the script)
LOG_FILE_NAME = "scout_log.txt"    # change per PC / per run if you like
AUTO_GITIGNORE_LOGS = True         # creates logs/.gitignore containing "*" so git never commits logs
TERMINAL_MODE = "clean"            # "clean" = pretty summary, "full" = also print every debug line
USE_EMOJI = True                   # False = plain ASCII icons and boxes (if your terminal shows garbage)
USE_COLOR = True                   # False = no colors

# ---- screen regions, (x, y, width, height) in SCREEN pixels --------------------------
GAME_REGION = (38, 90, 515, 335)
SCOUT_REGION = (29, 596, 465, 373)
SELF_TAG_REGION = None             # your own cyan tag region to ignore, or None

# ---- player counting rules (STEP 6) --------------------------------------------------
MAX_PLAYERS = 5                    # a stack counts as ONE player here
MIN_PLAYERS = 1
RECHECK_COUNT_EVERY_LOOP = False
COUNT_SAMPLES = 3
COUNT_GAP = 0.15

# V6: minimum level. People below it are skipped completely (no pairing, never an alarm).
MIN_LEVEL = 113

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
STRIP = None                       # V6: None = automatic (top-left 260x36 of GAME_REGION), or (x, y, w, h)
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
ALARM_FILE = ""                    # path to .wav (or .mp3 with pygame); "" = beeps
ALARM_REPEAT_SECONDS = 3
ALARM_MAX_PLAY_SECONDS = 10
RENOTIFY_SECONDS = 300
DISCORD_WEBHOOK_URL = ""
NTFY_TOPIC = ""

# ---- name reading (OCR) --------------------------------------------------------------
OCR_ENABLED = True
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
NAME_MATCH_RATIO = 0.6
MENU_BOX = (-190, -40, 380, 400)   # right-click menu crop: (left, top, width, height) relative to the click
MENU_SCALE = 3
MENU_TEXT_THRESHOLD = 225          # lower if menu text is missed, raise if scenery noise appears
MENU_RENDER_WAIT = 0.25
MENU_READ_RETRIES = 2
DEBUG_SAVE_OCR_IMAGES = False      # True = saves ocr_debug_menu.png / ocr_debug_scout.png in the log folder

# ---- V7: chat greeting (STEP 7) ------------------------------------------------------
GREET_ENABLED = True               # False = old behaviour: green = alarm at once, no greeting
OWN_NAME = "ZootyB"                # the bot account's own chat name (OCR garbles it, compared loosely)
CHAT_AREA_REL = (4, 340, 482, 112)     # message lines only, RELATIVE to GAME_REGION (find it: --chat-coords)
CHAT_INPUT_REL = (4, 453, 482, 15)     # the typing line only, RELATIVE to GAME_REGION
GREETINGS = [                      # used in this order, one per green player; {name} = the player's name
    "Yooo {name}", "yoyo {name}", "ayoo {name}", "ayoo sup {name}", "yoo what good {name}",
    "whats good {name}", "howdy {name}", "ayoo howdy {name}", "hello {name}",
    "{name} you there?", "{name} whats up man",
]
CHAT_MAX_LEN = 80                  # the game cuts messages at 80 characters
CHAT_STATE_FILE_NAME = "chat_state.json"   # greeting memory, stored in the log folder (git ignores it)
CHAT_BACKEND = "sendinput"         # "sendinput" or "pyautogui" (use the second if SendInput typing fails)
CHAT_FOCUS_MODE = "click"          # V7.1: "click" (default, tested), "enter" or "none"
CHAT_FOCUS_CLICKS = 2              # clicks on the typing line (2 = also works when a right-click menu is open)
CHAT_PRE_TYPE_DELAY = (0.6, 1.8)   # random wait before typing starts
CHAT_TYPE_DELAY_MEAN = 0.11        # seconds between keys (mean / spread / minimum)
CHAT_TYPE_DELAY_SD = 0.04
CHAT_TYPE_DELAY_MIN = 0.04
CHAT_PAUSE_CHANCE = 0.08           # chance per key of an extra "thinking" pause
CHAT_PAUSE_RANGE = (0.25, 0.7)
CHAT_TYPO_CHANCE = 0.04            # per letter: wrong key, short pause, backspace, then the right key
CHAT_PRE_SEND_DELAY = (0.4, 1.2)   # random wait before Enter
CHAT_VERIFY_RATIO = 0.6            # how much the typing line must look like the text before Enter is pressed
REPLY_TIMEOUT = 55                 # seconds to wait for a reply, then hop to the next world
REPLY_POLL = 0.5
CHAT_DIFF_PIXELS = 25              # changed pixels in the chat area that trigger a read
REPLY_FROM_TARGET_ONLY = False     # True = only a message from the greeted player counts
OWN_MATCH_RATIO = 0.55             # OCR garbles our name, so this is loose
OWN_TEXT_RATIO = 0.70              # a line whose text looks like what we sent = our own line
KNOWN_RATIO = 0.80
TARGET_MATCH_RATIO = 0.60
IGNORE_PATTERNS = (r"quick[- ]?hopping", r"did \w+ know", r"waiting to be collected", r"loading",
                   r"please wait", r"welcome to", r"^you ", r"world \d+")
CLOSE_LINE_BEFORE_HOP = True       # press Escape before hopping if the typing line is still open


def apply_overrides(args):
    """V6: handles  --set NAME=VALUE  (any CONFIG value). Returns (remaining_args, applied_list)."""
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
#  LOGGING   (say = terminal + file, debug = file only)
# =====================================================================================

_ANSI = {"red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36",
         "white": "97", "grey": "90", "bold": "1"}
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_EMOJI = dict(hop="🌍", players="👥", click="🔍", white="⚪", red="🔴", green="🟢", skip="⏩", none="➖",
              warn="⚠ ", alert="🚨", ok="✔", bad="✘", ocr="🔤", start="🚀", stop="🛑", log="📝", chat="💬")
_PLAIN = dict(hop="[HOP]", players="[PLAYERS]", click="[CHECK]", white="(W)", red="(R)", green="(G)",
              skip="[skip]", none="[--]", warn="[!]", alert="[ALERT]", ok="OK", bad="X", ocr="[OCR]",
              start=">>", stop="[STOP]", log="[LOG]", chat="[CHAT]")
_log_ready = False


def ic(name):
    return (_EMOJI if USE_EMOJI else _PLAIN)[name]


def paint(text, *styles):
    if not USE_COLOR:
        return text
    codes = ";".join(_ANSI[s] for s in styles)
    return f"\033[{codes}m{text}\033[0m"


def pc_name():
    return PC_NAME or socket.gethostname()


def log_path():
    return os.path.join(BASE_DIR, LOG_DIR, LOG_FILE_NAME) if LOG_DIR else os.path.join(BASE_DIR, LOG_FILE_NAME)


def _prepare_log_dir():
    global _log_ready
    folder = os.path.dirname(log_path())
    os.makedirs(folder, exist_ok=True)
    gi = os.path.join(folder, ".gitignore")
    if AUTO_GITIGNORE_LOGS and LOG_DIR and not os.path.exists(gi):
        with open(gi, "w", encoding="utf-8") as f:
            f.write("*\n")                      # ignores everything in this folder (logs + debug pictures)
    _log_ready = True


def _file_write(level, text):
    try:
        if not _log_ready:
            _prepare_log_dir()
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path(), "a", encoding="utf-8") as f:
            for line in _ANSI_RE.sub("", str(text)).split("\n"):
                if line.strip():
                    f.write(f"{stamp} [{pc_name()}] {level:5s} {line}\n")
    except OSError:
        pass


def _term(text, stamp=True):
    lines = str(text).split("\n")
    pad = " " * 10
    first = (paint(time.strftime("%H:%M:%S"), "grey") + "  ") if stamp else pad
    print(first + lines[0], flush=True)
    for line in lines[1:]:
        print(pad + line, flush=True)


def say(text, level="INFO"):
    """Terminal AND file."""
    _term(text)
    _file_write(level, text)


def debug(text):
    """File always; terminal only when TERMINAL_MODE == 'full'."""
    _file_write("DEBUG", text)
    if TERMINAL_MODE == "full":
        _term(paint(str(text), "grey"))


def blank():
    print("", flush=True)


def setup_terminal():
    """V6: emoji / box characters need UTF-8; ANSI colors need VT mode on old Windows consoles."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        os.system("")
    except Exception:
        pass


def print_banner(overrides):
    w = 58
    title = f"SCOUT BOT  v{VERSION}   ·   PC: {pc_name()}"
    if USE_EMOJI:
        top, mid, bot = "╔" + "═" * w + "╗", "║" + title.center(w) + "║", "╚" + "═" * w + "╝"
    else:
        top, mid, bot = "+" + "-" * w + "+", "|" + title.center(w) + "|", "+" + "-" * w + "+"
    blank()
    print(paint(top, "cyan"), flush=True)
    print(paint(mid, "cyan", "bold"), flush=True)
    print(paint(bot, "cyan"), flush=True)
    say(f"{ic('start')} rules: hop if players < {MIN_PLAYERS} or > {MAX_PLAYERS} (a stack = 1 player)  ·  "
        f"skip level < {MIN_LEVEL}")
    if GREET_ENABLED:
        say(f"{ic('chat')} on GREEN: greet (next greeting #{chat_next_index() + 1} of {len(GREETINGS)})  ·  "
            f"alarm only on a reply  ·  hop after {REPLY_TIMEOUT}s of silence")
    else:
        say(f"{ic('chat')} greeting is OFF: a green player = alarm at once")
    say(f"{ic('log')} log file: {log_path()}   (terminal mode: {TERMINAL_MODE})")
    if overrides:
        say(f"{ic('warn')} command-line overrides: {', '.join(overrides)}")
    say("   stop with Ctrl+C, or slam the mouse into a screen corner")
    blank()


# =====================================================================================
#  NOTIFICATIONS
# =====================================================================================

def push_notify(message):
    try:
        if DISCORD_WEBHOOK_URL:
            data = json.dumps({"content": f"[{pc_name()}] {message}"}).encode("utf-8")
            req = urllib.request.Request(
                DISCORD_WEBHOOK_URL, data=data,
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
            urllib.request.urlopen(req, timeout=8).read()
        if NTFY_TOPIC:
            req = urllib.request.Request(
                "https://ntfy.sh/" + NTFY_TOPIC, data=f"[{pc_name()}] {message}".encode("utf-8"),
                headers={"Title": "Scout bot"})
            urllib.request.urlopen(req, timeout=8).read()
    except Exception as e:
        say(f"{ic('warn')} push notification failed: {e}", "WARN")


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
            debug(f"[ALARM] could not play {ALARM_FILE}: {e}  (using beeps instead)")
    try:
        import winsound
        for _ in range(4):
            winsound.Beep(1300, 250)
            time.sleep(0.1)
    except Exception:
        print("\a", end="", flush=True)


def alert_and_wait(reason):
    bar = paint(("█" if USE_EMOJI else "#") * 60, "red", "bold")
    blank()
    head = paint(ic("alert") + "  ALERT", "red", "bold") + "  " + paint(reason, "red", "bold")
    say(bar + "\n" + head + "\n   bot is PAUSED (no clicks, no hops). The alarm repeats until you press Ctrl+C.\n" + bar,
        "ALERT")
    blank()
    push_notify(f"[scout bot] {reason}")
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


def strip_region():
    """V6: where the black 'Please wait' box appears (automatic unless STRIP is set)."""
    return STRIP or (GAME_REGION[0], GAME_REGION[1], 260, 36)


# =====================================================================================
#  NAME READING (OCR)
# =====================================================================================

_ocr_warned = False


def ocr_status():
    """Shows whether name reading works. Returns True/False."""
    if not OCR_ENABLED:
        say(f"{ic('ocr')} OCR is switched OFF in the config. Names/levels will show '?' and the level filter is off.",
            "WARN")
        return False
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        say(f"{ic('ocr')} OCR {paint(ic('ok') + ' ready', 'green')} (Tesseract {pytesseract.get_tesseract_version()})")
        return True
    except Exception as e:
        say(f"{ic('ocr')} OCR {paint(ic('bad') + ' NOT WORKING', 'red', 'bold')} -> names/levels show '?' and the level "
            f"filter is OFF   ({type(e).__name__}: {e})", "WARN")
        say("   FIX: winget install --id UB-Mannheim.TesseractOCR -e   +   python -m pip install pytesseract   "
            "(check TESSERACT_CMD)", "WARN")
        return False


def _ocr_raw(img, use_cyan_mask=False, psm=7, scale=4, bright_thresh=None, debug_name=None):
    """Core OCR. Returns the text WITH line breaks ('' if OCR is off/missing/unreadable).
    bright_thresh: keep only pixels whose brightest color channel >= this value (menu text is pure bright
    colors on a dark box)."""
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
            th = 255 - th                                      # text white on black -> black on white
        else:
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            if th.mean() < 127:                                # tesseract likes dark text on white
                th = 255 - th
        th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        if DEBUG_SAVE_OCR_IMAGES and debug_name:
            if not _log_ready:
                _prepare_log_dir()
            cv2.imwrite(os.path.join(os.path.dirname(log_path()), f"ocr_debug_{debug_name}.png"), th)
        return pytesseract.image_to_string(
            th, config=f"--psm {psm} -c tessedit_char_whitelist="
                       "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-()\\ ")
    except Exception as e:
        if not _ocr_warned:
            say(f"{ic('warn')} OCR read failed ({type(e).__name__}: {e}). Names will show '?'.", "WARN")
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


def read_scout_name(img, box):
    """Each scouting box has TWO lines (label + name). Read it as lines and keep the LAST one."""
    x, y, w, h = box
    inner = img[y + 3:y + h - 3, x + 3:x + w - 6]
    if inner.size == 0:
        return ""
    raw = _ocr_raw(inner, psm=6, debug_name="scout")
    lines = [" ".join(l.split()) for l in raw.splitlines() if l.strip()]
    lines = [l for l in lines if norm_name(l)]
    return lines[-1] if lines else ""


_MENU_RE = re.compile(
    r"(?:Walk\s*here|Follow|Trade\s*with|Lookup|Investigate|Report)\s*(.+?)\s*\(\s*level\W{0,3}(\d{1,3})", re.I)


def parse_menu_text(raw):
    """Menu OCR text -> [{'name', 'level'}, ...] in menu order, each person once."""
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
    """Reads the open right-click menu around the click point.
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
    ocr_status()
    tags = find_cyan_name_tags(grab(GAME_REGION))
    say(f"[OCR-TEST] {len(tags)} game tag(s):")
    for t in tags:
        say(f"   id {t['id']}  OCR reads: '{ocr_text(t['img'], True) or '?'}'")
    scout = grab(SCOUT_REGION)
    entries = find_entries(scout)
    say(f"[OCR-TEST] {len(entries)} scouting box(es):")
    for (x, y, w, h, color) in entries:
        say(f"   {color:5s} box name reads: '{read_scout_name(scout, (x, y, w, h)) or '?'}'")
    px, py = pyautogui.position()
    players, raw = read_menu(px, py, retries=0)
    say(f"[OCR-TEST] menu around the mouse ({px},{py}): {describe_menu(players, raw)}")
    say("[OCR-TEST] For the menu use:  python scout_bot.py --menu-test")


def menu_test():
    ocr_status()
    say("[MENU-TEST] In 8 s I read the menu around the mouse. Right-click a player/stack in the game NOW "
        "and do not move the mouse.")
    time.sleep(8)
    px, py = pyautogui.position()
    players, raw = read_menu(px, py)
    say(f"[MENU-TEST] mouse at ({px},{py}): {describe_menu(players, raw)}")
    if DEBUG_SAVE_OCR_IMAGES:
        say(f"[MENU-TEST] saved what Tesseract saw to {os.path.dirname(log_path())}")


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
    say(f"[STEP2] found {len(tags)} tag(s): {[t['id'] for t in tags]}")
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
    say(f"[DRY] {count} tag(s), ids: {[t['id'] for t in tags]}")
    if count < MIN_PLAYERS:
        say("[DRY] rule: nobody here -> would HOP")
    elif count > MAX_PLAYERS:
        say(f"[DRY] rule: more than {MAX_PLAYERS} -> would HOP")
    else:
        say("[DRY] rule: OK -> would check players one by one")
    for t in tags:
        px, py = click_point(t, 0)
        say(f"[DRY] tag {t['id']} name OCR '{ocr_text(t['img'], True) or '?'}' box={t['box']} "
            f"-> would click ({px}, {py})")
    say(f"[DRY] Scouting window boxes right now: {[e[4] for e in find_entries(grab(SCOUT_REGION))]}")
    if tags and MIN_PLAYERS <= count <= MAX_PLAYERS:
        px, py = click_point(tags[0], 0)
        pyautogui.moveTo(px, py, duration=0.3)
        say(f"[DRY] mouse moved to ({px}, {py}); no click sent")


def click_test():
    tags, _ = detect_players()
    if not tags:
        say("[CLICKTEST] no tags visible")
        return
    px, py = click_point(tags[0], 0)
    say(f"[CLICKTEST] double right-click at ({px}, {py}) in 3 s ...")
    time.sleep(3)
    double_right_click(px, py)
    time.sleep(MENU_RENDER_WAIT)
    players, raw = read_menu(px, py)
    say(f"[CLICKTEST] menu: {describe_menu(players, raw)}")
    say("[CLICKTEST] done. Is a right-click menu open? Did the scouting window react?")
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
VK = {"ctrl": 0x11, "shift": 0x10, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
      "enter": 0x0D, "backspace": 0x08, "escape": 0x1B}      # V7: enter/backspace/escape for chat typing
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
    """Hops one world. All sub-steps go to the FILE log only. Returns True/False."""
    strip = strip_region()
    if FOCUS_CLICK:
        pyautogui.click(*FOCUS_CLICK)
        time.sleep(0.3)

    t = time.time()
    while classify_box(tooltip_box_width(grab(strip))) and time.time() - t < 10:
        time.sleep(POLL)

    debug("[HOP] sending hotkey (Ctrl+Shift+Right)...")
    send_hop_hotkey()
    t0 = time.time()
    state = "WAIT_START"
    absent = 0
    max_w = 0

    while True:
        elapsed = time.time() - t0
        w = tooltip_box_width(grab(strip))
        kind = classify_box(w)
        max_w = max(max_w, w)

        if elapsed > TOTAL_TIMEOUT:
            debug(f"[HOP] FAIL: timed out in state {state} (widest box seen: {max_w}px)")
            return False

        if state == "WAIT_START":
            if kind == "loading":
                state = "LOADING"
                debug("[HOP] saw 'Loading - please wait.' box")
            elif kind == "please":
                state = "WAIT_LOADING"
                debug("[HOP] saw 'Please wait...' box, waiting for 'Loading' box")
            elif elapsed > START_TIMEOUT:
                debug(f"[HOP] FAIL: hop never started (widest box seen: {max_w}px)")
                return False
        elif state == "WAIT_LOADING":
            if kind == "loading":
                state = "LOADING"
                debug("[HOP] saw 'Loading - please wait.' box")
        elif state == "LOADING":
            absent = 0 if kind == "loading" else absent + 1
            if absent >= ABSENT_POLLS:
                debug("[HOP] 'Loading' box is gone, letting players render...")
                time.sleep(SETTLE)
                debug(f"[HOP] OK in {time.time() - t0:.1f}s")
                return True
        time.sleep(POLL)


def monitor_hop():
    say(f"[MONITOR] watching {strip_region()}. Hop by hand. Ctrl+C to stop.")
    last = -99
    while True:
        w = tooltip_box_width(grab(strip_region()))
        if abs(w - last) > 3:
            say(f"box width={w:3d} -> {classify_box(w) or 'none'}")
            last = w
        time.sleep(POLL)


def record_hop(seconds=20):
    say(f"[RECORD] {seconds}s. Hop by hand within the next 20 s.")
    time.sleep(2)
    t0, last_w = time.time(), -99
    while time.time() - t0 < seconds:
        w = tooltip_box_width(grab(strip_region()))
        if abs(w - last_w) > 3:
            say(f"{time.time() - t0:5.1f}s box width={w}")
            last_w = w
        time.sleep(POLL)
    say("[RECORD] done")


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
    """ALL scouting boxes that changed, top to bottom: [(changed_pixels, color, (x,y,w,h)), ...].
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
        say(f"{name:5s} box x={x} y={y} w={w} h={h}  name: '{read_scout_name(img, (x, y, w, h)) or '?'}'")
    say(f"[STEP5] capture size {img.shape[1]}x{img.shape[0]}; boxes top to bottom: {[e[4] for e in entries]}")


def watch_scout():
    say("[WATCH] watching the scouting window. Check players by hand. Ctrl+C to stop.")
    before = grab(SCOUT_REGION)
    while True:
        after, changed = wait_for_name_change(before)
        if changed:
            items = read_changed_entries(before, after)
            say("[WATCH] name change -> " + ", ".join(
                f"{c.upper()}: '{read_scout_name(after, b) or '?'}'" for (_, c, b) in items))
            before = after


# =====================================================================================
#  PAIRING scouting boxes <-> menu people, level filter, pretty check box
# =====================================================================================

def pair_results(menu_players, scout_items):
    """For every changed scouting box find the person in the right-click menu.
    1) best name similarity (>= NAME_MATCH_RATIO)  2) leftovers by ORDER if the counts are equal
    3) V6: leftovers by ORDER against only the people at/above MIN_LEVEL (the plugin may not list low levels).
    Returns one dict per scouting box (top to bottom)."""
    assign, used, pairs = {}, set(), []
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
    elif left_s:
        elig = [i for i in left_m if menu_players[i]["level"] >= MIN_LEVEL]
        if len(left_s) == len(elig):
            for si, mi in zip(left_s, elig):
                assign[si] = (mi, "BY ORDER")
                used.add(mi)

    results = []
    for si, s in enumerate(scout_items):
        mi, how = assign.get(si, (None, "NO MENU ENTRY"))
        level = menu_players[mi]["level"] if mi is not None else None
        results.append({
            "color": s["color"],
            "scout_name": s["name"],
            "menu_index": mi,
            "menu_name": menu_players[mi]["name"] if mi is not None else "",
            "level": level,
            "how": how,
            "skipped": level is not None and level < MIN_LEVEL,
        })
    return results


def result_name(r, fallback=""):
    return r["menu_name"] or r["scout_name"] or fallback or "?"


def _lvl(level):
    return f"{level:>3}" if level is not None else "  ?"


def render_check_box(tag_name, menu_players, results):
    """V6: the pretty CHECKED box (one row per person, skipped low levels included)."""
    h, v, tl, bl = ("─", "│", "┌─", "└─") if USE_EMOJI else ("-", "|", "+-", "+-")
    n = max(len(menu_players), len(results))
    title = "CHECKED" + (f"  ·  stack of {n}" if n > 1 else "")
    lines = [paint(f"{tl} ", "grey") + paint(title, "bold") + " " + paint(h * max(4, 46 - len(title)), "grey")]
    used = {r["menu_index"] for r in results if r["menu_index"] is not None}
    for r in results:
        name = result_name(r, tag_name)[:18]
        if r["skipped"]:
            row = paint(f"{ic('skip')} skip   {name:<18} lvl {_lvl(r['level'])}   (below {MIN_LEVEL})", "grey")
        else:
            col = r["color"]
            label = paint(f"{col.upper():<5}", {"green": "green", "red": "red", "white": "white"}[col], "bold")
            note = "" if (r["how"] == "MATCH" or not menu_players) else paint(f"   ~ paired {r['how'].lower()}", "yellow")
            row = f"{ic(col)} {label}  {name:<18} lvl {_lvl(r['level'])}{note}"
        lines.append(paint(v, "grey") + " " + row)
    for i, p in enumerate(menu_players):                 # low-level people with no scouting box
        if i not in used and p["level"] < MIN_LEVEL:
            lines.append(paint(v, "grey") + " " + paint(
                f"{ic('skip')} skip   {p['name'][:18]:<18} lvl {_lvl(p['level'])}   (below {MIN_LEVEL})", "grey"))
    lines.append(paint(f"{bl} ", "grey") + paint(f"{ic('ok')} added to checked list", "green"))
    return "\n".join(lines)


def log_check_details(st, tag, tag_name, menu_players, menu_raw, results, changed_items):
    """Everything about a check, for the FILE log only (debugging)."""
    debug(f"[CHECK] world #{st.worlds_visited} tag {tag['id']} head-tag OCR '{tag_name or '?'}' "
          f"| menu people: {len(menu_players)} | scouting boxes changed: {len(results)}")
    debug(f"[CHECK] raw menu OCR: '{menu_raw}'")
    for i, (r, (n, _, b)) in enumerate(zip(results, changed_items), 1):
        debug(f"[CHECK]  {i}) color={r['color']} changed_px={n} box={b} scout_name='{r['scout_name'] or '?'}' "
              f"menu_name='{r['menu_name'] or '?'}' level={r['level']} pairing={r['how']} "
              f"name_compare={compare_names(r['menu_name'], r['scout_name'])} skipped={r['skipped']}")
    used = {r["menu_index"] for r in results if r["menu_index"] is not None}
    missing = [p["name"] for i, p in enumerate(menu_players) if i not in used]
    if missing:
        debug(f"[CHECK] in menu but no scouting change: {missing}")
    debug(f"[CHECK] session totals: people_checked={st.total_checked} colors={st.color_counts}")


# =====================================================================================
#  V7: CHAT - greetings, typing, reply watching   (STEP 7: built from the tested scripts 7.1 - 7.10)
# =====================================================================================

user32.VkKeyScanW.restype = ctypes.c_short       # V7: needed by chat_type_char (returns a signed short)


def chat_abs(rel):
    """V7: a region given relative to GAME_REGION -> absolute SCREEN coordinates."""
    return (GAME_REGION[0] + rel[0], GAME_REGION[1] + rel[1], rel[2], rel[3])


# ---- OCR for chat text (no character whitelist: chat has ':' '?' and so on) ----------------

def chat_ocr(img, psm, scale):
    """V7: returns the raw OCR text with line breaks ('' if OCR is off or fails)."""
    global _ocr_warned
    if not OCR_ENABLED:
        return ""
    try:
        import pytesseract
        if TESSERACT_CMD:
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        gray = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None, fx=scale, fy=scale,
                          interpolation=cv2.INTER_CUBIC)
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if th.mean() < 127:                                  # tesseract wants dark text on white
            th = 255 - th
        th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
        return pytesseract.image_to_string(th, config=f"--psm {psm}")
    except Exception as e:
        if not _ocr_warned:
            say(f"{ic('warn')} OCR read failed ({type(e).__name__}: {e}). Chat cannot be read.", "WARN")
            _ocr_warned = True
        return ""


def read_typing_line():
    return " ".join(chat_ocr(grab(chat_abs(CHAT_INPUT_REL)), 7, 4).split())


_TIMESTAMP = re.compile(r"^\W{0,2}\d{1,2}\s*[:.]\s*\d{2}\W{0,2}\s*")      # "[00:41] " at the start of a line


def read_chat_lines():
    """The visible chat message lines, timestamps removed, junk lines dropped."""
    out = []
    for line in chat_ocr(grab(chat_abs(CHAT_AREA_REL)), 6, 3).splitlines():
        line = _TIMESTAMP.sub("", " ".join(line.split()))
        if sum(ch.isalnum() for ch in line) >= 3:
            out.append(line)
    return out


def similar(a, b):
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def text_similarity(typed, line):
    """How much of `typed` is in `line` (1.0 = fully contained)."""
    after = line.split(":", 1)[1] if ":" in line else line
    if norm_name(typed) and norm_name(typed) in norm_name(line):
        return 1.0
    return similar(typed, after)


def typing_line_state(text):
    low = text.lower()
    if "press" in low or "enter to" in low or "to chat" in low:
        return "closed"
    return "open" if ":" in text else "unknown"


# ---- keyboard (human-like) ----------------------------------------------------------------

def chat_tap(name):
    if CHAT_BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        try:
            pyautogui.press(name)
        finally:
            pyautogui.PAUSE = old
        return
    _send_key(VK[name])
    try:
        time.sleep(random.uniform(0.03, 0.08))
    finally:
        _send_key(VK[name], up=True)


def chat_type_char(ch):
    if CHAT_BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        try:
            pyautogui.write(ch)
        finally:
            pyautogui.PAUSE = old
        return
    r = user32.VkKeyScanW(ord(ch))
    if r == -1 or (r & 0xFF) == 0xFF:
        raise ValueError(f"cannot type {ch!r}")
    vk, shift = r & 0xFF, bool((r >> 8) & 1)
    if shift:
        _send_key(VK["shift"])
        time.sleep(random.uniform(0.02, 0.05))
    try:
        _send_key(vk)
        time.sleep(random.uniform(0.03, 0.08))
        _send_key(vk, up=True)
    finally:
        if shift:
            time.sleep(random.uniform(0.02, 0.05))
            _send_key(VK["shift"], up=True)


def _key_gap():
    return max(CHAT_TYPE_DELAY_MIN, random.gauss(CHAT_TYPE_DELAY_MEAN, CHAT_TYPE_DELAY_SD))


def human_type(text):
    """Types with random gaps, rare long pauses and rare self-corrected typos. Returns (gaps, typos)."""
    gaps, typos = [], 0
    for ch in text:
        if CHAT_TYPO_CHANCE and ch.isalpha() and random.random() < CHAT_TYPO_CHANCE:
            chat_type_char(random.choice("abcdefghijklmnopqrstuvwxyz"))      # wrong key ...
            time.sleep(_key_gap() * random.uniform(1.5, 3.0))                # ... notice it ...
            chat_tap("backspace")                                            # ... delete it ...
            time.sleep(_key_gap() * 1.2)
            typos += 1
        chat_type_char(ch)                                                   # ... the right key
        d = _key_gap() + (random.uniform(*CHAT_PAUSE_RANGE) if random.random() < CHAT_PAUSE_CHANCE else 0)
        gaps.append(d)
        time.sleep(d)
    return gaps, typos


def erase_typed(count):
    for _ in range(count + 3):
        chat_tap("backspace")
        time.sleep(0.03)


# ---- greeting list + memory of the last one used (7.1) ------------------------------------

def chat_state_path():
    return os.path.join(os.path.dirname(log_path()), CHAT_STATE_FILE_NAME)


def load_chat_state():
    try:
        with open(chat_state_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_chat_state(state):
    """Written to a temp file first, then swapped in, so a crash can never leave a half-written memory."""
    if not _log_ready:
        _prepare_log_dir()
    path = chat_state_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, path)


def clean_chat_name(name):
    return re.sub(r"[^A-Za-z0-9 _\-]", "", name or "").strip() or "mate"


def chat_next_index(state=None):
    state = load_chat_state() if state is None else state
    return int(state.get("next", 0)) % len(GREETINGS)


def next_greeting(name):
    """Returns (text, index, state). Nothing is remembered until commit_greeting()."""
    state = load_chat_state()
    idx = chat_next_index(state)
    return GREETINGS[idx].replace("{name}", clean_chat_name(name)), idx, state


def commit_greeting(state, idx, text):
    state["next"] = (idx + 1) % len(GREETINGS)
    state["last_text"] = text
    state["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_chat_state(state)


# ---- sending (7.5 + 7.6 + 7.8) -----------------------------------------------------------

def open_typing_line():
    """V7.1: focus the typing line the way the tested 7.4-7.6 script did: just CLICK it, then type. No OCR gate.
    CHAT_FOCUS_CLICKS = 2 because with a right-click menu open the first click may only close the menu;
    a click on an already open typing line is harmless. CHAT_FOCUS_MODE "enter" = press Enter only if the line
    reads closed, "none" = do nothing (line already open). Always returns a text (never fails here: the check
    that the text really arrived is done after typing)."""
    if CHAT_FOCUS_MODE == "none":
        return "no focus action (CHAT_FOCUS_MODE none)"
    if CHAT_FOCUS_MODE == "enter":
        state = typing_line_state(read_typing_line())
        if state == "open":
            return "line already open, Enter NOT pressed"
        chat_tap("enter")
        time.sleep(0.5)
        return f"line was '{state}', pressed Enter once"
    x, y, w, h = chat_abs(CHAT_INPUT_REL)
    pyautogui.moveTo(x + w // 2 + random.randint(-20, 20), y + h // 2, duration=random.uniform(0.15, 0.3))
    for i in range(max(1, CHAT_FOCUS_CLICKS)):
        pyautogui.click()
        time.sleep(0.45)
    return f"clicked the typing line {max(1, CHAT_FOCUS_CLICKS)}x at ({x + w // 2}, {y + h // 2})"


def send_message(text):
    """Returns (stage, chat_lines). stage: 'not_opened' | 'verify_failed' | 'sent' | 'sent_unconfirmed'."""
    if len(text) > CHAT_MAX_LEN:
        debug(f"[CHAT] WARNING: {len(text)} chars, the game cuts at {CHAT_MAX_LEN}")
    time.sleep(random.uniform(*CHAT_PRE_TYPE_DELAY))
    how = open_typing_line()
    debug(f"[CHAT] focus: {how}  | typing line reads '{read_typing_line()}'")

    t0 = time.time()
    try:
        gaps, typos = human_type(text)
    except Exception as e:
        debug(f"[CHAT] typing failed: {type(e).__name__}: {e} -> erasing, NOT sent")
        erase_typed(len(text))
        return "verify_failed", []
    debug(f"[CHAT] typed '{text}' in {time.time() - t0:.1f}s, key gaps {min(gaps):.2f}-{max(gaps):.2f}s, "
          f"typos corrected: {typos}")
    time.sleep(0.3)
    seen = read_typing_line()
    ratio = text_similarity(text, seen)
    debug(f"[CHAT] typing line reads '{seen}' (similarity {ratio:.2f})")
    if ratio < CHAT_VERIFY_RATIO:
        debug("[CHAT] typed text not found in the typing line -> erased, NOT sent")
        erase_typed(len(text))
        return "verify_failed", []

    time.sleep(random.uniform(*CHAT_PRE_SEND_DELAY))
    chat_tap("enter")
    time.sleep(1.3)
    lines = read_chat_lines()
    in_chat = any(text_similarity(text, l) >= 0.7 for l in lines)
    debug(f"[CHAT] Enter pressed. Our line {'SEEN in chat' if in_chat else 'not confirmed by OCR (probably sent)'}")
    return ("sent" if in_chat else "sent_unconfirmed"), lines


def close_typing_line():
    """V7: before hopping, an open (empty) typing line could swallow the hop hotkey -> Escape closes it."""
    if not CLOSE_LINE_BEFORE_HOP:
        return
    if typing_line_state(read_typing_line()) == "open":
        chat_tap("escape")
        time.sleep(0.3)
        debug("[CHAT] typing line was still open -> pressed Escape to close it before hopping")


# ---- reply watching (7.9) ----------------------------------------------------------------

LINE_RE = re.compile(r"^(?P<name>[A-Za-z0-9 _\-]{1,24}?)\s*:\s*(?P<text>.+)$")


def is_known_line(line, known):
    n = norm_name(line)
    return any(similar(line, k) >= KNOWN_RATIO or (len(n) >= 6 and n in norm_name(k)) for k in known)


def classify_chat_line(line, sent_text, target):
    """Returns (is_a_real_reply, why)."""
    low = line.lower()
    for pat in IGNORE_PATTERNS:
        if re.search(pat, low):
            return False, "game/spam line, ignored"
    m = LINE_RE.match(line)
    speaker, said = (m.group("name").strip(), m.group("text").strip()) if m else ("", "")
    if text_similarity(sent_text, said or line) >= OWN_TEXT_RATIO:
        return False, "looks like our own text"
    if speaker and OWN_NAME and similar(speaker, OWN_NAME) >= OWN_MATCH_RATIO:
        return False, "our own name"
    if not speaker:
        return False, "no 'Name: text' format"
    if REPLY_FROM_TARGET_ONLY and similar(speaker, target) < TARGET_MATCH_RATIO:
        return False, f"from '{speaker}', not the target"
    return True, f"message from '{speaker}'"


def wait_for_reply(sent_text, target, known):
    """Returns the reply line, or None on timeout."""
    area = chat_abs(CHAT_AREA_REL)
    prev, t0, last_note = grab(area), time.time(), time.time()
    debug(f"[CHAT] watching the chat for a reply ({REPLY_TIMEOUT} s) ...")
    while time.time() - t0 < REPLY_TIMEOUT:
        time.sleep(REPLY_POLL)
        cur = grab(area)
        changed = int((cv2.absdiff(prev, cur).max(axis=2) > 40).sum())
        prev = cur
        if changed < CHAT_DIFF_PIXELS:
            if time.time() - last_note >= 10:
                last_note = time.time()
                debug(f"[CHAT] ... still waiting ({int(time.time() - t0)} s)")
            continue
        time.sleep(0.3)                                   # let the new line finish drawing
        prev = grab(area)
        for line in read_chat_lines():
            if is_known_line(line, known):
                continue
            ok, why = classify_chat_line(line, sent_text, target)
            debug(f"[CHAT] new line: '{line}' -> {why}")
            known.append(line)
            if not ok:
                continue
            time.sleep(0.7)                               # confirm it is real and not OCR noise
            if any(similar(line, a) >= 0.8 for a in read_chat_lines()):
                return line
            debug("[CHAT] (not seen again, treated as OCR noise)")
    return None


# ---- 7.10 greet and wait, 7.11 the green-player handler --------------------------------------

def greet_and_wait(target_name, wait=True):
    """Result dict: result = 'replied' | 'no_reply' | 'send_failed' (| 'sent' when wait=False)."""
    text, idx, state = next_greeting(target_name)
    say(f"{ic('chat')} greeting {paint('#' + str(idx + 1), 'bold')} of {len(GREETINGS)}: "
        f"{paint(repr(text), 'cyan')}")
    stage, lines = send_message(text)
    if stage in ("not_opened", "verify_failed"):
        return {"result": "send_failed", "message": text, "reply": None, "stage": stage}
    commit_greeting(state, idx, text)                     # remembered only after Enter was pressed
    say(f"{ic('chat')} sent {paint(ic('ok'), 'green')}"
        + ("" if stage == "sent" else paint("  (not confirmed by OCR, probably sent)", "yellow")))
    if not wait:
        return {"result": "sent", "message": text, "reply": None, "stage": stage}
    say(f"{ic('chat')} waiting up to {REPLY_TIMEOUT} s for a reply ...")
    reply = wait_for_reply(text, target_name, list(lines) or read_chat_lines())
    if reply:
        return {"result": "replied", "message": text, "reply": reply, "stage": stage}
    return {"result": "no_reply", "message": text, "reply": None, "stage": stage}


def handle_green_target(name, who):
    """V7: a GREEN player was found. Greets, waits, then:
         replied      -> ALARM (never returns, repeats until Ctrl+C)
         send_failed  -> ALARM (never returns): a target was found but could not be greeted
         no_reply     -> returns the result dict; the caller hops to the next world."""
    res = greet_and_wait(name)
    debug(f"[CHAT] outcome for '{name}': {res['result']} (stage {res['stage']}) message='{res['message']}' "
          f"reply={res['reply']!r}")
    if res["result"] == "replied":
        say(f"{ic('chat')} {paint('REPLY', 'green', 'bold')}: {res['reply']}")
        alert_and_wait(f"REPLY from the GREEN player's world! Target: {who}. Chat line: {res['reply']}")
    if res["result"] == "send_failed":
        say(f"{ic('warn')} {paint('could not send the greeting', 'red', 'bold')} ({res['stage']})", "WARN")
        alert_and_wait(f"GREEN TARGET FOUND: {who} - but the greeting could NOT be sent ({res['stage']}). "
                       "Go and talk to them yourself!")
    say(f"{ic('none')} {paint('no reply', 'yellow')} from {name} in {REPLY_TIMEOUT} s  → next world")
    close_typing_line()
    return res


# ---- test modes (7.1 - 7.11) -------------------------------------------------------------------

def chat_countdown(msg, secs=5):
    say(f"{msg} Starting in {secs} s - click into the RuneLite window now (mouse into a corner = abort).")
    time.sleep(secs)


def arg_after(args, flag, default="Endoflife"):
    i = args.index(flag)
    return args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else default


def greet_list():
    """7.1: shows the greeting list and which one is next."""
    nxt = chat_next_index()
    for i, g in enumerate(GREETINGS):
        say(f"{i + 1:2d}. {g}{'   <-- NEXT' if i == nxt else ''}")
    last = load_chat_state()
    if last.get("last_text"):
        say(f"last sent: '{last['last_text']}' at {last.get('last_time', '?')}")


def greet_reset():
    try:
        os.remove(chat_state_path())
        say("greeting memory cleared - the next greeting is #1")
    except OSError:
        say("nothing to clear")


def read_chat_test():
    """7.3: prints the chat lines whenever they change (add --once to read one time). Sends nothing."""
    ocr_status()
    say(f"[READ-CHAT] message area (screen) = {chat_abs(CHAT_AREA_REL)}. Nothing is sent. Ctrl+C stops.")
    last = None
    while True:
        lines = read_chat_lines()
        if lines != last:
            say("-" * 50)
            for i, l in enumerate(lines or ["(no lines read)"], 1):
                say(f"   {i:2d}. {l}")
            last = lines
        if "--once" in sys.argv:
            return
        time.sleep(2.0)


def line_state_test():
    """7.4: reads the typing line a few times and says open / closed / unknown. Sends nothing."""
    ocr_status()
    say(f"[LINE-STATE] typing line (screen) = {chat_abs(CHAT_INPUT_REL)}. Open and close it by hand. Ctrl+C stops.")
    while True:
        t = read_typing_line()
        say(f"reads '{t}' -> {typing_line_state(t)}")
        time.sleep(1.5)


def timing_test():
    """7.5-7.7: opens the line safely, types with typos, checks the text, erases. Sends NOTHING."""
    chat_countdown("[TIMING-TEST] types with typos, erases, sends NOTHING.")
    texts = ["Yooo Endoflife", "ayoo sup Bob_1", "whats good Zezima", "howdy Mr Cool", "Endoflife you there?"]
    passed = 0
    for i, t in enumerate(texts, 1):
        how = open_typing_line()
        if how is None:
            say(f"{ic('warn')} could not open the typing line")
            return
        time.sleep(random.uniform(*CHAT_PRE_TYPE_DELAY))
        gaps, typos = human_type(t)
        time.sleep(0.3)
        seen = read_typing_line()
        ok = text_similarity(t, seen) >= CHAT_VERIFY_RATIO
        passed += ok
        say(f"run {i}: '{t}' -> line reads '{seen}'  gaps {min(gaps):.2f}-{max(gaps):.2f}s  typos {typos}  "
            f"{'PASS' if ok else 'FAIL'}")
        time.sleep(0.8)
        erase_typed(len(t))
        time.sleep(0.4)
    say(f"==== {passed}/{len(texts)} passed ====")


def send_test(name):
    """7.8: really sends the next greeting for `name` (no waiting)."""
    chat_countdown(f"[SEND-TEST] really sends the next greeting for '{name}'.")
    res = greet_and_wait(name, wait=False)
    say(f"result: {res['result']} (stage: {res['stage']}) message: '{res['message']}'")


def reply_test():
    """7.9: sends nothing, watches the chat for REPLY_TIMEOUT s. Ask a 2nd account to type."""
    chat_countdown(f"[REPLY-TEST] sends nothing, watches {REPLY_TIMEOUT} s. Ask a 2nd account to type in chat.")
    reply = wait_for_reply("(nothing sent)", "", read_chat_lines())
    if reply:
        alert_and_wait(f"reply detected: {reply}")
    say("timeout, no reply seen")


def fake_green(name):
    """7.11: the SAME code path as a real green player (greet, wait, alarm / no-reply), but nothing is scanned,
    clicked or hopped. Sends one REAL chat message: use a quiet world and a spare account."""
    chat_countdown(f"[FAKE-GREEN] pretends '{name}' is GREEN: greets, waits {REPLY_TIMEOUT} s.")
    handle_green_target(name, f"{name} (FAKE green)")
    say(f"[FAKE-GREEN] no reply -> the real bot would now hop to the next world. Test finished.")


def chat_coords_tool():
    """7.2: one screenshot, move the green (message area) and yellow (typing line) boxes until they fit.
    Keys: TAB switch box | w a s d move (capitals 5 px) | i k shorter/taller | j l narrower/wider | r retake | q quit."""
    extra_below, zoom = 170, 2
    boxes = {"area": list(CHAT_AREA_REL), "input": list(CHAT_INPUT_REL)}
    colors = {"area": (0, 255, 0), "input": (0, 255, 255)}
    names = {"area": "message area (green)", "input": "typing line (yellow)"}

    def take():
        gx, gy, gw, gh = GAME_REGION
        sw, sh = pyautogui.size()
        return grab((gx, gy, gw, min(gh + extra_below, sh - gy)))

    def draw(shot, cur):
        big = cv2.resize(shot, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
        cv2.rectangle(big, (0, 0), (GAME_REGION[2] * zoom - 1, GAME_REGION[3] * zoom - 1), (255, 128, 0), 1)
        for key, (x, y, w, h) in boxes.items():
            cv2.rectangle(big, (x * zoom, y * zoom), ((x + w) * zoom, (y + h) * zoom), colors[key],
                          2 if key == cur else 1)
        x, y, w, h = boxes[cur]
        cv2.rectangle(big, (0, big.shape[0] - 22), (big.shape[1], big.shape[0]), (0, 0, 0), -1)
        cv2.putText(big, f"moving: {names[cur]}  rel=({x},{y},{w},{h})  [TAB switch, q quit]",
                    (6, big.shape[0] - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.5, colors[cur], 1)
        return big

    say("[CHAT-COORDS] put the game exactly as the bot will see it (chat tab 'All'). Screenshot in 3 s ...")
    time.sleep(3)
    shot, cur = take(), "area"
    while True:
        cv2.imshow("chat coordinates", draw(shot, cur))
        k = cv2.waitKey(30) & 0xFF
        if k == 255:
            continue
        ch = chr(k) if 32 <= k < 127 else ""
        if k in (27, ord("q")):
            break
        if k == 9:
            cur = "input" if cur == "area" else "area"
            continue
        if ch == "r":
            cv2.destroyAllWindows()
            time.sleep(2)
            shot = take()
            continue
        step, c, b = (5 if ch.isupper() else 1), ch.lower(), boxes[cur]
        if c == "a":
            b[0] -= step
        elif c == "d":
            b[0] += step
        elif c == "w":
            b[1] -= step
        elif c == "s":
            b[1] += step
        elif c == "j":
            b[2] = max(5, b[2] - step)
        elif c == "l":
            b[2] += step
        elif c == "i":
            b[3] = max(3, b[3] - step)
        elif c == "k":
            b[3] += step
    cv2.destroyAllWindows()
    say("==== RESULT: paste these two lines into CONFIG (or use --set) ====")
    say(f"CHAT_AREA_REL  = {tuple(boxes['area'])}")
    say(f"CHAT_INPUT_REL = {tuple(boxes['input'])}")
    a, i = boxes["area"], boxes["input"]
    say(f"(absolute screen: area={chat_abs(tuple(a))}  input={chat_abs(tuple(i))})")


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
    """ONE terminal line per hop; the sub-steps are in the file log."""
    t0 = time.time()
    debug(f"[HOP] >>> going to the next world. Reason: {reason}")
    if hop_world():
        dt = time.time() - t0
        st.failed_hops = 0
        st.attempts.clear()
        st.world_assessed = False
        st.hops_without_check += 1
        st.worlds_visited += 1
        say(f"{ic('hop')} {paint('HOP', 'blue', 'bold')}  {reason}   {paint(ic('ok') + f' {dt:.1f}s', 'green')}")
        debug(f"[HOP] arrived in world #{st.worlds_visited} of this run. People checked so far: {st.total_checked}")
        if st.hops_without_check >= MAX_HOPS_WITHOUT_CHECK:
            alert_and_wait(f"{st.hops_without_check} hops in a row without checking anyone "
                           "(tags not detected? crowded/empty worlds?)")
    else:
        st.failed_hops += 1
        say(f"{ic('warn')} {paint('HOP FAILED', 'yellow', 'bold')} ({st.failed_hops}/{MAX_FAILED_HOPS})  {reason}",
            "WARN")
        if st.failed_hops >= MAX_FAILED_HOPS:
            alert_and_wait(f"{st.failed_hops} failed hops in a row (disconnected? in combat? hotkey?)")


def startup_checks():
    if grab(GAME_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("GAME_REGION looks black at startup")
    if grab(SCOUT_REGION).mean() < BLACK_SCREEN_MEAN:
        alert_and_wait("SCOUT_REGION looks black at startup (scouting window not visible?)")
    ocr_status()
    if GREET_ENABLED:                                  # V7: the chat boxes must be inside the screen
        sw, sh = pyautogui.size()
        for label, rel in (("CHAT_AREA_REL", CHAT_AREA_REL), ("CHAT_INPUT_REL", CHAT_INPUT_REL)):
            x, y, w, h = chat_abs(rel)
            if x < 0 or y < 0 or x + w > sw or y + h > sh:
                alert_and_wait(f"{label} {rel} is outside the screen ({sw}x{sh}); run --chat-coords again")
        line = read_typing_line()
        debug(f"[STARTUP] typing line reads '{line}' -> {typing_line_state(line)}; chat lines: {read_chat_lines()}")


def main_loop():
    st = SimpleNamespace(
        checked=set(), attempts={}, failed_hops=0, hops_without_check=0, no_change_streak=0,
        world_assessed=False, worlds_visited=1, total_checked=0, color_counts={},
    )
    blank()

    while True:
        ensure_screen_alive()
        tags, count = detect_players()
        debug(f"[LOOP] {count} player tag(s) on screen | checked list size: {len(st.checked)}")
        for t in tags:
            state = ("ALREADY CHECKED" if t["id"] in st.checked
                     else f"attempts {st.attempts.get(t['id'], 0)}/{MAX_ATTEMPTS_PER_PLAYER}")
            debug(f"[SEE]  tag {t['id']} at x={t['box'][0]} y={t['box'][1]}  -> {state}")

        if not st.world_assessed or RECHECK_COUNT_EVERY_LOOP:
            if count < MIN_PLAYERS:
                do_hop("nobody here (0 players)", st)
                continue
            if count > MAX_PLAYERS:
                do_hop(f"too many players ({count} > {MAX_PLAYERS})", st)
                continue
            st.world_assessed = True
            blank()
            say(f"{ic('players')} {paint(str(count), 'bold')} player{'s' if count != 1 else ''} in view "
                f"(limit {MAX_PLAYERS})  {paint('→ checking them one by one', 'grey')}")
            debug(f"[WORLD] {count} player(s) = within the limit")

        if count == 0:
            do_hop("no players visible any more", st)
            continue
        if not tags:
            debug("[LOOP] flicker (count says players, last frame shows none) - looking again")
            time.sleep(0.2)
            continue

        target = pick_target(tags, st)
        if target is None:
            do_hop("everyone here is checked", st)
            continue

        tid = target["id"]
        attempt = st.attempts.get(tid, 0)
        st.attempts[tid] = attempt + 1
        px, py = click_point(target, attempt)
        if not point_in_game(px, py):
            debug(f"[SKIP] player {tid}: click point ({px}, {py}) is outside the game view")
            continue

        st.hops_without_check = 0
        tag_name = ocr_text(target["img"], use_cyan_mask=True)
        say(f"{ic('click')} checking {paint(tag_name or '?', 'cyan', 'bold')}"
            + (paint(f"   (2nd try)", "yellow") if attempt > 0 else ""))
        debug(f"[CLICK] tag {tid} attempt {attempt + 1}/{MAX_ATTEMPTS_PER_PLAYER}, double right-click at ({px}, {py})")
        before = grab(SCOUT_REGION)
        double_right_click(px, py)

        time.sleep(MENU_RENDER_WAIT)
        menu_players, menu_raw = read_menu(px, py)
        debug(f"[MENU] {describe_menu(menu_players, menu_raw)}")

        # ---- V6: level filter -------------------------------------------------------------
        if menu_players:
            eligible = [p for p in menu_players if p["level"] >= MIN_LEVEL]
            if not eligible:
                st.checked.add(tid)
                names = ", ".join(f"{p['name']} {p['level']}" for p in menu_players)
                say(f"{ic('skip')} {paint('skipped', 'grey', 'bold')}  everyone here is below level {MIN_LEVEL}  "
                    f"{paint('(' + names + ')', 'grey')}")
                debug(f"[SKIP] tag {tid}: all menu people below MIN_LEVEL {MIN_LEVEL}: {names}")
                park_mouse(px, py)
                time.sleep(CHECK_PAUSE)
                continue
        else:
            say(f"{ic('warn')} {paint('could not read the right-click menu', 'yellow')} -> levels unknown, "
                "level filter NOT applied for this click", "WARN")

        debug(f"[WAIT] watching the scouting window for up to {SCOUT_WAIT}s ...")
        after, changed = wait_for_name_change(before)

        changed_items = read_changed_entries(before, after) if changed else []
        if changed and not changed_items:
            debug("[WARN] scouting window changed, but no name box contains the change")

        if not changed_items:
            st.no_change_streak += 1
            say(f"{ic('none')} {paint('no name change', 'yellow')} for {tag_name or '?'}  → next player"
                + (paint(f"   ({st.no_change_streak} in a row)", "yellow") if st.no_change_streak >= 3 else ""))
            debug(f"[RESULT] NO name change for '{tag_name or '?'}' (tag {tid}) -> {st.no_change_streak} in a row")
            park_mouse(px, py)
            if st.no_change_streak >= MAX_NO_CHANGE_STREAK:
                alert_and_wait(f"{st.no_change_streak} clicks in a row without a name change "
                               "(scouting tool closed? wrong click offset? window moved?)")
            continue

        st.no_change_streak = 0
        st.checked.add(tid)

        scout_items = [{"color": c, "box": b, "name": read_scout_name(after, b)} for (_, c, b) in changed_items]
        results = pair_results(menu_players, scout_items)
        active = [r for r in results if not r["skipped"]]
        st.total_checked += len(active)
        for r in active:
            st.color_counts[r["color"]] = st.color_counts.get(r["color"], 0) + 1

        say(render_check_box(tag_name, menu_players, results))
        log_check_details(st, target, tag_name, menu_players, menu_raw, results, changed_items)
        if menu_players and len(menu_players) != len(results):
            debug(f"[WARN] menu shows {len(menu_players)} people but {len(results)} scouting box(es) changed")

        greens = [r for r in active if r["color"] == "green"]
        if greens:
            bar = paint(("█" if USE_EMOJI else "#") * 60, "green", "bold")
            rows = "\n".join(
                f"   {ic('green')} {paint(result_name(r, tag_name), 'green', 'bold')}   level "
                f"{r['level'] if r['level'] is not None else '? (look at the open menu)'}" for r in greens)
            others = [f"{result_name(r)} ({r['color']})" for r in results if r not in greens]
            extra = f"\n   (rest of the stack: {', '.join(others)})" if others else ""
            blank()
            say(f"{bar}\n{paint(ic('alert') + '  TARGET FOUND  (GREEN)', 'green', 'bold')}\n{rows}{extra}\n{bar}", "TARGET")
            who = ", ".join(f"{result_name(r, tag_name)} (level {r['level'] if r['level'] is not None else '?'})"
                            for r in greens)
            if not GREET_ENABLED:
                alert_and_wait(f"TARGET FOUND: {who} - green border! Bot stopped. "
                               "The right-click menu is still open on the player(s).")
            # V7: greet the first green player. A reply or a send failure alarms (never returns);
            # silence for REPLY_TIMEOUT seconds returns here -> hop on.
            g_name = result_name(greens[0], tag_name)
            handle_green_target(g_name, who)
            do_hop(f"no reply from {g_name} in {REPLY_TIMEOUT}s", st)
            time.sleep(CHECK_PAUSE)
            continue

        park_mouse(px, py)
        time.sleep(CHECK_PAUSE)


# =====================================================================================
#  ENTRY POINT
# =====================================================================================

def alarm_test():
    say("[ALARM-TEST] playing the alarm once and sending a push message...")
    push_notify("[scout bot] alarm test")
    play_alarm_once()
    say("[ALARM-TEST] done")


def main():
    setup_terminal()
    args, overrides = apply_overrides(sys.argv[1:])
    debug(f"[START] scout_bot v{VERSION} on {pc_name()} | overrides: {overrides or 'none'}")

    modes = {
        "--show": live_view, "--step2": preview_tags, "--dry": dry_run, "--clicktest": click_test,
        "--monitor-hop": monitor_hop, "--record-hop": record_hop, "--step5": describe_scout,
        "--watch-scout": watch_scout, "--alarm-test": alarm_test, "--ocr-test": ocr_test,
        "--menu-test": menu_test,
        "--chat-coords": chat_coords_tool, "--read-chat": read_chat_test, "--line-state": line_state_test,
        "--timing-test": timing_test, "--reply-test": reply_test, "--greet-list": greet_list,
        "--greet-reset": greet_reset,                                   # V7
    }
    for flag, fn in modes.items():
        if flag in args:
            fn()
            return
    if "--send-test" in args:                                           # V7
        send_test(arg_after(args, "--send-test"))
        return
    if "--fake-green" in args:                                          # V7
        fake_green(arg_after(args, "--fake-green"))
        return
    if "--hop-once" in args:
        say("Click into RuneLite now. Hopping in 5 s...")
        time.sleep(5)
        sys.exit(0 if hop_world() else 1)

    try:
        print_banner(overrides)
        print("Click into RuneLite now. Starting in 5 s (slam the mouse into a corner to abort)...", flush=True)
        time.sleep(5)
        startup_checks()
        main_loop()
    except pyautogui.FailSafeException:
        say(f"{ic('stop')} fail-safe triggered (mouse in a corner). Exiting.")
    except Exception as e:
        debug(traceback.format_exc())
        alert_and_wait(f"Unexpected error: {type(e).__name__}: {e}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say(f"{ic('stop')} stopped by you (Ctrl+C).")