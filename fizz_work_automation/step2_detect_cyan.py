import cv2
import numpy as np
import pyautogui

# ============================================
# CONFIGURATION
# ============================================
GAME_REGION = (38, 90, 515, 335)  # Update to your actual game window

# Load the template image (must be in same folder)
TEMPLATE_PATH = "tag_template.png"

# Confidence threshold (higher = stricter matching)
THRESHOLD = 0.75

# ============================================
# FUNCTIONS
# ============================================

def capture_region(region):
    """Take a screenshot of a specific region"""
    screenshot = pyautogui.screenshot(region=region)
    return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)

def find_name_tags_with_template(image, template_path, threshold=THRESHOLD):
    """Use template matching to find all instances of the name tag"""
    
    # Load the template image
    template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
    
    # If template not found, warn and return empty list
    if template is None:
        print(f"[ERROR] Could not load template from '{template_path}'")
        return []

    # Convert full image to grayscale
    gray_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Perform template matching
    result = cv2.matchTemplate(gray_image, template, cv2.TM_CCOEFF_NORMED)

    # Find locations where confidence exceeds threshold
    locations = np.where(result >= threshold)

    # Extract matched points
    points = []
    template_height, template_width = template.shape

    for y, x in zip(*locations[::-1]):  # Reverse order for x,y
        center_x = x + template_width // 2
        center_y = y + template_height // 2
        points.append((center_x, center_y, x, y, template_width, template_height))

    # Optional: Deduplicate overlapping matches
    deduplicated_points = []
    for pt in points:
        cx, cy, x, y, w, h = pt
        is_duplicate = False
        for dp in deduplicated_points:
            dx, dy = dp[0], dp[1]
            distance = ((cx - dx) ** 2 + (cy - dy) ** 2) ** 0.5
            if distance < 10:  # Within 10px considered same
                is_duplicate = True
                break
        if not is_duplicate:
            deduplicated_points.append(pt)

    return deduplicated_points

# ============================================
# MAIN EXECUTION
# ============================================

frame = capture_region(GAME_REGION)
matches = find_name_tags_with_template(frame, TEMPLATE_PATH)

# Draw rectangles around matches
for (cx, cy, x, y, w, h) in matches:
    top_left = (x, y)
    bottom_right = (x + w, y + h)
    cv2.rectangle(frame, top_left, bottom_right, (0, 255, 0), 2)

# Show result
cv2.imshow("Template Matches", frame)
print(f"[INFO] Found {len(matches)} potential name tags")
cv2.waitKey(0)
cv2.destroyAllWindows()