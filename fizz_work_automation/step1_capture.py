import cv2
import numpy as np
import pyautogui

# Adjust these to match your game window
GAME_REGION = (38, 90, 515, 335)  # (x, y, width, height)

def capture_region(region):
    screenshot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

while True:
    frame = capture_region(GAME_REGION)
    cv2.imshow("Game View", frame)
    if cv2.waitKey(1) == ord('q'):
        break

cv2.destroyAllWindows()