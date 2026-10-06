# step7_4_to_6_typing.py  -  STEPS 7.4 + 7.5 + 7.6 in one test: focus the typing line, type, check, erase
# NOTHING IS EVER SENT: the Enter key is never pressed to send. The typed text is erased at the end.
#
#   python step7_4_to_6_typing.py                 -> focus by CLICK, 3 test runs
#   python step7_4_to_6_typing.py --focus enter   -> focus with Enter (pressed only if the line reads as closed)
#   python step7_4_to_6_typing.py --focus none    -> don't focus at all (use if the line is already open)
#   python step7_4_to_6_typing.py --runs 10       -> more runs
#   python step7_4_to_6_typing.py --backend pyautogui   -> use pyautogui keys instead of SendInput
#
# Each run: reads the typing line (state) -> focuses it -> types a test text with random timing
#           -> reads the line with OCR and compares -> erases -> reads again to confirm it is empty.
# PASS CHECK: PASS on 10 of 10 runs, including capitals, spaces, digits and "_".
#
# WARNING about --focus click: a left-click on the chat line CLOSES an open right-click menu. That is fine for
# this test, but in the real bot the menu on the green player should stay open. If click works, we can still
# decide in the next step whether the bot needs it. If click does NOT open the line, use --focus enter.

import ctypes
import difflib
import random
import sys
import time
from ctypes import wintypes

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True

# ---- paste from step 7.2 ---------------------------------------------------------------
GAME_REGION = (38, 90, 515, 335)
CHAT_INPUT_REL = (4, 453, 482, 15)

# ---- settings -------------------------------------------------------------------------
FOCUS_MODE = "click"                 # "click", "enter" or "none"
BACKEND = "sendinput"                # "sendinput" or "pyautogui"
RUNS = 3
TEST_TEXTS = ["Test Hello", "Ayoo_Sup 123", "Yooo Endoflife", "whats good Bob_1", "Endoflife you there?"]
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_SCALE = 4
VERIFY_RATIO = 0.6                   # how similar the OCR text must be to what was typed

# typing behaviour (human-ish)
PRE_TYPE_DELAY = (0.5, 1.2)
TYPE_DELAY_MEAN, TYPE_DELAY_SD, TYPE_DELAY_MIN = 0.11, 0.04, 0.04
PAUSE_CHANCE, PAUSE_RANGE = 0.08, (0.25, 0.7)


# =====================================================================================
#  screen + OCR
# =====================================================================================

def region_abs(rel):
    return (GAME_REGION[0] + rel[0], GAME_REGION[1] + rel[1], rel[2], rel[3])


def grab(region):
    return cv2.cvtColor(np.array(pyautogui.screenshot(region=region)), cv2.COLOR_RGB2BGR)


def read_input_line():
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    gray = cv2.cvtColor(grab(region_abs(CHAT_INPUT_REL)), cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
    _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if th.mean() < 127:
        th = 255 - th
    th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return " ".join(pytesseract.image_to_string(th, config="--psm 7").split())


def norm(s):
    return "".join(ch for ch in s.lower() if ch.isalnum())


def similarity(typed, line_text):
    after = line_text.split(":", 1)[1] if ":" in line_text else line_text
    a, b = norm(typed), norm(after)
    if not a or not b:
        return 0.0
    if a in norm(line_text):
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def line_state(text):
    low = text.lower()
    if "press" in low or "enter to" in low or "to chat" in low:
        return "closed"
    if ":" in text:
        return "open"
    return "unknown"


# =====================================================================================
#  keyboard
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


def human_type(text):
    delays = []
    for ch in text:
        type_char(ch)
        d = max(TYPE_DELAY_MIN, random.gauss(TYPE_DELAY_MEAN, TYPE_DELAY_SD))
        if random.random() < PAUSE_CHANCE:
            d += random.uniform(*PAUSE_RANGE)
        delays.append(d)
        time.sleep(d)
    return delays


def erase(count):
    for _ in range(count + 3):
        tap("backspace")
        time.sleep(0.03)


# =====================================================================================
#  focus + one test run
# =====================================================================================

def focus_line():
    """Returns a short text of what was done."""
    if FOCUS_MODE == "click":
        x, y, w, h = region_abs(CHAT_INPUT_REL)
        pyautogui.moveTo(x + w // 2, y + h // 2, duration=0.2)
        pyautogui.click()
        time.sleep(0.4)
        return f"clicked the typing line at ({x + w // 2}, {y + h // 2})"
    if FOCUS_MODE == "enter":
        state = line_state(read_input_line())
        if state == "open":
            return "line already open, Enter NOT pressed"
        tap("enter")
        time.sleep(0.5)
        return f"line was '{state}', pressed Enter once"
    return "no focus action (FOCUS_MODE none)"


def one_run(n, text):
    print(f"\n--- run {n}: '{text}' ---")
    before = read_input_line()
    print(f"  line before : '{before}'  -> {line_state(before)}")
    print(f"  focus       : {focus_line()}")
    after_focus = read_input_line()
    print(f"  line after  : '{after_focus}'  -> {line_state(after_focus)}")

    time.sleep(random.uniform(*PRE_TYPE_DELAY))
    t0 = time.time()
    delays = human_type(text)
    took = time.time() - t0
    time.sleep(0.3)
    seen = read_input_line()
    ratio = similarity(text, seen)
    ok_typed = ratio >= VERIFY_RATIO
    print(f"  typed       : '{text}' in {took:.1f}s (key gaps {min(delays):.2f}-{max(delays):.2f}s)")
    print(f"  line reads  : '{seen}'  similarity {ratio:.2f}  -> {'OK' if ok_typed else 'FAILED'}")

    time.sleep(1.0)
    erase(len(text))
    time.sleep(0.3)
    cleared = read_input_line()
    still = similarity(text, cleared) >= VERIFY_RATIO
    print(f"  after erase : '{cleared}'  -> {'STILL HAS TEXT' if still else 'clean'}")
    ok = ok_typed and not still
    print(f"  RESULT      : {'PASS' if ok else 'FAIL'}")
    return ok


def main():
    global FOCUS_MODE, BACKEND, RUNS
    a = sys.argv[1:]
    if "--focus" in a:
        FOCUS_MODE = a[a.index("--focus") + 1]
    if "--backend" in a:
        BACKEND = a[a.index("--backend") + 1]
    if "--runs" in a:
        RUNS = int(a[a.index("--runs") + 1])

    print(f"focus={FOCUS_MODE}  backend={BACKEND}  runs={RUNS}  typing line={region_abs(CHAT_INPUT_REL)}")
    print("Nothing will be sent. Starting in 5 s - click into the RuneLite window now (mouse into a corner = abort).")
    time.sleep(5)
    results = [one_run(i + 1, TEST_TEXTS[i % len(TEST_TEXTS)]) for i in range(RUNS)]
    print(f"\n==== {sum(results)}/{len(results)} runs passed ====")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped.")