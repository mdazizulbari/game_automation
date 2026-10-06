# =====================================================================================
#  scout_bot.py  -  VERSION 8   (clean terminal + full debug file log + level filter
#                                + GREETING on green + REPLY watching
#                                + V8: name/position based "already checked" + menu closed before greeting)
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
#  GREEN = THE TARGET. Each box has 2 lines: a label ("SHADOW TBOW", "No good items",
#  "IN LEECHLIST!") and under it the player name.
#  The user wants to get in contact with the green player (to "add" them). The bot greets them in public
#  chat with a varying message and only raises the alarm when somebody REPLIES (see rule 8).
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
#        - border GREEN       -> V7: GREET the player in public chat (varying message, human-like typing),
#                                then WATCH the chat. ALARM (sound / push) and STOP everything ONLY when
#                                somebody replies (NOT already when green is found). The user then talks to
#                                the player and restarts the program by hand afterwards.
#                                (Old behaviour = alarm immediately: set GREET_ON_GREEN = False.)
#   9. If NO name change happened -> move on to the other people.
#  10. ALSO alarm if anything else unexpected happens that is not in these steps (this includes: the chat
#      prompt did not open / the greeting could not be typed -> alarm, so the user can greet by hand).
#  Other answers from the user: do NOT auto-hop after a target is found (wait/stop for the user);
#  run 24/7 until the user turns it off.
#
#  EXTRA RULES ADDED LATER
#   * STACKS: many players often stand on the same tile; the game shows them as ONE cyan tag. When you
#     right-click that spot the menu lists EVERY person (5-6 lines each: Walk here / Follow / Trade with /
#     Lookup / Investigate / Report <name> (level-N)). The scouting plugin then updates SEVERAL boxes at
#     once, in the order they stand. The bot must pair each changed box with its menu entry (by name,
#     else by order) and check each person like a single player. A green box anywhere in a stack = target.
#   * PLAYER LIMIT: a stack counts as ONE player for the MAX_PLAYERS rule (stacks are normally 4-5 people at
#     most, so that is acceptable). More than MAX_PLAYERS tags -> hop.
#   * MINIMUM LEVEL (MIN_LEVEL, default 113): people with a level BELOW it are skipped completely (no
#     pairing needed, never a target). If everyone in a click is below it, the bot does not even wait
#     for the scouting window. If the menu cannot be read, the level filter cannot be applied (a warning is
#     shown) and the bot checks normally.
#   * Many PCs run the same script: every log line carries the PC NAME; the log file name is changeable;
#     log files must NEVER be committed to git (see LOGGING DESIGN).
#   * The user wants EVERYTHING changeable to be in CONFIG (and overridable from the command line).
#   * No JSON config and no chat-line ROI/JSON exist (mentioned once by mistake; not wanted).
#   * V7 GREETING (user's words, summarized): when a green player is found, TYPE a message in the game chat.
#     Use DIFFERENT keystroke timings (the game may filter bots) and do everything that would not trigger bot
#     detection. The message must be DIFFERENT each time: the first green gets message 1, the next green
#     message 2, and so on, and the bot must REMEMBER (also across restarts) which message it used last.
#     Greetings the user gave (<name> = the player's name): "Yooo <name>", "yoyo <name>", "ayoo <name>",
#     "ayoo sup <name>", "yoo what good <name>", "whats good <name>", "howdy <name>", "ayoo howdy <name>",
#     "hello <name>", "<name> you there?", "<name> whats up man". (List = GREETINGS in CONFIG.)
#     After sending, WAIT and keep watching the chat message area; on ANY reply -> alarm.
#   * V7 CHAT AREAS (measured from the user's screenshot, relative to the top-left corner of GAME_REGION):
#       message show-up area  = (dx 5, dy 342, w 485, h 112)   8 text lines of 14 px; newest line = bottom line
#       message typing line   = (dx 5, dy 455, w 485, h 15)    shows "<Name>: *" while typing
#     With GAME_REGION = (38, 90, 515, 335) that is screen (43, 432, 485, 112) and (43, 545, 485, 15).
#     Chat colors seen: timestamps/names black, tips GREEN (hue 60), hop numbers RED (hue 178),
#     public chat text normally BLUE. Typing uses SendInput + ENTER (no clicking in the chat).
#   * V7 ASSUMPTIONS made by the assistant (NOT confirmed by the user, ask them if it matters):
#       - if nobody replies within REPLY_TIMEOUT (120 s) the bot gives up on that player and CONTINUES scouting
#         (REPLY_TIMEOUT = 0 would wait forever);
#       - "reply" = a new chat line appearing after our own line; automatic GREEN tip lines are ignored
#         (REPLY_IGNORE_COLORS); REPLY_MODE "chat" would count only blue/cyan/magenta lines;
#       - in a stack with several greens only the FIRST green is greeted.
#   * V8 BUGS FOUND IN THE USER'S REAL RUN LOGS (v7) and how v8 fixes them:
#       a) SAME PLAYER CHECKED UP TO 10x. Cause: a player's identity was a hash of the exact cyan pixel shape of
#          the name tag. Anti-aliased text over a moving scene / drifting camera changes a pixel or two, so the
#          hash changed, the "checked" set never matched, and the attempts counter reset. The Louten window
#          already showed that player, so re-clicking changed no pixels -> "no name change" x10 -> alarm.
#          FIX: a player is now "already checked" if (1) his tag is within CHECKED_POS_TOL px of a tag checked
#          in the last CHECKED_POS_TTL seconds, OR (2) the tag's OCR name fuzzy-matches (CHECKED_NAME_RATIO) any
#          name remembered from the tag, the right-click menu or the scouting box. The memory is cleared on
#          every world hop. The old id hash is kept only as an extra helper.
#       b) GREETING FAILED ("chat prompt did not open after ENTER"). Most likely cause: the right-click menu was
#          still open when ENTER was pressed. FIX: the mouse is parked (menu closes) before the greeting.
#          TYPE_HOLD was also lengthened (keys were pressed very briefly). If it still fails, read the file log
#          line "[TYPE] chat prompt check: N pixels changed": N near 0 = ENTER did not arrive, N 1-24 = lower
#          TYPE_CHANGE_PIXELS (try 8). Run --type-test (no menu open) to separate the causes.
#
# -------------------------------------------------------------------------------------
#  LOGGING DESIGN (important)
# -------------------------------------------------------------------------------------
#   * FILE (logs/<LOG_FILE_NAME>): EVERYTHING, every step, with date, PC name and level. For debugging.
#       The logs/ folder gets its own .gitignore ("*") automatically, so git ignores all logs.
#       The greeting memory file (greeting_index.txt, a single number) also lives in logs/ -> git-ignored.
#   * TERMINAL (TERMINAL_MODE = "clean"): only what the user must watch, in a pretty format with icons,
#       colors and boxes: hop result in ONE line (with reason), players found, "checking <name>", the
#       CHECKED box (one row per person, stacks included), skips, no-name-change, warnings, greeting + reply
#       status, ALERT.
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
#   CHAT (V7) ..... chat regions, human-like typing, greeting rotation, reply watching
#   STEP 6 ........ main_loop (the rules above) and the entry point with test modes
#                   (V8: checked-player memory helpers sit right above pick_target)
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
#   python scout_bot.py --chat-show    V7  live window: are the 2 chat rectangles on the right spots? (q quits)
#   python scout_bot.py --type-test    V7  opens the chat, types the next greeting, does NOT send it, clears it
#   python scout_bot.py --reply-test   V7  prints every new chat line + whether it would count as a reply
#   python scout_bot.py --alarm-test   test the alarm sound and push notification
#
# -------------------------------------------------------------------------------------
#  KNOWN LIMITS / IDEAS
# -------------------------------------------------------------------------------------
#   * OCR can misread a level (e.g. 122 -> 12) which would wrongly skip someone. Skips are always shown in
#     the terminal and logged so the user can notice. Tune MENU_TEXT_THRESHOLD / DEBUG_SAVE_OCR_IMAGES.
#   * Pairing assumes the menu order equals the scouting window order when names cannot be matched.
#   * Hop detection depends on the black "Please wait" box widths (PLEASE_MIN_W / LOADING_MIN_W).
#   * V7: the greeting uses the OCR-read name; a misread name makes the greeting look odd. Typing needs
#     "press Enter to chat" (default OSRS) and a game window that accepts SendInput keys (the hop hotkey
#     already proved that works on the user's VPS). Randomised timing/typos only make the typing look less
#     mechanical; it cannot be guaranteed that nothing detects it, and automation is against the game rules.
#   * V7: reply detection is pixel based: any NEW bottom line counts (except green tips). A game message in
#     another color would also count as a "reply" (false alarm) - check the file log, it prints the colors.
#   * V7: with ~11 greetings in a fixed order the pattern repeats; add more lines to GREETINGS.
#   * V8: the position match can skip a DIFFERENT player who steps onto a spot checked in the last
#     CHECKED_POS_TTL seconds (rare; lower CHECKED_POS_TOL / CHECKED_POS_TTL to reduce it). The name match is
#     the main protection and also covers people who walked away. Very short/garbled OCR names (< 3 letters)
#     are never used for name matching.
#   * V8: the tag OCR now runs for every candidate tag each loop (cached per tag id inside one world);
#     that costs a little time per loop.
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
#   v7     green no longer alarms at once. Bot greets the green player in public chat
#          (rotating GREETINGS remembered in logs/greeting_index.txt, human-like randomised SendInput typing),
#          watches the chat message area and alarms when somebody replies; alarms immediately if the
#          greeting cannot be typed. New CONFIG block, chat areas measured from the user's screenshot,
#          new modes --chat-show / --type-test / --reply-test.
#   v8     THIS VERSION: fixes two bugs seen in the user's v7 run log. (1) Players were re-checked many times
#          because identity was a pixel-shape hash: now "already checked" = same position (CHECKED_POS_TOL/TTL)
#          or fuzzy-same name (CHECKED_NAME_RATIO), remembered per world from tag + menu + scouting names.
#          (2) Greeting failed to open the chat: the right-click menu is now closed (mouse parked) before
#          typing, TYPE_HOLD lengthened. New CONFIG: CHECKED_POS_TOL, CHECKED_POS_TTL, CHECKED_NAME_RATIO.
#          Not yet confirmed by a real run: whether the greeting now works (see bug b above for diagnosis).
# =====================================================================================

