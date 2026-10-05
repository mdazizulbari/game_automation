import cv2
import numpy as np
import pyautogui

GAME_REGION = (38, 90, 515, 335)

def capture_region(region):
    screenshot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

# ADDED: separate mask builder so we can inspect it for debugging
def build_cyan_mask(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lower_cyan = np.array([85, 120, 150])   # CHANGED: tighter hue/saturation
    upper_cyan = np.array([98, 255, 255])
    return cv2.inRange(hsv, lower_cyan, upper_cyan)

def find_cyan_name_tags(image):
    mask = build_cyan_mask(image)

    # CHANGED: removed MORPH_OPEN (it deletes 1px-wide text strokes).
    # ADDED: wide horizontal dilation to merge letters (and the space
    # in "Box Truck") into a single blob per name.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3))
    merged = cv2.dilate(mask, kernel, iterations=1)

    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)

        # ADDED: count real (un-dilated) cyan pixels in the box to reject
        # random cyan specks that happen to form a blob of the right size
        raw_pixels = cv2.countNonZero(mask[y:y + h, x:x + w])

        if 15 < w < 140 and 5 < h < 25 and raw_pixels >= 15:
            candidates.append((x, y, w, h))

    return candidates, mask  # CHANGED: also return mask for debugging

# ADDED: click any pixel in the window to print its HSV, so you can
# tune the range from real data instead of guessing
def sample_hsv(event, x, y, flags, param):
    if event == cv2.EVENT_LBUTTONDOWN:
        hsv = cv2.cvtColor(param, cv2.COLOR_BGR2HSV)
        print(f"BGR={param[y, x]}  HSV={hsv[y, x]}  at ({x},{y})")

frame = capture_region(GAME_REGION)
candidates, mask = find_cyan_name_tags(frame)

debug = frame.copy()
for (x, y, w, h) in candidates:
    cv2.rectangle(debug, (x, y), (x + w, y + h), (0, 255, 0), 1)

cv2.imshow("Detected Cyan Tags", debug)
cv2.imshow("Raw cyan mask", mask)  # ADDED: if this is empty, the color range is wrong
cv2.setMouseCallback("Detected Cyan Tags", sample_hsv, frame)
cv2.waitKey(0)
cv2.destroyAllWindows()

print(f"[INFO] Found {len(candidates)} possible cyan tags.")