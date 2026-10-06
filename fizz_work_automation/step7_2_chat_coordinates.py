# step7_2_chat_coordinates.py  -  STEP 7.2: place the two chat rectangles exactly on your screen
# Nothing is clicked, typed or sent. It takes ONE screenshot and you move the boxes on it.
#
#   python step7_2_chat_coordinates.py
#
# What you see: a frozen screenshot (shown 2x bigger) of the game view + the chat below it.
#   GREEN  box = message area  (only the chat text lines: no scrollbar, no tab buttons, no typing line)
#   YELLOW box = typing line   (the "ZootyB: *" line only)
#   BLUE   box = GAME_REGION   (just for reference)
# Keys (click on the picture window first so it gets the keys):
#   TAB            switch which box you are moving (green <-> yellow)
#   w a s d        move the box 1 px up / left / down / right      (W A S D capitals = 5 px)
#   i k            make it 1 px shorter / taller                   (I K capitals = 5 px)
#   j l            make it 1 px narrower / wider                   (J L capitals = 5 px)
#   r              retake the screenshot (2 s pause so this window is not in the shot)
#   q or ESC       quit and PRINT the two lines to paste into the next step
#
# PASS CHECK: green box covers exactly the chat text lines, yellow box exactly the typing line,
# and the printed numbers are saved by you somewhere (we reuse them in 7.3 to 7.10).
#
# Start tip: put the game in the same state as when the bot runs (chat tab "All", typing line open or closed,
# a few chat lines visible). Do 7.2 once with the line OPEN ("Name: *") and once CLOSED, the box position is the same.

import time

import cv2
import numpy as np
import pyautogui

GAME_REGION = (38, 90, 515, 335)          # same value as scout_bot.py (x, y, w, h on the SCREEN)
EXTRA_BELOW = 170                         # how many pixels below the game view to include (the chat box)
ZOOM = 2

# starting values (estimated from your screenshot), RELATIVE to the top-left of GAME_REGION: (dx, dy, w, h)
boxes = {
    "area":  [4, 340, 482, 112],
    "input": [4, 453, 482, 15],
}
COLORS = {"area": (0, 255, 0), "input": (0, 255, 255)}
NAMES = {"area": "message area (green)", "input": "typing line (yellow)"}


def take_shot():
    gx, gy, gw, gh = GAME_REGION
    sw, sh = pyautogui.size()
    h = min(gh + EXTRA_BELOW, sh - gy)
    shot = pyautogui.screenshot(region=(gx, gy, gw, h))
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


def draw(shot, current):
    big = cv2.resize(shot, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_NEAREST)
    gw, gh = GAME_REGION[2], GAME_REGION[3]
    cv2.rectangle(big, (0, 0), (gw * ZOOM - 1, gh * ZOOM - 1), (255, 128, 0), 1)
    for key, (x, y, w, h) in boxes.items():
        thick = 2 if key == current else 1
        cv2.rectangle(big, (x * ZOOM, y * ZOOM), ((x + w) * ZOOM, (y + h) * ZOOM), COLORS[key], thick)
    x, y, w, h = boxes[current]
    label = f"moving: {NAMES[current]}  rel=({x},{y},{w},{h})  [TAB switch, q quit]"
    cv2.rectangle(big, (0, big.shape[0] - 22), (big.shape[1], big.shape[0]), (0, 0, 0), -1)
    cv2.putText(big, label, (6, big.shape[0] - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLORS[current], 1)
    return big


def main():
    print("Put the game on screen exactly as the bot will see it. Screenshot in 3 s ...")
    time.sleep(3)
    shot = take_shot()
    current = "area"
    title = "7.2 chat coordinates"

    while True:
        cv2.imshow(title, draw(shot, current))
        k = cv2.waitKey(30) & 0xFF
        if k == 255:
            continue
        ch = chr(k) if 32 <= k < 127 else ""
        if k in (27, ord("q")):
            break
        if k == 9:
            current = "input" if current == "area" else "area"
            continue
        if ch == "r":
            cv2.destroyAllWindows()
            time.sleep(2)
            shot = take_shot()
            continue
        step = 5 if ch.isupper() else 1
        c = ch.lower()
        b = boxes[current]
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
    gx, gy = GAME_REGION[0], GAME_REGION[1]
    print("\n==== RESULT (save these) ====")
    print(f"GAME_REGION    = {GAME_REGION}")
    print(f"CHAT_AREA_REL  = {tuple(boxes['area'])}      # message area, relative to GAME_REGION")
    print(f"CHAT_INPUT_REL = {tuple(boxes['input'])}      # typing line, relative to GAME_REGION")
    a, i = boxes["area"], boxes["input"]
    print(f"(absolute screen: area={(gx + a[0], gy + a[1], a[2], a[3])}  input={(gx + i[0], gy + i[1], i[2], i[3])})")


if __name__ == "__main__":
    main()