import ast
import ctypes
import difflib
import hashlib
import json
import os
import random                    # V7: random typing delays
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

VERSION = "8"                      # V8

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

# V6: minimum level. People below it are skipped completely (no pairing, never a target).
MIN_LEVEL = 113

# ---- V8: "have I already checked this player?" -------------------------------------------
CHECKED_POS_TOL = 8                # px: a tag this close to an already-checked tag = same player
CHECKED_POS_TTL = 90               # seconds a checked spot is remembered (also cleared on every hop)
CHECKED_NAME_RATIO = 0.7           # fuzzy name match (0-1) that counts as "already checked"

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

# ---- V7: what happens when a GREEN player is found ------------------------------------
GREET_ON_GREEN = True              # True = greet, alarm only on a reply. False = old behaviour (alarm at once)
GREETINGS = [                      # <name> is replaced by the player's name. Add as many lines as you like.
    "Yooo <name>",
    "yoyo <name>",
    "ayoo <name>",
    "ayoo sup <name>",
    "yoo what good <name>",
    "whats good <name>",
    "howdy <name>",
    "ayoo howdy <name>",
    "hello <name>",
    "<name> you there?",
    "<name> whats up man",
]
GREETING_STATE_FILE = "greeting_index.txt"   # remembers the NEXT greeting (one number); lives in LOG_DIR
GREET_MENU_CLOSE_WAIT = 0.6        # V8: seconds to wait after moving the mouse away (closes the right-click menu)

