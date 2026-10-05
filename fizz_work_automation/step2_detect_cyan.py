import cv2
import numpy as np
import pyautogui

# ============================================
# CONFIGURATION: Game window region
# ============================================
# (x, y, width, height) - coordinates of your game window
GAME_REGION = (38, 90, 515, 335)

# ============================================
# FUNCTION: Capture a specific region of the screen
# ============================================
def capture_region(region):
    # Take a screenshot of the specified region
    screenshot = pyautogui.screenshot(region=region)
    # Convert RGB (PyAutoGUI format) to BGR (OpenCV format)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

# ============================================
# FUNCTION: Find all cyan name tags in the image
# ============================================
def find_cyan_name_tags(image):
    # Convert image from BGR color space to HSV color space
    # HSV = Hue (color), Saturation (intensity), Value (brightness)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    
    # Define LOWER bound for cyan color
    # Hue: 80-100 (cyan is around 90 in OpenCV's 0-180 scale)
    # Saturation: 50-255 (allow some color intensity variation)
    # Value: 150-255 (bright enough to be visible)
    lower_cyan = np.array([80, 50, 150])
    
    # Define UPPER bound for cyan color
    # Same hue range, max saturation and value
    upper_cyan = np.array([100, 255, 255])
    
    # Create a mask that highlights only cyan pixels
    # Pixels within the range become white (255), others black (0)
    mask = cv2.inRange(hsv, lower_cyan, upper_cyan)
    
    # Create a 3x3 kernel (small square) for morphological operations
    kernel = np.ones((3, 3), np.uint8)
    
    # MORPH_OPEN: Remove small noise (tiny white dots)
    # First erode (shrink), then dilate (grow) to clean up
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    
    # MORPH_CLOSE: Fill small holes in the mask
    # First dilate (grow), then erode (shrink) to connect nearby pixels
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    
    # Find all contours (connected white regions in the mask)
    # RETR_EXTERNAL: Only get outer contours (ignore nested shapes)
    # CHAIN_APPROX_SIMPLE: Compress horizontal/vertical segments
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # List to store detected name tag positions
    candidates = []
    
    # Loop through each contour found
    for cnt in contours:
        # Get bounding rectangle around the contour
        x, y, w, h = cv2.boundingRect(cnt)
        
        # Filter by size to avoid false positives
        # Name tags are typically 15-120px wide, 5-25px tall
        if 15 < w < 120 and 5 < h < 25:
            candidates.append((x, y, w, h))
    
    # Return all detected name tag positions
    return candidates

# ============================================
# MAIN EXECUTION
# ============================================
# Capture the game window region
frame = capture_region(GAME_REGION)

# Find all cyan name tags in the captured frame
candidates = find_cyan_name_tags(frame)

# Draw green rectangles around detected tags for visualization
for (x, y, w, h) in candidates:
    # Draw rectangle on the frame
    # (x, y) = top-left corner, (x+w, y+h) = bottom-right corner
    # (0, 255, 0) = green color in BGR format, 1 = line thickness
    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 1)

# Display the result in a window
cv2.imshow("Detected Cyan Tags", frame)

# Wait for any key press, then close all windows
print(f"[INFO] Found {len(candidates)} possible cyan tags.")
cv2.waitKey(0)
cv2.destroyAllWindows()