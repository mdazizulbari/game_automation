import cv2
import numpy as np
import pyautogui
import time

# ============================================
# CONFIGURATION
# ============================================
# Your game window region
GAME_REGION = (38, 90, 515, 335)

# Color ranges for Player Heads (Brown/Yellowish skin tone)
# We use a WIDE range because lighting changes
LOWER_HEAD = np.array([10, 100, 100])  # Hue: 10-30 (Orange/Yellow), Sat: 100+, Val: 100+
UPPER_HEAD = np.array([30, 255, 255])  # Hue: 30, Max Sat/Val

# Size of a player head (approximate)
MIN_HEAD_SIZE = 10  # Minimum width/height
MAX_HEAD_SIZE = 60  # Maximum width/height

# Offset: How many pixels ABOVE the head is the name tag?
# This is the magic number we need to find.
# Usually, the name tag is 20-30 pixels above the head center.
NAME_TAG_OFFSET_Y = -25 

# ============================================
# FUNCTIONS
# ============================================

def capture_region(region):
    """
    Takes a screenshot of the specified region.
    Converts RGB (PyAutoGUI) to BGR (OpenCV).
    """
    screenshot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

def find_player_heads(image):
    """
    Finds player heads by detecting brown/yellow blobs.
    Returns a list of (x, y) coordinates for the HEAD centers.
    """
    # Convert to HSV color space
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    
    # Create a mask for brown/yellow colors (Player skin tones)
    # We ignore blue/green/cyan to avoid false positives from water/floor
    mask = cv2.inRange(hsv, LOWER_HEAD, UPPER_HEAD)
    
    # Clean up the mask: Remove small noise
    kernel = np.ones((3,3), np.uint8)
    # Open: Removes small dots
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    # Close: Fills small holes in the blobs
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    
    # Find contours (blobs)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    detected_heads = []
    
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        
        # Filter by size: Must look like a head
        if MIN_HEAD_SIZE <= w <= MAX_HEAD_SIZE and MIN_HEAD_SIZE <= h <= MAX_HEAD_SIZE:
            # Calculate center of the head
            center_x = x + w // 2
            center_y = y + h // 2
            
            detected_heads.append({
                'center': (center_x, center_y),
                'bbox': (x, y, w, h)
            })
    
    return detected_heads

def click_above_head(head_center, offset_y):
    """
    Calculates the click position above the head.
    """
    cx, cy = head_center
    # The name tag is ABOVE the head, so we subtract Y
    click_x = cx
    click_y = cy + offset_y  # offset_y is negative (e.g., -25)
    return (click_x, click_y)

# ============================================
# MAIN EXECUTION
# ============================================

print("[INFO] Capturing game window...")
frame = capture_region(GAME_REGION)

print("[INFO] Searching for player heads...")
heads = find_player_heads(frame)

print(f"[INFO] Found {len(heads)} player heads.")

# Draw the detected heads and the calculated click points
for head in heads:
    cx, cy = head['center']
    x, y, w, h = head['bbox']
    
    # Draw a RED circle around the HEAD
    cv2.circle(frame, (cx, cy), 5, (0, 0, 255), -1)
    
    # Calculate where the name tag SHOULD be
    click_pos = click_above_head(head['center'], NAME_TAG_OFFSET_Y)
    click_x, click_y = click_pos
    
    # Draw a GREEN circle where we will CLICK
    cv2.circle(frame, (click_x, click_y), 3, (0, 255, 0), -1)
    
    # Draw a line connecting Head -> Click Point
    cv2.line(frame, (cx, cy), (click_x, click_y), (255, 0, 0), 1)

# Show the result
cv2.imshow("Detected Heads & Click Points", frame)
print("[INFO] Press any key to close...")
cv2.waitKey(0)
cv2.destroyAllWindows()