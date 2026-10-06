# step7_1_greetings.py  -  STEP 7.1: greeting list + memory of the last one used
# Pure Python, no game, no screen, nothing is sent.
#
#   python step7_1_greetings.py              -> prints the NEXT greeting (name "Endoflife") and remembers it
#   python step7_1_greetings.py Bob          -> same, with the name Bob
#   python step7_1_greetings.py --list       -> shows the whole list and which one is next
#   python step7_1_greetings.py --reset      -> forget the memory, start from the first greeting again
#
# PASS CHECK: run it 15 times. Every run must print a DIFFERENT greeting, in list order,
# and after the last one it must go back to the first. Closing the terminal must not break the order.

import json
import os
import re
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(BASE_DIR, "logs", "chat_state.json")   # inside logs/, which git ignores

GREETINGS = [
    "Yooo {name}",
    "yoyo {name}",
    "ayoo {name}",
    "ayoo sup {name}",
    "yoo what good {name}",
    "whats good {name}",
    "howdy {name}",
    "ayoo howdy {name}",
    "hello {name}",
    "{name} you there?",
    "{name} whats up man",
]

CHAT_MAX_LEN = 80   # the game cuts messages at 80 characters


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    gi = os.path.join(os.path.dirname(STATE_FILE), ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w", encoding="utf-8") as f:
            f.write("*\n")
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)


def clean_name(name):
    return re.sub(r"[^A-Za-z0-9 _\-]", "", name).strip() or "mate"


def get_next_index(state):
    return int(state.get("next", 0)) % len(GREETINGS)


def build_message(name, index):
    return GREETINGS[index].replace("{name}", clean_name(name))


def use_next_greeting(name):
    """Returns the message and remembers that it was used."""
    state = load_state()
    index = get_next_index(state)
    message = build_message(name, index)
    state["next"] = (index + 1) % len(GREETINGS)
    state["last_text"] = message
    state["last_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_state(state)
    return message, index


def main():
    args = sys.argv[1:]

    if "--reset" in args:
        try:
            os.remove(STATE_FILE)
            print("Memory cleared. Next run starts from greeting #1.")
        except OSError:
            print("Nothing to clear.")
        return

    if "--list" in args:
        nxt = get_next_index(load_state())
        for i, g in enumerate(GREETINGS):
            mark = "   <-- NEXT" if i == nxt else ""
            print(f"{i + 1:2d}. {g}{mark}")
        return

    name = args[0] if args else "Endoflife"
    message, index = use_next_greeting(name)
    print(f"Greeting #{index + 1} of {len(GREETINGS)}: {message}   ({len(message)} chars)")
    if len(message) > CHAT_MAX_LEN:
        print(f"WARNING: longer than {CHAT_MAX_LEN} characters, the game would cut it.")


if __name__ == "__main__":
    main()