# ---- V7: chat areas. Offsets are relative to the TOP-LEFT corner of GAME_REGION: (dx, dy, w, h) ----
CHAT_MSG_OFFSET = (5, 342, 485, 112)    # message show-up area (8 lines x 14 px, newest line at the bottom)
CHAT_TYPE_OFFSET = (5, 455, 485, 15)    # the line where your typing appears ("Name: *")
CHAT_MSG_REGION = None                  # None = automatic from GAME_REGION + offset, or absolute (x, y, w, h)
CHAT_TYPE_REGION = None                 # same for the typing line
CHAT_LINE_H = 14                        # height of one chat line in px

# ---- V7: human-like typing (all times in seconds) ---------------------------------------------------
TYPE_PRE_DELAY = (0.8, 2.2)        # pause before pressing Enter ("reading the screen")
TYPE_OPEN_WAIT = (0.35, 0.7)       # wait after Enter for the chat prompt to open
TYPE_KEY_DELAY = (0.10, 0.26)      # gap between letters (multiplied by a speed factor chosen per message)
TYPE_SPEED_RANGE = (0.8, 1.35)     # per-message speed factor: <1 faster, >1 slower
TYPE_HOLD = (0.06, 0.13)           # V8: was (0.03, 0.09). How long one key stays pressed
TYPE_SLOW_CHANCE = 0.08            # chance of a longer hesitation after a letter
TYPE_SLOW_EXTRA = (0.25, 0.7)      # how much longer
TYPE_TYPO_CHANCE = 0.03            # chance of a wrong neighbour key that is erased again (0 = never)
TYPE_PRE_SEND_DELAY = (0.4, 1.3)   # pause before the final Enter
TYPE_CHANGE_PIXELS = 25            # pixels that must change in the typing line to prove the keys arrived

