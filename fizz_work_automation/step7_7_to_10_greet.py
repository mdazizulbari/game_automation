# step7_7_to_10_greet.py  -  STEPS 7.7 + 7.8 + 7.9 + 7.10 in one file
#   7.7  human-like typing (random delays, pauses, self-corrected typos)
#   7.8  send ONE real message and confirm our own line appears in the chat
#   7.9  watch the chat and detect a reply (ignores our own line + game spam)
#   7.10 greet_and_wait(): next greeting -> type -> send -> wait for reply -> replied / no_reply / send_failed
#
#   python step7_7_to_10_greet.py                    -> FULL TEST (7.10) with the name "Endoflife"  (sends a real message!)
#   python step7_7_to_10_greet.py Bob                -> full test with the name Bob
#   python step7_7_to_10_greet.py --timing-test      -> 7.7 only: types with typos 5x, checks the text, erases. Sends nothing.
#   python step7_7_to_10_greet.py --send-test Bob    -> 7.8 only: sends the next greeting, confirms it in chat, no waiting
#   python step7_7_to_10_greet.py --reply-test       -> 7.9 only: sends nothing, just watches for replies (REPLY_TIMEOUT s)
#   python step7_7_to_10_greet.py --reset            -> forget which greeting was used last (shared with step 7.1)
#   add  --timeout 55   to change the reply wait.   add  --backend pyautogui  if SendInput typing fails.
#
# FULL TEST OUTCOMES (for now the program just stops after each):
#   replied      -> ALARM (beeps until you press Ctrl+C)
#   no_reply     -> prints it and exits (after REPLY_TIMEOUT seconds, 30 for this test)
#   send_failed  -> prints why and exits
#
# PASS CHECK: (a) --timing-test passes 5/5, (b) --send-test: message appears in game chat and the bot says
# "seen in chat", (c) --reply-test: ask a 2nd account to type, it is flagged within ~2 s, your own line and
# "Quick-hopping"/"Did you know" lines are NOT flagged, (d) full test gives all three outcomes on purpose.
#
# NOTE: sending is a real chat message. Test in a quiet world with a spare account, not on a real target.
# NOTE: if the typing line is ALREADY open ("ZootyB: *") the script does not click it (a click would close an open
#       right-click menu). It only clicks (then Enter as a fallback) when the line reads as closed.

import ctypes
import difflib
import json
import os
import random
import re
import sys
import time
from ctypes import wintypes

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---- paste from step 7.2 ---------------------------------------------------------------
GAME_REGION = (38, 90, 515, 335)
CHAT_AREA_REL = (4, 340, 482, 112)
CHAT_INPUT_REL = (4, 453, 482, 15)

# ---- who am I (the OCR reads your name badly, e.g. "Footub", so set it here) -----------------
OWN_NAME = "ZootyB"

# ---- greetings + memory (same file as step 7.1) --------------------------------------------
STATE_FILE = os.path.join(BASE_DIR, "logs", "chat_state.json")
GREETINGS = [
    "Yooo {name}", "yoyo {name}", "ayoo {name}", "ayoo sup {name}", "yoo what good {name}",
    "whats good {name}", "howdy {name}", "ayoo howdy {name}", "hello {name}",
    "{name} you there?", "{name} whats up man",
]
CHAT_MAX_LEN = 80

# ---- typing ---------------------------------------------------------------------------
BACKEND = "sendinput"                 # "sendinput" or "pyautogui"
PRE_TYPE_DELAY = (0.6, 1.8)
TYPE_DELAY_MEAN, TYPE_DELAY_SD, TYPE_DELAY_MIN = 0.11, 0.04, 0.04
PAUSE_CHANCE, PAUSE_RANGE = 0.08, (0.25, 0.7)
TYPO_CHANCE = 0.04                    # per letter: wrong key, short pause, backspace, then the right key
PRE_SEND_DELAY = (0.4, 1.2)
VERIFY_RATIO = 0.6

# ---- reply watching ---------------------------------------------------------------------
REPLY_TIMEOUT = 30                    # seconds (test value; use 55 later)
REPLY_POLL = 0.5
CHAT_DIFF_PIXELS = 25
REPLY_FROM_TARGET_ONLY = False        # True = only a message from the greeted player counts
OWN_MATCH_RATIO = 0.55                # OCR garbles our name, so this is loose
OWN_TEXT_RATIO = 0.70                 # a line whose text looks like what we sent = our own line
KNOWN_RATIO = 0.80
TARGET_MATCH_RATIO = 0.60
IGNORE_PATTERNS = (r"quick[- ]?hopping", r"did \w+ know", r"waiting to be collected", r"loading",
                   r"please wait", r"welcome to", r"^you ", r"world \d+")

TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


# =====================================================================================
#  screen + OCR
# =====================================================================================

def region_abs(rel):
    return (GAME_REGION[0] + rel[0], GAME_REGION[1] + rel[1], rel[2], rel[3])


def grab(region):
    return cv2.cvtColor(np.array(pyautogui.screenshot(region=region)), cv2.COLOR_RGB2BGR)


def ocr(img, psm, scale):
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    gray = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if th.mean() < 127:
        th = 255 - th
    th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(th, config=f"--psm {psm}")


def read_input_line():
    return " ".join(ocr(grab(region_abs(CHAT_INPUT_REL)), 7, 4).split())


TIMESTAMP = re.compile(r"^\W{0,2}\d{1,2}\s*[:.]\s*\d{2}\W{0,2}\s*")


def read_chat_lines():
    out = []
    for line in ocr(grab(region_abs(CHAT_AREA_REL)), 6, 3).splitlines():
        line = TIMESTAMP.sub("", " ".join(line.split()))
        if sum(ch.isalnum() for ch in line) >= 3:
            out.append(line)
    return out


def norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())


def similar(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def text_similarity(typed, line):
    after = line.split(":", 1)[1] if ":" in line else line
    if norm(typed) and norm(typed) in norm(line):
        return 1.0
    return similar(typed, after)


def line_state(text):
    low = text.lower()
    if "press" in low or "enter to" in low or "to chat" in low:
        return "closed"
    return "open" if ":" in text else "unknown"


# =====================================================================================
#  keyboard (7.7)
# =====================================================================================

VK = {"enter": 0x0D, "backspace": 0x08, "shift": 0x10}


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


_u32 = None


def u32():
    global _u32
    if _u32 is None:
        _u32 = ctypes.windll.user32
        _u32.VkKeyScanW.restype = ctypes.c_short
    return _u32


def _vk_event(vk, up=False):
    scan = u32().MapVirtualKeyW(vk, 0)
    inp = INPUT(type=1, u=_U(ki=KEYBDINPUT(vk, scan, 0x0002 if up else 0, 0, None)))
    u32().SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def tap(name):
    if BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        pyautogui.press(name)
        pyautogui.PAUSE = old
        return
    _vk_event(VK[name])
    time.sleep(random.uniform(0.03, 0.08))
    _vk_event(VK[name], up=True)


def type_char(ch):
    if BACKEND == "pyautogui":
        old, pyautogui.PAUSE = pyautogui.PAUSE, 0
        pyautogui.write(ch)
        pyautogui.PAUSE = old
        return
    r = u32().VkKeyScanW(ord(ch))
    if r == -1 or (r & 0xFF) == 0xFF:
        raise ValueError(f"cannot type {ch!r}")
    vk, shift = r & 0xFF, bool((r >> 8) & 1)
    if shift:
        _vk_event(VK["shift"])
        time.sleep(random.uniform(0.02, 0.05))
    _vk_event(vk)
    time.sleep(random.uniform(0.03, 0.08))
    _vk_event(vk, up=True)
    if shift:
        time.sleep(random.uniform(0.02, 0.05))
        _vk_event(VK["shift"], up=True)


def gap():
    return max(TYPE_DELAY_MIN, random.gauss(TYPE_DELAY_MEAN, TYPE_DELAY_SD))


def human_type(text):
    """Returns (list of gaps, number of typos made)."""
    gaps, typos = [], 0
    for ch in text:
        if TYPO_CHANCE and ch.isalpha() and random.random() < TYPO_CHANCE:
            type_char(random.choice("abcdefghijklmnopqrstuvwxyz"))
            time.sleep(gap() * random.uniform(1.5, 3.0))
            tap("backspace")
            time.sleep(gap() * 1.2)
            typos += 1
        type_char(ch)
        d = gap() + (random.uniform(*PAUSE_RANGE) if random.random() < PAUSE_CHANCE else 0)
        gaps.append(d)
        time.sleep(d)
    return gaps, typos


def erase(count):
    for _ in range(count + 3):
        tap("backspace")
        time.sleep(0.03)


# =====================================================================================
#  greetings memory (7.1)
# =====================================================================================

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)


def clean_name(name):
    return re.sub(r"[^A-Za-z0-9 _\-]", "", name).strip() or "mate"


