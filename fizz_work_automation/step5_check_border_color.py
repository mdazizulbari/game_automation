import cv2
import numpy as np
import pyautogui

SCOUT_REGION = (29, 596, 465, 373)  # (x, y, w, h)

# (x, y, w, h) of each entry box, RELATIVE to SCOUT_REGION.  <-- MEASURE THESE from debug_scout.png
ENTRIES = [(14, 48, 200, 32), (14, 88, 200, 32), (14, 128, 200, 32)]

BAND = 3  # px thickness of the edge band to sample

COLOR_RANGES = {
    'green': [((35, 50, 50), (85, 255, 255))],
    'red':   [((0, 100, 50), (15, 255, 255)), ((165, 100, 50), (180, 255, 255))],
    'white': [((0, 0, 160), (180, 40, 255))],
}

def capture_region(region):
    shot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)

def edge_band_mask(w, h, band=BAND):
    """Boolean mask: True only on the outer ring of a w x h box."""
    m = np.ones((h, w), np.uint8)
    m[band:h - band, band:w - band] = 0
    return m.astype(bool)

def classify_entry(hsv_roi):
    h, w = hsv_roi.shape[:2]
    ring = edge_band_mask(w, h)
    ring_size = ring.sum()
    scores = {}
    for name, ranges in COLOR_RANGES.items():
        mask = np.zeros((h, w), np.uint8)
        for lo, hi in ranges:
            mask |= cv2.inRange(hsv_roi, np.array(lo), np.array(hi))
        scores[name] = (mask.astype(bool) & ring).sum() / ring_size  # fraction of ring
    best = max(scores, key=scores.get)
    # Require a meaningful share of the ring, otherwise report unknown
    return (best if scores[best] > 0.25 else 'unknown'), scores

def get_scouting_entry_colors(debug=False):
    img = capture_region(SCOUT_REGION)
    if debug:  # visually verify region + entry boxes
        dbg = img.copy()
        for (x, y, w, h) in ENTRIES:
            cv2.rectangle(dbg, (x, y), (x + w, y + h), (255, 0, 255), 1)
        cv2.imwrite('debug_scout.png', dbg)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    results = []
    for (x, y, w, h) in ENTRIES:
        color, scores = classify_entry(hsv[y:y + h, x:x + w])
        results.append(color)
        if debug:
            print(color, {k: round(v, 2) for k, v in scores.items()})
    return results  # e.g. ['red', 'white', 'white']

if __name__ == '__main__':
    print(get_scouting_entry_colors(debug=True))