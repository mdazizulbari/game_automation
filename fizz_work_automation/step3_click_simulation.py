import cv2
import numpy as np
import pyautogui
import time

pyautogui.FAILSAFE = True  # ADDED: slam the mouse into a screen corner to abort instantly

# pyautogui regions are (left, top, WIDTH, HEIGHT), not (x1, y1, x2, y2)
GAME_REGION = (38, 90, 515, 335)

DRY_RUN = True          # ADDED: True = move mouse + show preview, no clicking
CLICK_OFFSET_Y = 15     # ADDED: pixels below the BOTTOM of the name tag (tune this)

def capture_region(region):
    screenshot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

# CHANGED: uses the detection that worked in step 2 (no MORPH_OPEN, horizontal dilation)
def find_cyan_name_tags(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([85, 120, 150]), np.array([98, 255, 255]))

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3))
    merged = cv2.dilate(mask, kernel, iterations=1)

    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    tags = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        raw_pixels = cv2.countNonZero(mask[y:y + h, x:x + w])
        if 15 < w < 140 and 5 < h < 25 and raw_pixels >= 15:
            tags.append((x, y, w, h))
    return tags

# ADDED: convert a tag box (frame coords) into absolute screen coords for pyautogui
def tag_to_click_point(tag):
    x, y, w, h = tag
    screen_x = GAME_REGION[0] + x + w // 2
    screen_y = GAME_REGION[1] + y + h + CLICK_OFFSET_Y
    return screen_x, screen_y

# ADDED: show exactly where we WOULD click (green box = tag, red cross = target)
def show_preview(frame, tags):
    debug = frame.copy()
    for tag in tags:
        x, y, w, h = tag
        cv2.rectangle(debug, (x, y), (x + w, y + h), (0, 255, 0), 1)
        cx = x + w // 2
        cy = y + h + CLICK_OFFSET_Y
        cv2.drawMarker(debug, (cx, cy), (0, 0, 255), cv2.MARKER_CROSS, 10, 1)
    cv2.imshow("Click targets", debug)
    cv2.waitKey(1)

def main():
    # CHANGED: loop over single targets, re-detecting every time, instead of
    # clicking a list built from one stale frame
    for i in range(3):  # ADDED: bounded loop for testing
        frame = capture_region(GAME_REGION)
        tags = find_cyan_name_tags(frame)
        show_preview(frame, tags)

        if not tags:
            print(f"[{i}] No players detected.")
            time.sleep(1)
            continue

        # Pick the first target found (replace with nearest-to-center etc. later)
        cx, cy = tag_to_click_point(tags[0])
        print(f"[{i}] {len(tags)} tag(s). Target screen pos: ({cx}, {cy})")

        pyautogui.moveTo(cx, cy, duration=0.15)
        if not DRY_RUN:
            pyautogui.click()
        time.sleep(1.0)

    cv2.destroyAllWindows()
    print("[DONE]")

if __name__ == "__main__":
    main()