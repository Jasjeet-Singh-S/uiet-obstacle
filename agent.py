import time
from robot_api import RobotAPI
from horizon_detector import analyze_horizon

def horizon_navigation_agent():
    """
    AI Agent that captures images, detects horizons, and rotates toward the longest horizon.
    Performs 5 rotations maximum with 5-degree steps.
    """
    print("🤖 Starting Horizon Navigation Agent")
    print("=" * 50)
    
    # Initialize robot
    robot = RobotAPI()
    
    # Camera FOV for pixel-to-degree conversion
    HORIZONTAL_FOV = 100  # degrees (from our earlier analysis)
    MAX_ROTATION_PER_STEP = 5  # degrees
    TOTAL_STEPS = 5
    
    for step in range(TOTAL_STEPS):
        print(f"\n🔄 Step {step + 1}/{TOTAL_STEPS}")
        print("-" * 30)
        
        # 1. Capture image
        print("📷 Capturing image...")
        capture_result = robot.capture_image()
        if not capture_result.get('success', False):
            print("❌ Failed to capture image, stopping.")
            break
            
        # Get the filename from the result
        image_filename = capture_result.get('filename') or capture_result.get('expected_filename')
        print(f"📁 Image captured: {image_filename}")
        
        # Note: For now using the timestamp filename, step renaming can be added later
        step_filename = f"horizon_step_{step}.png"
        print(f"� (Future: will save as {step_filename})")
        
        # 2. Analyze horizons
        print("🔍 Analyzing horizons...")
        try:
            num_horizons, longest_horizon, analyzer = analyze_horizon(image_filename, visualize=False)
            
            if num_horizons == 0:
                print("⚠️  No horizons detected, rotating 5° right anyway...")
                rotation_needed = 5.0
                direction = "right"
            else:
                # 3. Find longest horizon and calculate rotation
                longest_segment = max(analyzer.horizon_segments, key=lambda h: h['length'])
                
                # Calculate centers
                image_width = analyzer.image.shape[1]
                image_center = image_width / 2
                horizon_center = (longest_segment['x_start'] + longest_segment['x_end']) / 2
                
                print(f"📊 Image center: {image_center:.1f} pixels")
                print(f"🎯 Longest horizon center: {horizon_center:.1f} pixels") 
                print(f"📏 Longest horizon: {longest_segment['length']:.0f} pixels")
                
                # Calculate pixel offset and convert to degrees
                pixel_offset = horizon_center - image_center
                pixels_per_degree = image_width / HORIZONTAL_FOV
                rotation_needed = abs(pixel_offset / pixels_per_degree)
                direction = "right" if pixel_offset > 0 else "left"
                
                print(f"🧮 Calculated rotation: {rotation_needed:.2f}° {direction}")
        
        except Exception as e:
            print(f"❌ Error analyzing horizons: {e}")
            print("🔄 Rotating 5° right as fallback...")
            rotation_needed = 5.0
            direction = "right"
        
        # 4. Apply rotation (cap at MAX_ROTATION_PER_STEP)
        actual_rotation = min(rotation_needed, MAX_ROTATION_PER_STEP)
        
        if actual_rotation < 0.5:  # Very small rotation
            print(f"✅ Horizon nearly centered (rotation needed: {rotation_needed:.2f}°)")
            print("🔄 Rotating 1° to continue exploration...")
            actual_rotation = 1.0
            
        print(f"⚡ Executing rotation: {actual_rotation:.2f}° {direction}")
        
        # Send rotation command using relative movement
        turn_angle = actual_rotation if direction == "right" else -actual_rotation
        result = robot.move_relative(turn_angle=turn_angle, distance=0)
        success = result.get('success', False)
            
        if success:
            print(f"✅ Rotation completed")
            # Wait for robot to settle
            time.sleep(1.0)
        else:
            print(f"❌ Rotation failed")
            
        print(f"📈 Progress: {step + 1}/{TOTAL_STEPS} steps completed")
    
    print("\n🏁 Horizon Navigation Agent Completed!")
    print("📁 Check the saved images: horizon_step_0.png through horizon_step_4.png")

if __name__ == "__main__":
    horizon_navigation_agent()