# ---- V7: reply watching ----------------------------------------------------------------------------
REPLY_TIMEOUT = 120                # seconds to wait for a reply; 0 = wait forever; then continue scouting
REPLY_POLL = 0.4
REPLY_MODE = "any"                 # "any" = every new chat line counts, "chat" = only blue/cyan/magenta lines
REPLY_IGNORE_COLORS = ("green",)   # automatic lines to ignore (the green "Did you know?" tips)
REPLY_MIN_CHANGED = 20             # changed pixels in the newest-line band to call it a new line
OWN_MSG_WAIT = 3.0                 # max seconds to wait for OUR OWN line to show up
OWN_MSG_SETTLE = 1.0               # wait after our line shows up, then the watching starts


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
              warn="⚠ ", alert="🚨", ok="✔", bad="✘", ocr="🔤", start="🚀", stop="🛑", log="📝",
              chat="💬", wait="⏳")                                   # V7: chat, wait
_PLAIN = dict(hop="[HOP]", players="[PLAYERS]", click="[CHECK]", white="(W)", red="(R)", green="(G)",
              skip="[skip]", none="[--]", warn="[!]", alert="[ALERT]", ok="OK", bad="X", ocr="[OCR]",
              start=">>", stop="[STOP]", log="[LOG]", chat="[CHAT]", wait="[..]")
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
    if GREET_ON_GREEN:                                                  # V7
        wait_txt = f"{REPLY_TIMEOUT}s" if REPLY_TIMEOUT else "forever"
        say(f"{ic('chat')} on GREEN: greet in chat ({len(GREETINGS)} lines), alarm when someone replies "
            f"(waits {wait_txt})")
    else:
        say(f"{ic('chat')} on GREEN: alarm immediately (GREET_ON_GREEN = False)")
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
      "enter": 0x0D, "backspace": 0x08, "esc": 0x1B}                 # V7: enter, backspace, esc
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
#  V7  CHAT: regions, human-like typing, greeting rotation, reply watching
# =====================================================================================

def chat_msg_region():
    """V7: screen region (x, y, w, h) of the message show-up area (8 lines, newest at the bottom)."""
    if CHAT_MSG_REGION:
        return tuple(CHAT_MSG_REGION)
    dx, dy, w, h = CHAT_MSG_OFFSET
    return (GAME_REGION[0] + dx, GAME_REGION[1] + dy, w, h)


def chat_type_region():
    """V7: screen region (x, y, w, h) of the line where your typing appears."""
    if CHAT_TYPE_REGION:
        return tuple(CHAT_TYPE_REGION)
    dx, dy, w, h = CHAT_TYPE_OFFSET
    return (GAME_REGION[0] + dx, GAME_REGION[1] + dy, w, h)


def chat_band(img):
    """V7: the newest chat line = the bottom CHAT_LINE_H rows of the message area."""
    return img[-CHAT_LINE_H:, :]


def changed_count(a, b):
    """V7: how many pixels differ noticeably between two same-sized images."""
    return int(changed_mask_between(a, b).sum())


def beige_fraction(img):
    """V7: share of pixels that look like the chat's parchment background (used to sanity-check the regions)."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return float(((h >= 10) & (h <= 30) & (s >= 30) & (s <= 110) & (v >= 120)).mean())


def chat_regions_look_ok():
    """V7: True if both chat rectangles sit on parchment (otherwise the offsets are wrong)."""
    return (beige_fraction(grab(chat_msg_region())) >= 0.5
            and beige_fraction(grab(chat_type_region())) >= 0.4)


def chat_text_colors(img):
    """V7: counts text pixels per color family in a chat band: red, orange, yellow, green, cyan, blue,
    magenta (saturated, not dark) and dark (black text). The parchment background is ignored."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    col = (s >= 120) & (v >= 70)
    ranges = {"red": ((h <= 8) | (h >= 165)), "orange": (h > 8) & (h <= 22), "yellow": (h > 22) & (h <= 34),
              "green": (h > 34) & (h <= 84), "cyan": (h > 84) & (h <= 104), "blue": (h > 104) & (h <= 135),
              "magenta": (h > 135) & (h < 165)}
    kinds = {k: int((col & m).sum()) for k, m in ranges.items()}
    kinds["dark"] = int((v < 70).sum())
    return kinds


def judge_new_line(band):
    """V7: decides if the newest chat line counts as a REPLY. Returns (is_reply, kinds, why)."""
    kinds = chat_text_colors(band)
    colored = {k: n for k, n in kinds.items() if k != "dark"}
    total = sum(colored.values())
    if total + kinds["dark"] < 8:
        return False, kinds, "nothing readable in the new line"
    if total:
        dom = max(colored, key=colored.get)
        if dom in REPLY_IGNORE_COLORS and colored[dom] >= 0.6 * total:
            return False, kinds, f"ignored: automatic {dom} line"
    if REPLY_MODE == "chat" and not any(colored.get(k, 0) >= 6 for k in ("blue", "cyan", "magenta")):
        return False, kinds, "ignored: not a chat color (REPLY_MODE = chat)"
    return True, kinds, "new chat line"


