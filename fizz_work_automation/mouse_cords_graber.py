import time
import pyautogui

try:
    while True:
        x, y = pyautogui.position()
        # Raw exact coordinates without spacing adjustment
        print(f"X: {x}, Y: {y}")
        time.sleep(0.05)
except KeyboardInterrupt:
    print("\nDone.")