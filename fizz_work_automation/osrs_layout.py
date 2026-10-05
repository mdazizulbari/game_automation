import ctypes
import json
import os
import sys
import time

# ADDED: must run before any screen/window call so coordinates are real pixels
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

import cv2
import numpy as np
import pyautogui
import pygetwindow as pgw  # comes with pyautogui; else: pip install pygetwindow

LAYOUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "layout.json")
CHAT_LINE_H = 12  # px height of one chat text line (glyphs + descenders)


def grab(region=None):
    """Screenshot of region=(left, top, width, height) as a BGR array."""
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)


# ---------- window handling ----------
def find_window():
    for w in pgw.getWindowsWithTitle("RuneLite"):
        # size filter skips e.g. an Explorer folder that happens to be named RuneLite
        if w.width > 600 and w.height > 400 and not w.isMinimized:
            return w
    return None


def focus(win):
    try:
        win.activate()
    except Exception:
        pass  # pygetwindow sometimes raises even when it worked
    time.sleep(0.3)
    active = pgw.getActiveWindow()
    if active is None or "RuneLite" not in active.title:
        # fallback: click the title bar (harmless) to take focus
        pyautogui.click(win.left + win.width // 2, win.top + 12)
        time.sleep(0.3)


# ---------- layout: window-relative offsets -> absolute screen regions ----------
def get_regions():
    """Returns (game_region, chat_region) as (left, top, w, h) in screen pixels.
    Recomputed from the window's CURRENT position on every call."""
    win = find_window()
    if win is None:
        sys.exit("[ERROR] RuneLite window not found (minimized?).")
    if not os.path.exists(LAYOUT_FILE):
        sys.exit("[ERROR] Run once: python osrs_layout.py --calibrate")
    with open(LAYOUT_FILE) as f:
        lay = json.load(f)

    def place(rel):
        dx, dy, w, h = rel
        return (win.left + dx, win.top + dy, w, h)

    return place(lay["game"]), place(lay["chat"])


# ---------- one-time calibration ----------
def _draw_box(title, img, scale):
    shown = cv2.resize(img, None, fx=scale, fy=scale)
    x, y, w, h = cv2.selectROI(title, shown, showCrosshair=False)
    cv2.destroyAllWindows()
    if w == 0 or h == 0:
        sys.exit("[ERROR] No region selected.")
    return int(x / scale), int(y / scale), int(w / scale), int(h / scale)


def _snap_to_last_line(crop):
    """Finds the lowest text row in the crop; returns (top, height) of that single line."""
    bg = np.median(crop.reshape(-1, 3), axis=0)         # beige chat background dominates
    dist = np.abs(crop.astype(int) - bg).sum(axis=2)    # per-pixel distance from background
    rows = np.where((dist > 120).sum(axis=1) >= 3)[0]   # rows that contain text pixels
    if len(rows) == 0:
        return None
    bottom = int(rows.max())
    top = max(0, bottom - CHAT_LINE_H + 1)
    return top, bottom - top + 1


def calibrate():
    win = find_window()
    if win is None:
        sys.exit("[ERROR] RuneLite window not found.")
    focus(win)
    time.sleep(0.5)
    img = grab()
    scale = min(1.0, 1400 / img.shape[1])

    print("1/2: drag a box around the GAME VIEWPORT (3D view), press ENTER")
    gx, gy, gw, gh = _draw_box("1/2 game viewport - ENTER", img, scale)

    print("2/2: drag a box around the LAST 1-2 chat message lines (NOT the 'Name: *' input line), press ENTER")
    cx, cy, cw, ch = _draw_box("2/2 last chat lines - ENTER", img, scale)

    snap = _snap_to_last_line(img[cy:cy + ch, cx:cx + cw])
    if snap is None:
        sys.exit("[ERROR] No text found in the chat box. Make sure a message is visible.")
    top, h = snap
    cy, ch = cy + top, h  # box is now exactly the bottom chat line

    layout = {
        "game": [gx - win.left, gy - win.top, gw, gh],
        "chat": [cx - win.left, cy - win.top, cw, ch],
    }
    with open(LAYOUT_FILE, "w") as f:
        json.dump(layout, f)
    print(f"[OK] Saved window-relative layout: {layout}")


def check():
    """Draws both regions on a screenshot. Move the window and re-run to confirm they follow it."""
    game, chat = get_regions()
    img = grab()
    for (x, y, w, h), color in ((game, (0, 255, 0)), (chat, (0, 0, 255))):
        cv2.rectangle(img, (x, y), (x + w, y + h), color, 2)
    scale = min(1.0, 1400 / img.shape[1])
    cv2.imshow("green=game, red=chat line (any key closes)", cv2.resize(img, None, fx=scale, fy=scale))
    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    if "--calibrate" in sys.argv:
        calibrate()
    elif "--check" in sys.argv:
        check()
    else:
        print("Usage: python osrs_layout.py --calibrate | --check")