def poll_new_line(base):
    """V7: one look at the chat. Returns (new_baseline, judgement or None).
    judgement = (is_reply, kinds, why) when the newest line changed."""
    cur = grab(chat_msg_region())
    if changed_count(chat_band(base), chat_band(cur)) < REPLY_MIN_CHANGED:
        return base, None
    time.sleep(0.35)                                        # let the new line finish drawing
    cur = grab(chat_msg_region())
    return cur, judge_new_line(chat_band(cur))


# ---- keyboard: letters via SendInput (the arrow-key lesson: pyautogui keys were unreliable on the VPS) ----
_NEIGHBORS = {"q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh", "u": "yij", "i": "uok",
              "o": "ipl", "p": "ol", "a": "qsz", "s": "awdx", "d": "sefc", "f": "drgv", "g": "fthb",
              "h": "gyjn", "j": "hukm", "k": "jil", "l": "kop", "z": "asx", "x": "zsdc", "c": "xdfv",
              "v": "cfgb", "b": "vghn", "n": "bhjm", "m": "njk"}


def _rand(span):
    return random.uniform(span[0], span[1])


def press_key(vk, shift=False):
    """V7: one key press (down, short random hold, up). Shift is ALWAYS released again."""
    try:
        if shift:
            _send_key(VK["shift"])
            time.sleep(random.uniform(0.02, 0.05))
        _send_key(vk)
        time.sleep(_rand(TYPE_HOLD))
        _send_key(vk, up=True)
    finally:
        if shift:
            time.sleep(random.uniform(0.01, 0.04))
            _send_key(VK["shift"], up=True)


def type_char(ch):
    """V7: types one character. Returns False if the keyboard layout has no key for it."""
    user32.VkKeyScanW.restype = ctypes.c_short
    res = user32.VkKeyScanW(ord(ch))
    if res == -1:
        return False
    press_key(res & 0xFF, shift=bool((res >> 8) & 1))
    return True


def type_text(text, speed):
    """V7: types text with human-like, random timing. Occasional wrong neighbour key + backspace."""
    for ch in text:
        if ch in _NEIGHBORS and random.random() < TYPE_TYPO_CHANCE:
            type_char(random.choice(_NEIGHBORS[ch]))                 # wrong key ...
            time.sleep(random.uniform(0.15, 0.4) * speed)
            press_key(VK["backspace"])                               # ... noticed and erased
            time.sleep(random.uniform(0.1, 0.3) * speed)
        if not type_char(ch):
            debug(f"[TYPE] no key for character {ch!r}, skipped")
        delay = _rand(TYPE_KEY_DELAY) * speed
        if random.random() < TYPE_SLOW_CHANCE or (ch == " " and random.random() < 0.25):
            delay += _rand(TYPE_SLOW_EXTRA)                          # a short hesitation
        time.sleep(delay)


def send_chat_message(text, send=True):
    """V7: opens the chat with ENTER, types text, checks that it really appeared, presses ENTER to send.
    send=False (test mode): shows the text for 3 s and clears it with ESC instead.
    Returns (ok, reason, chat_before). chat_before = the message area right before the final ENTER.
    SAFETY: if the chat prompt does not open, NOTHING is typed (letters could hit game hotkeys)."""
    tr = chat_type_region()
    speed = random.uniform(*TYPE_SPEED_RANGE)
    debug(f"[TYPE] message '{text}' | speed factor {speed:.2f}")
    time.sleep(_rand(TYPE_PRE_DELAY))
    idle = grab(tr)
    press_key(VK["enter"])
    time.sleep(_rand(TYPE_OPEN_WAIT))
    opened = grab(tr)
    n_open = changed_count(idle, opened)
    debug(f"[TYPE] chat prompt check: {n_open} pixels changed (need >= {TYPE_CHANGE_PIXELS})")
    if n_open < TYPE_CHANGE_PIXELS:
        return False, "the chat prompt did not open after ENTER", None

    time.sleep(random.uniform(0.2, 0.5))
    type_text(text, speed)
    time.sleep(0.3)
    typed = grab(tr)
    n_typed = changed_count(opened, typed)
    debug(f"[TYPE] typed-text check: {n_typed} pixels changed (need >= {TYPE_CHANGE_PIXELS})")
    if n_typed < TYPE_CHANGE_PIXELS:
        press_key(VK["esc"])                                         # close the empty prompt
        return False, "the typed text did not show up in the chat line", None

    if not send:
        time.sleep(3)
        press_key(VK["esc"])
        return True, "typed, NOT sent (test mode), cleared with ESC", None

    time.sleep(_rand(TYPE_PRE_SEND_DELAY))
    chat_before = grab(chat_msg_region())
    press_key(VK["enter"])
    return True, "sent", chat_before