def next_greeting(name):
    state = load_state()
    idx = int(state.get("next", 0)) % len(GREETINGS)
    return GREETINGS[idx].replace("{name}", clean_name(name)), idx, state


def commit_greeting(state, idx, text):
    state["next"] = (idx + 1) % len(GREETINGS)
    state["last_text"] = text
    state["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_state(state)


# =====================================================================================
#  sending (7.8)
# =====================================================================================

def open_line():
    """Makes sure the typing line is open WITHOUT closing an open one. Returns a text describing what happened,
    or None if it could not be opened."""
    state = line_state(read_input_line())
    if state == "open":
        return "line already open (no click, no Enter)"
    x, y, w, h = region_abs(CHAT_INPUT_REL)
    pyautogui.moveTo(x + w // 2, y + h // 2, duration=0.2)
    pyautogui.click()
    time.sleep(0.4)
    if line_state(read_input_line()) == "open":
        return f"line was '{state}', opened by clicking it"
    tap("enter")
    time.sleep(0.5)
    if line_state(read_input_line()) == "open":
        return f"line was '{state}', opened by click + Enter"
    return None


def send_message(text):
    """Returns (stage, chat_lines). stage: 'not_opened' | 'verify_failed' | 'sent' | 'sent_unconfirmed'."""
    if len(text) > CHAT_MAX_LEN:
        print(f"  WARNING: {len(text)} chars, the game cuts at {CHAT_MAX_LEN}")
    time.sleep(random.uniform(*PRE_TYPE_DELAY))
    how = open_line()
    if how is None:
        print("  could not open the typing line (chat tab 'All'? game focused? coordinates right?)")
        return "not_opened", []
    print(f"  focus: {how}")

    t0 = time.time()
    gaps, typos = human_type(text)
    print(f"  typed '{text}' in {time.time() - t0:.1f}s, key gaps {min(gaps):.2f}-{max(gaps):.2f}s, typos corrected: {typos}")
    time.sleep(0.3)
    seen = read_input_line()
    ratio = text_similarity(text, seen)
    print(f"  typing line reads '{seen}' (similarity {ratio:.2f})")
    if ratio < VERIFY_RATIO:
        print("  typed text not found in the typing line -> erased, NOT sent")
        erase(len(text))
        return "verify_failed", []

    time.sleep(random.uniform(*PRE_SEND_DELAY))
    tap("enter")
    time.sleep(1.3)
    lines = read_chat_lines()
    in_chat = any(text_similarity(text, l) >= 0.7 for l in lines)
    print(f"  Enter pressed. Our line {'SEEN in chat' if in_chat else 'not confirmed by OCR (probably sent)'}")
    return ("sent" if in_chat else "sent_unconfirmed"), lines


# =====================================================================================
#  reply watching (7.9)
# =====================================================================================

LINE_RE = re.compile(r"^(?P<name>[A-Za-z0-9 _\-]{1,24}?)\s*:\s*(?P<text>.+)$")


def is_known(line, known):
    n = norm(line)
    return any(similar(line, k) >= KNOWN_RATIO or (len(n) >= 6 and n in norm(k)) for k in known)


def classify(line, sent_text, target):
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
    area = region_abs(CHAT_AREA_REL)
    prev, t0, last_note = grab(area), time.time(), time.time()
    print(f"  watching the chat for a reply ({REPLY_TIMEOUT} s) ...")
    while time.time() - t0 < REPLY_TIMEOUT:
        time.sleep(REPLY_POLL)
        cur = grab(area)
        changed = int((cv2.absdiff(prev, cur).max(axis=2) > 40).sum())
        prev = cur
        if changed < CHAT_DIFF_PIXELS:
            if time.time() - last_note >= 10:
                last_note = time.time()
                print(f"  ... still waiting ({int(time.time() - t0)} s)")
            continue
        time.sleep(0.3)                                   # let the new line finish drawing
        prev = grab(area)
        for line in read_chat_lines():
            if is_known(line, known):
                continue
            ok, why = classify(line, sent_text, target)
            print(f"  new line: '{line}' -> {why}")
            known.append(line)
            if not ok:
                continue
            time.sleep(0.7)                               # confirm it is real and not OCR noise
            if any(similar(line, a) >= 0.8 for a in read_chat_lines()):
                return line
            print("  (not seen again, treated as OCR noise)")
    return None


# =====================================================================================
#  7.10 greet and wait
# =====================================================================================

def greet_and_wait(target_name, wait=True):
    text, idx, state = next_greeting(target_name)
    print(f"greeting #{idx + 1}: '{text}'")
    stage, lines = send_message(text)
    if stage in ("not_opened", "verify_failed"):
        return {"result": "send_failed", "message": text, "reply": None, "stage": stage}
    commit_greeting(state, idx, text)                     # remembered only after Enter was pressed
    if not wait:
        return {"result": "sent", "message": text, "reply": None, "stage": stage}
    reply = wait_for_reply(text, target_name, list(lines) or read_chat_lines())
    if reply:
        return {"result": "replied", "message": text, "reply": reply, "stage": stage}
    return {"result": "no_reply", "message": text, "reply": None, "stage": stage}


def alarm_until_ctrl_c(reason):
    print("\n" + "#" * 60 + f"\n  ALARM: {reason}\n  (Ctrl+C stops it)\n" + "#" * 60)
    try:
        import winsound
        while True:
            for _ in range(4):
                winsound.Beep(1300, 250)
                time.sleep(0.1)
            time.sleep(2)
    except ImportError:
        while True:
            print("\a", end="", flush=True)
            time.sleep(2)


# =====================================================================================
#  test modes
# =====================================================================================

def countdown(msg, secs=5):
    print(f"{msg} Starting in {secs} s - click into the RuneLite window now (mouse into a corner = abort).")
    time.sleep(secs)


def timing_test():
    countdown("7.7 TIMING TEST (types with typos, erases, sends NOTHING).")
    texts = ["Yooo Endoflife", "ayoo sup Bob_1", "whats good Zezima", "howdy Mr Cool", "Endoflife you there?"]
    passed = 0
    for i, t in enumerate(texts, 1):
        how = open_line()
        if how is None:
            print("could not open the typing line")
            return
        time.sleep(random.uniform(*PRE_TYPE_DELAY))
        gaps, typos = human_type(t)
        time.sleep(0.3)
        seen = read_input_line()
        ok = text_similarity(t, seen) >= VERIFY_RATIO
        passed += ok
        print(f"run {i}: '{t}' -> line reads '{seen}'  gaps {min(gaps):.2f}-{max(gaps):.2f}s  typos {typos}  "
              f"{'PASS' if ok else 'FAIL'}")
        time.sleep(0.8)
        erase(len(t))
        time.sleep(0.4)
    print(f"==== {passed}/{len(texts)} passed ====")


def send_test(name):
    countdown(f"7.8 SEND TEST: really sends the next greeting for '{name}'.")
    res = greet_and_wait(name, wait=False)
    print(f"result: {res['result']} (stage: {res['stage']}) message: '{res['message']}'")


def reply_test():
    countdown(f"7.9 REPLY TEST: sends nothing, watches {REPLY_TIMEOUT} s. Ask a 2nd account to type in chat.")
    reply = wait_for_reply("(nothing sent)", "", read_chat_lines())
    if reply:
        alarm_until_ctrl_c(f"reply detected: {reply}")
    print("timeout, no reply seen")


def full_test(name):
    countdown(f"7.10 FULL TEST for '{name}': greets, then waits {REPLY_TIMEOUT} s for a reply.")
    res = greet_and_wait(name)
    print(f"\nRESULT: {res['result']}  (stage: {res['stage']})  message: '{res['message']}'  reply: {res['reply']}")
    if res["result"] == "replied":
        alarm_until_ctrl_c(f"REPLY: {res['reply']}")
    elif res["result"] == "no_reply":
        print("No reply before the timeout -> turning off (for now).")
    else:
        print("Could not send the greeting -> turning off (the bot would alarm you here).")


def main():
    global BACKEND, REPLY_TIMEOUT
    a = sys.argv[1:]
    if "--backend" in a:
        BACKEND = a[a.index("--backend") + 1]
    if "--timeout" in a:
        REPLY_TIMEOUT = int(a[a.index("--timeout") + 1])

    def arg_after(flag, default="Endoflife"):
        i = a.index(flag)
        return a[i + 1] if i + 1 < len(a) and not a[i + 1].startswith("--") else default

    if "--reset" in a:
        try:
            os.remove(STATE_FILE)
            print("greeting memory cleared")
        except OSError:
            print("nothing to clear")
    elif "--timing-test" in a:
        timing_test()
    elif "--send-test" in a:
        send_test(arg_after("--send-test"))
    elif "--reply-test" in a:
        reply_test()
    else:
        names = [x for x in a if not x.startswith("--") and not x.isdigit() and x not in ("sendinput", "pyautogui")]
        full_test(names[0] if names else "Endoflife")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped.")