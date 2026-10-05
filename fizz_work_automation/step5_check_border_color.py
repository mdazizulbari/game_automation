import cv2
import numpy as np
import pyautogui

SCOUT_REGION = (29, 596, 465, 373)  # (x, y, w, h)

COLOR_RANGES = {
    'green': [((35, 50, 50), (85, 255, 255))],
    'red':   [((0, 100, 50), (15, 255, 255)), ((165, 100, 50), (180, 255, 255))],
    'white': [((0, 0, 170), (180, 50, 255))],
}

def capture_region(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)

def color_mask(hsv, ranges):
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in ranges:
        mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
    return mask

def find_entries(img, min_w=120, min_h=20, max_h=60):
    """Find box-shaped outlines per color. Returns [(x, y, w, h, color)] sorted top to bottom."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    found = []
    for name, ranges in COLOR_RANGES.items():
        mask = cv2.dilate(color_mask(hsv, ranges), np.ones((3, 3), np.uint8))  # join broken borders
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, w, h = cv2.boundingRect(c)
            if w >= min_w and min_h <= h <= max_h:   # entry-sized outline only
                found.append((x, y, w, h, name))
    return sorted(found, key=lambda b: b[1])

def get_scouting_entry_colors(debug=True):
    img = capture_region(SCOUT_REGION)
    cv2.imwrite('scout_capture.png', img)  # RAW capture, open this first
    print('capture size (w, h):', img.shape[1], img.shape[0])

    entries = find_entries(img)
    if debug:
        dbg = img.copy()
        for (x, y, w, h, name) in entries:
            cv2.rectangle(dbg, (x, y), (x + w, y + h), (255, 0, 255), 1)
            print(f'{name:5s} box x={x} y={y} w={w} h={h}')
        cv2.imwrite('debug_scout.png', dbg)
    return [e[4] for e in entries]

if __name__ == '__main__':
    print(get_scouting_entry_colors())