def wait_for_reply(chat_before):
    """V7: first waits until OUR OWN line shows up (so it is not mistaken for a reply), then watches the
    message area. Returns (got_reply, kinds). Waits REPLY_TIMEOUT seconds (0 = forever)."""
    t0 = time.time()
    own_seen = False
    while time.time() - t0 < OWN_MSG_WAIT:
        cur = grab(chat_msg_region())
        if changed_count(chat_band(chat_before), chat_band(cur)) >= REPLY_MIN_CHANGED:
            own_seen = True
            break
        time.sleep(REPLY_POLL)
    debug(f"[REPLY] own line {'seen' if own_seen else 'NOT seen'} after {time.time() - t0:.1f}s")
    if not own_seen:
        say(f"{ic('warn')} {paint('my own message did not show up in the chat', 'yellow')} "
            "(spam filter? muted?) - watching anyway", "WARN")
    time.sleep(OWN_MSG_SETTLE)
    base = grab(chat_msg_region())

    start, last_beat = time.time(), time.time()
    while REPLY_TIMEOUT <= 0 or time.time() - start < REPLY_TIMEOUT:
        time.sleep(REPLY_POLL)
        base, verdict = poll_new_line(base)
        if verdict:
            is_reply, kinds, why = verdict
            debug(f"[REPLY] new chat line: reply={is_reply} ({why}) colors={kinds}")
            if is_reply:
                return True, kinds
        if time.time() - last_beat >= 10:
            last_beat = time.time()
            debug(f"[REPLY] still watching ({time.time() - start:.0f}s)")
            ensure_screen_alive()
    return False, None


# ---- greeting rotation (remembered in logs/greeting_index.txt) ----

def greeting_state_path():
    folder = os.path.join(BASE_DIR, LOG_DIR) if LOG_DIR else BASE_DIR
    return os.path.join(folder, GREETING_STATE_FILE)


def load_greeting_index():
    """V7: index of the NEXT greeting to use (0 if nothing saved yet)."""
    try:
        with open(greeting_state_path(), "r", encoding="utf-8") as f:
            return int(f.read().strip()) % len(GREETINGS)
    except (OSError, ValueError, ZeroDivisionError):
        return 0


def save_greeting_index(idx):
    try:
        if not _log_ready:
            _prepare_log_dir()
        with open(greeting_state_path(), "w", encoding="utf-8") as f:
            f.write(str(idx))
    except OSError as e:
        say(f"{ic('warn')} could not save the greeting position: {e}", "WARN")


def clean_name(name):
    """V7: player name as it should be typed: letters, digits, space, '-' only; '_' becomes a space; max 12."""
    n = re.sub(r"[^A-Za-z0-9 _\-]", "", name or "").replace("_", " ")
    return " ".join(n.split())[:12]


def build_greeting(name, idx=None):
    """V7: returns (message, index_used). Fills <name>; without a name the placeholder is just removed."""
    idx = load_greeting_index() if idx is None else idx
    template = GREETINGS[idx % len(GREETINGS)]
    msg = " ".join(template.replace("<name>", clean_name(name)).split())
    return msg, idx % len(GREETINGS)


def greet_and_watch(r, tag_name):
    """V7: greets the green player, then watches the chat.
    - could not type the greeting  -> ALARM (never returns)
    - somebody replied             -> ALARM (never returns)
    - nobody replied in REPLY_TIMEOUT -> returns normally (the bot continues scouting).
    V8: the caller has already moved the mouse away, so the right-click menu is CLOSED when we type."""
    shown = result_name(r, tag_name)
    lvl = r["level"] if r["level"] is not None else "?"
    who = f"{shown} (level {lvl})"
    msg, idx = build_greeting(shown)
    say(f"{ic('chat')} greeting {idx + 1}/{len(GREETINGS)}  →  {paint(msg, 'cyan', 'bold')}")
    ok, why, chat_before = send_chat_message(msg)
    if not ok:
        say(f"{ic('bad')} {paint('could not send the greeting: ' + why, 'red', 'bold')}", "WARN")
        alert_and_wait(f"TARGET FOUND: {who} - but I could NOT greet ({why}). "
                       "Talk to them yourself! (The right-click menu was closed so the chat could open.)")  # V8
    save_greeting_index((idx + 1) % len(GREETINGS))
    wait_txt = f"up to {REPLY_TIMEOUT}s" if REPLY_TIMEOUT else "no time limit"
    say(f"{ic('ok')} sent  ·  {ic('wait')} waiting for a reply ({wait_txt}) ...")
    got, kinds = wait_for_reply(chat_before)
    if got:
        colors = ", ".join(f"{k}:{n}" for k, n in (kinds or {}).items() if n)
        say(f"{ic('chat')} {paint('REPLY in the chat!', 'green', 'bold')}   {paint('(' + colors + ')', 'grey')}")
        alert_and_wait(f"REPLY in chat after I greeted {who} with '{msg}'. Look at the chat NOW!")  # V8
    say(f"{ic('none')} {paint('no reply', 'yellow')} from {shown} in {REPLY_TIMEOUT}s  → back to scouting")
    debug(f"[REPLY] timeout after {REPLY_TIMEOUT}s, continuing")


