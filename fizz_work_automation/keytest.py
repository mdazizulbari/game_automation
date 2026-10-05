import sys
import time

import pyautogui

pyautogui.FAILSAFE = True  # slam the mouse into a corner to abort

# What you press BY HAND to hop (RuneLite > World Hopper > "Quick-hop next world")
HOP_KEYS = ("ctrl", "shift", "right")

# python keytest.py                 -> pyautogui
# python keytest.py pydirectinput   -> pydirectinput (pip install pydirectinput)
BACKEND = sys.argv[1] if len(sys.argv) > 1 else "pyautogui"
if BACKEND == "pydirectinput":
    import pydirectinput as kb
else:
    kb = pyautogui


def press_combo(keys):
    *mods, key = keys
    try:
        for m in mods:
            kb.keyDown(m)
        time.sleep(0.1)
        kb.press(key)
        time.sleep(0.1)
    finally:
        for m in reversed(mods):   # never leave modifiers stuck down
            kb.keyUp(m)


print(f"Backend: {BACKEND}. Click into the RuneLite game view now. Starting in 5s...")
time.sleep(5)

# TEST A: can ANY key reach RuneLite? (harmless: typed into the chat box, never sent)
print("TEST A: typing 'xyz' into the chat input line...")
for ch in "xyz":
    kb.press(ch)
    time.sleep(0.15)
time.sleep(2)                      # look at the chat input line NOW
for _ in range(3):
    kb.press("backspace")          # clears it again
    time.sleep(0.1)
print("  -> Did 'xyz' appear after 'ZootyB:' in the chat?")

# TEST B: the actual hop combo, once
print(f"TEST B in 5s: sending {HOP_KEYS} once...")
time.sleep(5)
press_combo(HOP_KEYS)
print("  -> Did chat show 'Quick-hopping to World X..'?")