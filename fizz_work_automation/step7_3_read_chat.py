# step7_3_read_chat.py  -  STEP 7.3: read the chat message lines with OCR
# Nothing is clicked, typed or sent. It only looks at the chat area and prints what it reads.
#
#   python step7_3_read_chat.py            -> checks every 2 s, prints the lines whenever they change (Ctrl+C stops)
#   python step7_3_read_chat.py --once     -> reads one time and exits
#   python step7_3_read_chat.py --raw      -> also prints the raw OCR text (use this when lines look wrong)
#   python step7_3_read_chat.py --set-threshold   (not needed, see TUNING below)
#
# BEFORE RUNNING: paste your numbers from 7.2 into GAME_REGION / CHAT_AREA_REL below.
#
# PASS CHECK: put 5 different kinds of lines in the chat (a plain message, a colored one, a long one,
# "Name: text" from a player, a red "Quick-hopping to World 350.." line). At least 9 of 10 lines must be read
# correctly, the [00:41] timestamps must be gone, and no garbage lines from the scrollbar/border may appear.
#
# TUNING if lines are wrong (change the values below, run again):
#   OCR_SCALE      bigger = more accurate but slower (3 or 4)
#   THRESH_MODE    "otsu" (default) or "dark": "dark" keeps only dark pixels, try it if colored text is lost
#   DARK_LEVEL     used by "dark" mode, 0-255 (higher keeps more pixels)

import re
import sys
import time

import cv2
import numpy as np
import pyautogui

# ---- paste from step 7.2 ---------------------------------------------------------------
GAME_REGION = (38, 90, 515, 335)
CHAT_AREA_REL = (4, 340, 482, 112)

# ---- OCR settings ---------------------------------------------------------------------
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_SCALE = 3
THRESH_MODE = "otsu"       # "otsu" or "dark"
DARK_LEVEL = 140
POLL_SECONDS = 2.0
MIN_ALNUM = 3              # a line needs at least this many letters/digits to count (drops junk)


def region_abs(rel):
    return (GAME_REGION[0] + rel[0], GAME_REGION[1] + rel[1], rel[2], rel[3])


def grab(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def ocr_raw(img, psm=6):
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=OCR_SCALE, fy=OCR_SCALE, interpolation=cv2.INTER_CUBIC)
    if THRESH_MODE == "dark":
        th = np.where(gray < DARK_LEVEL, 0, 255).astype(np.uint8)
    else:
        _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if th.mean() < 127:                       # tesseract wants dark text on white
            th = 255 - th
    th = cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(th, config=f"--psm {psm}")


TIMESTAMP = re.compile(r"^\W{0,2}\d{1,2}\s*[:.]\s*\d{2}\W{0,2}\s*")     # "[00:41] " at the start of a line


def clean_lines(raw):
    out = []
    for line in raw.splitlines():
        line = TIMESTAMP.sub("", " ".join(line.split()))
        if sum(ch.isalnum() for ch in line) >= MIN_ALNUM:
            out.append(line)
    return out


def read_chat():
    raw = ocr_raw(grab(region_abs(CHAT_AREA_REL)))
    return clean_lines(raw), raw


def show(lines, raw, with_raw):
    print("-" * 60, time.strftime("%H:%M:%S"))
    if with_raw:
        print("RAW OCR:")
        for l in raw.splitlines():
            print("   |" + l)
        print("CLEANED:")
    if not lines:
        print("   (no lines read)")
    for i, l in enumerate(lines, 1):
        print(f"   {i:2d}. {l}")


def main():
    args = sys.argv[1:]
    with_raw = "--raw" in args
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
        print(f"Tesseract OK, version {pytesseract.get_tesseract_version()}")
    except Exception as e:
        print(f"Tesseract problem: {type(e).__name__}: {e}")
        print("Check TESSERACT_CMD and that pytesseract is installed (python -m pip install pytesseract).")
        return

    print(f"Reading chat area {region_abs(CHAT_AREA_REL)} ... click into the game if you want, nothing is sent.")
    if "--once" in args:
        lines, raw = read_chat()
        show(lines, raw, with_raw)
        return

    last = None
    while True:
        lines, raw = read_chat()
        if lines != last:
            show(lines, raw, with_raw)
            last = lines
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped.")