# ---- V7 test modes ----

def chat_show():
    """V7: live window that draws both chat rectangles on a screenshot. Nothing is saved. q = quit."""
    mx, my, mw, mh = chat_msg_region()
    tx, ty, tw, th = chat_type_region()
    say(f"[CHAT-SHOW] message area  = screen ({mx}, {my}, {mw}, {mh})   (green rectangle)")
    say(f"[CHAT-SHOW] typing line   = screen ({tx}, {ty}, {tw}, {th})   (red rectangle)")
    say(f"[CHAT-SHOW] parchment check: message {beige_fraction(grab((mx, my, mw, mh))):.0%}, "
        f"typing {beige_fraction(grab((tx, ty, tw, th))):.0%}   (should be well above 40%)")
    top = min(GAME_REGION[1], my)
    bottom = max(my + mh, ty + th) + 12
    left = min(GAME_REGION[0], mx)
    right = max(GAME_REGION[0] + GAME_REGION[2], mx + mw)
    say("[CHAT-SHOW] press q in the window to quit")
    while True:
        frame = grab((left, top, right - left, bottom - top))
        cv2.rectangle(frame, (mx - left, my - top), (mx - left + mw, my - top + mh), (0, 255, 0), 1)
        cv2.rectangle(frame, (tx - left, ty - top), (tx - left + tw, ty - top + th), (0, 0, 255), 1)
        band_y = my - top + mh - CHAT_LINE_H
        cv2.rectangle(frame, (mx - left, band_y), (mx - left + mw, band_y + CHAT_LINE_H), (255, 255, 0), 1)
        cv2.imshow("Chat areas: green = messages, yellow = newest line, red = typing", frame)
        if cv2.waitKey(100) == ord("q"):
            break
    cv2.destroyAllWindows()


def type_test():
    """V7: opens the chat, types the NEXT greeting with a fake name, shows it for 3 s, clears it. Never sends."""
    say("[TYPE-TEST] Click into RuneLite now. In 5 s I press ENTER, type the next greeting "
        "(NOT sent) and clear it with ESC.")
    time.sleep(5)
    msg, idx = build_greeting("TestName")
    say(f"[TYPE-TEST] greeting {idx + 1}/{len(GREETINGS)}: '{msg}'")
    ok, why, _ = send_chat_message(msg, send=False)
    say(f"[TYPE-TEST] {'OK' if ok else 'FAILED'}: {why}")


def reply_test(seconds=90):
    """V7: prints every new chat line and whether it would count as a reply."""
    say(f"[REPLY-TEST] watching the chat for {seconds}s. Write something from another account, or wait for a tip.")
    base = grab(chat_msg_region())
    t0 = time.time()
    while time.time() - t0 < seconds:
        time.sleep(REPLY_POLL)
        base, verdict = poll_new_line(base)
        if verdict:
            is_reply, kinds, why = verdict
            say(f"[REPLY-TEST] new line -> {'REPLY' if is_reply else 'ignored'} ({why})  colors={kinds}")
    say("[REPLY-TEST] done")


# =====================================================================================
#  STEP 6 - the main loop
# =====================================================================================

# ---- V8: "already checked?" memory (position + fuzzy name, cleared on every hop) ----------

def tag_center(t):
    """V8: centre of a tag box inside GAME_REGION."""
    x, y, w, h = t["box"]
    return (x + w // 2, y + h // 2)


def remember_checked(st, tag, names):
    """V8: remember a checked player by POSITION and by EVERY name we know (tag OCR, menu, scouting box).
    Names shorter than 3 letters are ignored (too noisy to match)."""
    st.checked_pos.append((tag_center(tag), time.time()))
    added = []
    for n in names:
        k = norm_name(n or "")
        if len(k) >= 3 and k not in st.checked_names:
            st.checked_names.append(k)
            added.append(k)
    debug(f"[MEMORY] remembered spot {tag_center(tag)} + names {added} "
          f"(spots: {len(st.checked_pos)}, names: {len(st.checked_names)})")


def is_already_checked(st, tag, tag_name):
    """V8: True if this tag is the same person as one already checked in this world.
    1) same spot (CHECKED_POS_TOL px) within CHECKED_POS_TTL seconds,  2) fuzzy-same name."""
    now = time.time()
    st.checked_pos = [(p, ts) for (p, ts) in st.checked_pos if now - ts < CHECKED_POS_TTL]
    cx, cy = tag_center(tag)
    for (px, py), _ in st.checked_pos:
        if abs(cx - px) <= CHECKED_POS_TOL and abs(cy - py) <= CHECKED_POS_TOL:
            debug(f"[MEMORY] tag at ({cx},{cy}) = already checked (same spot as ({px},{py}))")
            return True
    k = norm_name(tag_name or "")
    if len(k) >= 3:
        for known in st.checked_names:
            ratio = difflib.SequenceMatcher(None, k, known).ratio()
            if ratio >= CHECKED_NAME_RATIO:
                debug(f"[MEMORY] tag '{tag_name}' = already checked (name matches '{known}', ratio {ratio:.2f})")
                return True
    return False


def pick_target(tags, st):
    """V8: chooses the next tag to click. Reads each tag's name (cached per tag id) and skips tags that
    are the same person as someone already checked (by spot or by name), not just by pixel-shape id."""
    candidates = []
    for t in tags:
        if st.attempts.get(t["id"], 0) >= MAX_ATTEMPTS_PER_PLAYER:
            continue
        if t["id"] in st.checked:
            continue
        name = st.tag_names.get(t["id"])
        if name is None:
            name = ocr_text(t["img"], use_cyan_mask=True)
            st.tag_names[t["id"]] = name
        if is_already_checked(st, t, name):
            continue
        t["name"] = name
        candidates.append(t)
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
        st.checked_pos.clear()                  # V8: new world = new people
        st.checked_names.clear()                # V8
        st.tag_names.clear()                    # V8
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
    if GREET_ON_GREEN:                                                  # V7: are the chat rectangles on parchment?
        if chat_regions_look_ok():
            say(f"{ic('chat')} chat areas {paint(ic('ok') + ' look right', 'green')}  "
                f"(next greeting: {load_greeting_index() + 1}/{len(GREETINGS)})")
        else:
            say(f"{ic('chat')} {paint(ic('bad') + ' chat areas do NOT look like the chat box', 'red', 'bold')} -> "
                "greeting would fail. Run  --chat-show  and fix CHAT_MSG_OFFSET / CHAT_TYPE_OFFSET.", "WARN")


def main_loop():
    st = SimpleNamespace(
        checked=set(), attempts={}, failed_hops=0, hops_without_check=0, no_change_streak=0,
        world_assessed=False, worlds_visited=1, total_checked=0, color_counts={},
        checked_pos=[], checked_names=[], tag_names={},                 # V8: checked-player memory + OCR cache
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
        tag_name = target.get("name") or ocr_text(target["img"], use_cyan_mask=True)   # V8: name already read in pick_target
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
                remember_checked(st, target, [tag_name] + [p["name"] for p in menu_players])   # V8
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

        # V8: remember this player/stack by spot AND by every name we know, so he is never re-clicked
        remember_checked(st, target, [tag_name] + [p["name"] for p in menu_players]
                         + [s["name"] for s in scout_items])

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

            if GREET_ON_GREEN:
                # V7: greet first, alarm only on a reply. Returns here only when nobody replied in time.
                if len(greens) > 1:
                    debug(f"[GREET] {len(greens)} greens in this stack, greeting only the first one")
                # V8: move the mouse away FIRST so the right-click menu closes; an open menu most likely
                # swallowed ENTER in v7 ("chat prompt did not open after ENTER").
                park_mouse(px, py)
                time.sleep(GREET_MENU_CLOSE_WAIT)
                greet_and_watch(greens[0], tag_name)
                park_mouse(px, py)
                time.sleep(CHECK_PAUSE)
                continue

            who = ", ".join(f"{result_name(r, tag_name)} (level {r['level'] if r['level'] is not None else '?'})"
                            for r in greens)
            alert_and_wait(f"TARGET FOUND: {who} - green border! Bot stopped. "
                           "The right-click menu is still open on the player(s).")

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
        "--chat-show": chat_show, "--type-test": type_test, "--reply-test": reply_test,   # V7
    }
    for flag, fn in modes.items():
        if flag in args:
            fn()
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