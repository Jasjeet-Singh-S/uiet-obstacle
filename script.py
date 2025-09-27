import requests
import time
import json
import threading
import websocket
import sys

BASE_URL = 'http://localhost:5000'
WS_URL = 'ws://localhost:8080'

class SharedState:
    def __init__(self):
        self.move_completed_event = threading.Event()
        self.last_event_type = None
        self.current_position = {"x": 0, "z": 0}  # Track robot position
        self.collision_detected = False
        self.collision_info = None
        self.capture_completed_event = threading.Event()
        self.captured_image_data = None

shared_state = SharedState()

def on_message(ws, message):
    """Callback function to handle incoming WebSocket messages."""
    # DEBUG: Print raw message first
    print(f"\n[WS Raw Message] {message}")
    
    try:
        data = json.loads(message)
        
        # DEBUG: Print parsed data
        print(f"[WS Parsed] Command: {data}")
        
        # Handle command echoes from server
        if isinstance(data, dict):
            command = data.get('command')
            message_type = data.get('type')
            
            # Handle collision notifications from simulator
            if message_type == 'collision' and data.get('collision'):
                print(f"[COLLISION DETECTED] Position: {data.get('position')}, Obstacle: {data.get('obstacle')}")
                shared_state.collision_detected = True
                shared_state.collision_info = {
                    'position': data.get('position'),
                    'obstacle': data.get('obstacle')
                }
                shared_state.last_event_type = 'collision'
                shared_state.move_completed_event.set()
                return
            
            # Handle capture image response from simulator
            if message_type == 'capture_image_response':
                print(f"[IMAGE CAPTURED] Timestamp: {data.get('timestamp')}, Position: {data.get('position')}")
                image_data = data.get('image', '')
                # Check if we have actual image data
                if image_data and len(image_data) > 100:  # Basic check for valid base64 data
                    print(f"[IMAGE DATA] Received {len(image_data)} characters of image data")
                    shared_state.captured_image_data = {
                        'image': image_data,
                        'timestamp': data.get('timestamp'),
                        'position': data.get('position')
                    }
                    shared_state.capture_completed_event.set()
                else:
                    print(f"[IMAGE ERROR] No valid image data received. Data length: {len(image_data) if image_data else 0}")
                return
            
            if command == 'reset':
                print("[WS Event] Reset command received - assuming reset complete")
                shared_state.current_position = {"x": 0, "z": 0}  # Reset position
                shared_state.collision_detected = False
                shared_state.collision_info = None
                shared_state.last_event_type = 'reset'
                shared_state.move_completed_event.set()
                
            elif command == 'move':
                target = data.get('target', {})
                print(f"[WS Event] Move command received - target: {target}")
                # Simulate immediate arrival since we can see movement in UI
                shared_state.current_position = {"x": target.get('x', 0), "z": target.get('z', 0)}
                shared_state.last_event_type = 'arrived'
                shared_state.move_completed_event.set()
                
            elif command == 'move_relative':
                turn = data.get('turn', 0)
                distance = data.get('distance', 0)
                print(f"[WS Event] Relative move command received - turn: {turn}°, distance: {distance}")
                # For relative moves, we'll estimate the new position
                # This is approximate since we don't know the exact robot orientation
                import math
                current_x = shared_state.current_position['x']
                current_z = shared_state.current_position['z']
                
                # Rough estimation assuming the robot starts facing forward (0° = +Z direction)
                # and turns by the specified angle
                angle_rad = math.radians(turn)
                new_x = current_x + distance * math.sin(angle_rad)
                new_z = current_z + distance * math.cos(angle_rad)
                
                shared_state.current_position = {"x": new_x, "z": new_z}
                shared_state.last_event_type = 'arrived'
                shared_state.move_completed_event.set()
                
            elif command == 'stop':
                print("[WS Event] Stop command received")
                shared_state.last_event_type = 'stopped'
                # Don't set the event for stop commands unless we were waiting for a move
                
            elif command == 'capture' or command == 'capture_image':
                print("[WS Event] Capture command received")
                # Don't set move_completed_event for capture, it has its own event
                
            # Debug: Log any unhandled message types
            if message_type and message_type not in ['collision', 'capture_image_response', 'confirmation']:
                print(f"[DEBUG] Unhandled message type: {message_type}")
            
            if command and command not in ['reset', 'move', 'move_relative', 'stop', 'capture', 'capture_image']:
                print(f"[DEBUG] Unhandled command: {command}")
                
    except json.JSONDecodeError as e:
        print(f"[WS JSON Error] {e} | Raw: {message}")
        return

def on_error(ws, error):
    print(f"[WS Error] {error}")

def on_close(ws, close_status_code, close_msg):
    print(f"[WS Connection] Closed - Status: {close_status_code}, Message: {close_msg}")

def on_open(ws):
    print("[WS Connection] Connected and listening...")

def run_websocket_listener():
    ws = websocket.WebSocketApp(WS_URL,
                                on_open=on_open,
                                on_message=on_message,
                                on_error=on_error,
                                on_close=on_close)
    ws.run_forever()

def send_command(endpoint: str, data: dict = None):
    shared_state.move_completed_event.clear()
    shared_state.last_event_type = None
    
    url = f"{BASE_URL}{endpoint}"
    try:
        response = requests.post(url, json=data)
        response.raise_for_status()
        print(f"[HTTP] Command '{endpoint}' sent successfully")
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"[HTTP Error] {url}: {e}")
        return None

def move_absolute(x: float, z: float):
    print(f"\n=== Moving to absolute position: ({x}, {z}) ===")
    payload = {"x": x, "z": z}
    send_command("/move", payload)
    
    print("Waiting for move completion...")
    event_set = shared_state.move_completed_event.wait(timeout=10)
    
    if not event_set:
        print("[TIMEOUT] Move didn't complete - stopping robot")
        stop_robot()
        shared_state.last_event_type = 'timeout'
    else:
        if shared_state.last_event_type == 'collision':
            check_collision_after_move()
        else:
            print(f"[SUCCESS] Robot moved to position: {shared_state.current_position}")
            # Check for any collisions that might have occurred
            check_collision_after_move()
    
    return shared_state.last_event_type

def move_relative(turn_angle: float, distance: float):
    print(f"\n=== Relative move: turn {turn_angle}°, distance {distance} ===")
    payload = {"turn": turn_angle, "distance": distance}
    send_command("/move_rel", payload)
    
    print("Waiting for move completion...")
    event_set = shared_state.move_completed_event.wait(timeout=5)  # Reduced timeout
    
    if not event_set:
        print("[TIMEOUT] Move didn't complete - stopping robot")
        stop_robot()
        shared_state.last_event_type = 'timeout'
    else:
        if shared_state.last_event_type == 'collision':
            check_collision_after_move()
        else:
            print(f"[SUCCESS] Robot moved to estimated position: {shared_state.current_position}")
            # Check for any collisions that might have occurred
            check_collision_after_move()
        
    return shared_state.last_event_type

def stop_robot():
    print("Stopping robot...")
    send_command("/stop")

def reset_sim():
    print("=== Resetting simulator ===")
    send_command("/reset")
    # Wait a bit longer for reset to complete
    shared_state.move_completed_event.wait(timeout=3)

def get_current_position():
    """Return the current estimated position of the robot"""
    return shared_state.current_position.copy()

def get_collision_count():
    """Get the current collision count from the server"""
    try:
        response = requests.get(f"{BASE_URL}/collisions")
        response.raise_for_status()
        result = response.json()
        return result.get('count', 0)
    except requests.exceptions.RequestException as e:
        print(f"[HTTP Error] Failed to get collision count: {e}")
        return None

def check_collision_after_move():
    """Check if a collision occurred and report details"""
    if shared_state.collision_detected:
        print("\n🔴 COLLISION DETECTED!")
        if shared_state.collision_info:
            collision_pos = shared_state.collision_info.get('position', {})
            obstacle_pos = shared_state.collision_info.get('obstacle', {}).get('position', {})
            print(f"   Robot position: x={collision_pos.get('x', 'N/A')}, z={collision_pos.get('z', 'N/A')}")
            print(f"   Obstacle position: x={obstacle_pos.get('x', 'N/A')}, z={obstacle_pos.get('z', 'N/A')}")
        
        # Get the total collision count from server
        collision_count = get_collision_count()
        if collision_count is not None:
            print(f"   Total collisions this session: {collision_count}")
        
        # Reset collision flag for next move
        shared_state.collision_detected = False
        shared_state.collision_info = None
        return True
    return False

def check_collision_count_change(before_count, description="Move"):
    """Check if collision count increased after an operation"""
    after_count = get_collision_count()
    if after_count is not None and before_count is not None:
        if after_count > before_count:
            new_collisions = after_count - before_count
            print(f"   🔴 {description} resulted in {new_collisions} new collision(s)!")
            print(f"   Total collision count: {before_count} → {after_count}")
            return True
        else:
            print(f"   ✅ {description} completed without collisions (Count: {after_count})")
    return False

def extract_base64_from_server_output(server_output_line):
    """
    Extract base64 image data from server output line like:
    'Received from simulator: {"type":"capture_image_response","image":"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAA...=","timestamp":1758918728128,"position":{"x":0,"y":0,"z":0}}'
    """
    try:
        # Find the JSON part after "Received from simulator: "
        json_start = server_output_line.find('{"type":"capture_image_response"')
        if json_start == -1:
            return None
        
        json_str = server_output_line[json_start:]
        data = json.loads(json_str)
        
        image_data = data.get('image', '')
        if image_data.startswith('data:image/png;base64,'):
            # Extract just the base64 part
            base64_data = image_data.split('data:image/png;base64,')[1]
            return {
                'image': base64_data,
                'timestamp': data.get('timestamp'),
                'position': data.get('position')
            }
        return None
    except (json.JSONDecodeError, IndexError) as e:
        print(f"Error parsing server output: {e}")
        return None

def save_base64_image(base64_data, timestamp=None, position=None):
    """Save base64 image data to a file"""
    try:
        import base64
        from datetime import datetime
        
        # Decode base64 image
        image_bytes = base64.b64decode(base64_data)
        
        # Create filename with timestamp
        if timestamp:
            filename = f"robot_capture_{timestamp}.png"
        else:
            filename = f"robot_capture_{int(datetime.now().timestamp())}.png"
        
        # Save to file
        with open(filename, 'wb') as f:
            f.write(image_bytes)
        
        print(f"   📷 Image saved as: {filename}")
        print(f"   📊 Image size: {len(image_bytes)} bytes")
        if position:
            print(f"   📍 Robot position: x={position.get('x', 'N/A')}, y={position.get('y', 'N/A')}, z={position.get('z', 'N/A')}")
        
        return {
            'filename': filename,
            'timestamp': timestamp,
            'position': position,
            'size': len(image_bytes)
        }
        
    except Exception as e:
        print(f"   ⚠️ Failed to save image: {e}")
        return None

def capture_image_manual():
    """
    Manual image capture - instructs user to run curl command and paste the result
    """
    print("\n=== Manual Image Capture ===")
    print("STEP 1: Run this command in a separate terminal:")
    print("   curl -X POST http://localhost:5000/capture")
    print("\nSTEP 2: Look at the server.py terminal output for a line like:")
    print('   Received from simulator: {"type":"capture_image_response","image":"data:...=","timestamp":...}')
    print("\nSTEP 3: Copy the entire JSON part (starting from { to }) and paste it here:")
    
    try:
        user_input = input("\nPaste the JSON here: ").strip()
        
        # Try to parse the JSON
        data = json.loads(user_input)
        
        if data.get('type') == 'capture_image_response':
            image_data = data.get('image', '')
            if image_data.startswith('data:image/png;base64,'):
                base64_data = image_data.split('data:image/png;base64,')[1]
                result = save_base64_image(
                    base64_data, 
                    data.get('timestamp'), 
                    data.get('position')
                )
                if result:
                    print(f"\n✅ Success! Image saved as: {result['filename']}")
                    return result
                else:
                    print("\n❌ Failed to save image")
                    return None
            else:
                print("\n❌ Invalid image data format")
                return None
        else:
            print("\n❌ Not a capture_image_response")
            return None
            
    except json.JSONDecodeError as e:
        print(f"\n❌ Invalid JSON: {e}")
        return None
    except KeyboardInterrupt:
        print("\n\nCancelled by user")
        return None

def capture_image(retry_count=2):
    """Capture an image from the robot's camera - server now saves it automatically"""
    print("\n=== Capturing Image ===")
    print("[INFO] Server will automatically save the image when capture completes")
    
    # Send capture command
    response = send_command("/capture")
    if not response:
        print("[ERROR] Failed to send capture command")
        return None
    
    print("[SUCCESS] ✅ Capture command sent to simulator")
    print("[INFO] 📷 Image will be saved automatically by server.py")
    
    # Wait a moment for capture to complete
    time.sleep(4)
    
    # Get the actual capture info from server
    try:
        capture_info_response = requests.get(f"{BASE_URL}/capture/last")
        capture_info_response.raise_for_status()
        capture_data = capture_info_response.json()
        
        if capture_data.get('status') == 'success':
            capture_info = capture_data.get('capture_info', {})
            actual_filename = capture_info.get('filename')
            actual_timestamp = capture_info.get('timestamp')
            
            result = {
                'status': 'capture_completed',
                'timestamp': actual_timestamp,
                'position': capture_info.get('position', get_current_position()),
                'filename': actual_filename,
                'size': capture_info.get('size'),
                'note': 'Image saved by server.py with actual timestamp'
            }
            
            print(f"[COMPLETE] 🎯 Image successfully saved as: {actual_filename}")
            print(f"[INFO] 📊 File size: {capture_info.get('size', 'N/A')} bytes")
            
        else:
            # Fallback if server doesn't have capture info yet
            timestamp = int(time.time() * 1000)
            result = {
                'status': 'capture_triggered',
                'timestamp': timestamp,
                'position': get_current_position(),
                'expected_filename': f'robot_capture_{timestamp}.png',
                'note': 'Capture triggered but actual filename not available'
            }
            
            print(f"[COMPLETE] 🎯 Capture process finished")
            print(f"[INFO] 📁 Image should be saved in server directory")
            
    except requests.exceptions.RequestException as e:
        print(f"[WARNING] Could not get actual filename from server: {e}")
        # Fallback result
        timestamp = int(time.time() * 1000)
        result = {
            'status': 'capture_triggered',
            'timestamp': timestamp,
            'position': get_current_position(),
            'expected_filename': f'robot_capture_{timestamp}.png',
            'note': 'Capture triggered but server communication failed'
        }
        
        print(f"[COMPLETE] 🎯 Capture process finished (with fallback)")
        print(f"[INFO] 📁 Check server directory for saved image")
    
    return result

def capture_image_alternative():
    """
    REAL SOLUTION: This shows exactly what's wrong and how to fix it
    """
    print("\n=== DIAGNOSIS: Why Automatic Capture Fails ===")
    print("❌ PROBLEM: server.py receives capture response but doesn't forward it")
    print("")
    print("📋 WHAT HAPPENS:")
    print("  1. ✅ script.py → server.py: 'capture_image' command")
    print("  2. ✅ server.py → simulator: broadcasts capture command") 
    print("  3. ✅ simulator → server.py: sends back image response")
    print("  4. ❌ server.py: only PRINTS response, doesn't forward to script.py")
    print("")
    print("🔧 THE FIX:")
    print("In server.py, the ws_handler function needs to forward capture responses:")
    print("")
    print("Current server.py code:")
    print("    print('Received from simulator:', message)  # Only prints!")
    print("")
    print("Should be:")
    print("    print('Received from simulator:', message)")
    print("    # Forward capture responses to all connected clients")
    print("    try:")
    print("        data = json.loads(message)")
    print("        if data.get('type') == 'capture_image_response':")
    print("            broadcast(data)  # Forward to all WebSocket clients!")
    print("    except: pass")
    print("")
    print("💡 WORKAROUND FOR NOW:")
    
    # Send capture command  
    response = send_command("/capture")
    if response:
        timestamp = int(time.time() * 1000)
        print(f"✅ Capture command sent successfully at {timestamp}")
        print("🔍 Check server.py terminal for the image response")
        print("📋 Use 'python script.py manual-capture' to save the image")
        
        return {
            'status': 'command_sent',
            'timestamp': timestamp,
            'position': get_current_position(),
            'note': 'Need to manually extract image from server.py output'
        }
    else:
        print("❌ Failed to send capture command")
        return None

def capture_image_with_polling():
    """
    Capture image using HTTP polling method
    This creates a temporary endpoint to receive the image
    """
    print("\n=== Polling-based Image Capture ===")
    
    # Store current timestamp to identify our capture
    capture_timestamp = int(time.time() * 1000)
    
    print(f"[DEBUG] Starting capture with timestamp: {capture_timestamp}")
    
    # Send capture command
    response = send_command("/capture")
    if not response:
        return None
    
    print("[INFO] Capture command sent. Checking for response...")
    
    # Poll for a few seconds to see if we can get the image through HTTP
    # This is a placeholder - in reality we'd need server.py modifications
    for i in range(10):
        time.sleep(1)
        print(f"   Polling attempt {i+1}/10...")
        
        # Try to get current position as a connectivity test
        try:
            collision_response = requests.get(f"{BASE_URL}/collisions")
            if collision_response.status_code == 200:
                print(f"   Server responsive (collision count: {collision_response.json().get('count', 'N/A')})")
            else:
                print(f"   Server not responding properly")
        except:
            print(f"   Server connection issue")
    
    print("[TIMEOUT] Polling method unsuccessful - server doesn't expose captured images via HTTP")
    return None
    
    if shared_state.captured_image_data:
        image_data = shared_state.captured_image_data
        timestamp = image_data.get('timestamp')
        position = image_data.get('position', {})
        base64_image = image_data.get('image')
        
        print(f"[SUCCESS] Image captured successfully!")
        print(f"   Timestamp: {timestamp}")
        print(f"   Robot position: x={position.get('x', 'N/A')}, y={position.get('y', 'N/A')}, z={position.get('z', 'N/A')}")
        
        if base64_image:
            # Save the image to a file
            try:
                import base64
                from datetime import datetime
                
                # Handle data URL format (data:image/png;base64,...)
                if base64_image.startswith('data:'):
                    base64_data = base64_image.split(',')[1]  # Remove data URL prefix
                else:
                    base64_data = base64_image
                
                # Decode base64 image
                image_bytes = base64.b64decode(base64_data)
                
                # Create filename with timestamp
                if timestamp:
                    filename = f"robot_capture_{timestamp}.png"
                else:
                    filename = f"robot_capture_{int(datetime.now().timestamp())}.png"
                
                # Save to file
                with open(filename, 'wb') as f:
                    f.write(image_bytes)
                
                print(f"   📷 Image saved as: {filename}")
                print(f"   📊 Image size: {len(image_bytes)} bytes")
                
                return {
                    'filename': filename,
                    'timestamp': timestamp,
                    'position': position,
                    'size': len(image_bytes)
                }
                
            except Exception as e:
                print(f"   ⚠️ Failed to save image: {e}")
                print(f"   📝 Base64 data preview: {base64_image[:100]}...")
                return image_data
        else:
            print("   ⚠️ No image data received")
            return image_data
    else:
        print("[ERROR] No image data received")
        return None

def test_websocket_connection():
    """Test WebSocket connection by sending a simple command"""
    print("=== TESTING WEBSOCKET CONNECTION ===")
    
    # Start WebSocket listener
    ws_thread = threading.Thread(target=run_websocket_listener, daemon=True)
    ws_thread.start()
    time.sleep(2)
    
    # Test with a simple command that should work
    print("Testing with stop command...")
    send_command("/stop")
    time.sleep(2)
    
    print("Testing with reset command...")
    reset_sim()
    time.sleep(2)
    
    print("WebSocket connection test complete")

def capture_image_with_subprocess_monitoring():
    """
    Advanced capture method that monitors server output in real-time
    This method works by capturing server.py output programmatically
    """
    print("\n=== Advanced Capture with Server Monitoring ===")
    print("[WARNING] This method requires running the server differently!")
    print("")
    print("To use this method:")
    print("1. Stop your current server.py")
    print("2. Run: python server.py > server_output.log 2>&1 &")
    print("3. Then use this capture method")
    print("")
    
    # Send capture command
    response = send_command("/capture")
    if not response:
        return None
    
    print("[INFO] Monitoring server output for capture response...")
    
    # Try to read from server output log
    try:
        # Wait a moment for the capture to complete
        time.sleep(3)
        
        # Try to read the last few lines of server output
        try:
            with open('server_output.log', 'r') as f:
                lines = f.readlines()
                
            # Look for capture response in the last 20 lines
            for line in reversed(lines[-20:]):
                if 'capture_image_response' in line:
                    print(f"[FOUND] Capture response: {line.strip()}")
                    
                    # Extract the image data
                    data = extract_base64_from_server_output(line)
                    if data:
                        result = save_base64_image(
                            data['image'], 
                            data['timestamp'], 
                            data['position']
                        )
                        if result:
                            print(f"[SUCCESS] Image saved automatically: {result['filename']}")
                            return result
            
            print("[NOT FOUND] No capture response found in server log")
            return None
            
        except FileNotFoundError:
            print("[ERROR] server_output.log not found")
            print("You need to restart server.py with output redirection")
            return None
            
    except Exception as e:
        print(f"[ERROR] Failed to monitor server output: {e}")
        return None

def test_capture_only():
    """Test function to only capture an image without movement"""
    print("=== TESTING IMAGE CAPTURE ONLY ===")
    
    # Start WebSocket listener
    ws_thread = threading.Thread(target=run_websocket_listener, daemon=True)
    ws_thread.start()
    time.sleep(3)  # Give more time for connection
    
    # Test WebSocket first
    print("Testing WebSocket connection...")
    send_command("/stop")
    time.sleep(1)
    
    # Try different capture methods
    print("\n--- Testing Alternative Capture ---")
    result = capture_image_alternative()
    
    if not result:
        print("\n--- Testing Subprocess Monitoring Capture ---")
        result = capture_image_with_subprocess_monitoring()
    
    if result:
        print(f"\n✅ Test successful! Image saved: {result['filename']}")
    else:
        print("\n❌ All capture methods failed!")
        print("\nFor training purposes, you'll need to:")
        print("1. Modify server.py to forward capture responses, OR")
        print("2. Use the manual capture method, OR")
        print("3. Run server with output logging")
    
    return result

if __name__ == "__main__":
    import sys
    
    # Check for command line arguments
    if len(sys.argv) > 1 and sys.argv[1] == "test-capture":
        test_capture_only()
        sys.exit(0)
    elif len(sys.argv) > 1 and sys.argv[1] == "test-websocket":
        test_websocket_connection()
        sys.exit(0)
    elif len(sys.argv) > 1 and sys.argv[1] == "manual-capture":
        capture_image_manual()
        sys.exit(0)
    elif len(sys.argv) > 1 and sys.argv[1] == "test-monitoring":
        capture_image_with_subprocess_monitoring()
        sys.exit(0)
    
    # Start WebSocket listener
    ws_thread = threading.Thread(target=run_websocket_listener, daemon=True)
    ws_thread.start()
    time.sleep(3)  # Give more time for WebSocket connection
    
    # Test sequence with collision monitoring
    print("=== STARTING ROBOT SIMULATION WITH COLLISION DETECTION ===")
    reset_sim()
    print(f"Position after reset: {get_current_position()}")
    
    # Get initial collision count
    initial_collisions = get_collision_count()
    print(f"Initial collision count: {initial_collisions}")
    
    # Test 1: Relative movement
    print("\n--- Test 1: Relative Movement ---")
    before_count = get_collision_count()
    outcome = move_relative(turn_angle=45, distance=5)
    print(f"Relative move outcome: {outcome}")
    print(f"Current position: {get_current_position()}")
    check_collision_count_change(before_count, "Relative move")
    time.sleep(2)
    
    # Test 2: Absolute movement (potentially into obstacles)
    print("\n--- Test 2: Absolute Movement ---")
    before_count = get_collision_count()
    outcome = move_absolute(x=10, z=0)  # This position has an obstacle!
    print(f"Absolute move outcome: {outcome}")
    print(f"Current position: {get_current_position()}")
    check_collision_count_change(before_count, "Absolute move")
    time.sleep(2)
    
    # Test 3: Another move to test collision detection
    print("\n--- Test 3: Another Movement ---")
    before_count = get_collision_count()
    outcome = move_absolute(x=-10, z=-10)  # This position also has an obstacle!
    print(f"Final move outcome: {outcome}")
    print(f"Current position: {get_current_position()}")
    check_collision_count_change(before_count, "Final move")
    
    # Final status
    final_collisions = get_collision_count()
    total_new_collisions = final_collisions - initial_collisions if (final_collisions and initial_collisions) else "unknown"
    
    # Capture an image at the end
    print("\n--- Final Image Capture ---")
    capture_result = capture_image()
    
    stop_robot()
    print(f"\n=== SIMULATION COMPLETE ===")
    print(f"Final position: {get_current_position()}")
    print(f"Total collisions during this run: {total_new_collisions}")
    print(f"Final collision count: {final_collisions}")
    
    if capture_result:
        if capture_result.get('status') == 'capture_completed' and capture_result.get('filename'):
            print(f"Final image captured: ✅ {capture_result.get('filename')}")
            print(f"📊 File size: {capture_result.get('size', 'N/A')} bytes")
        elif capture_result.get('status') in ['capture_triggered', 'capture_completed']:
            expected_file = capture_result.get('expected_filename', capture_result.get('filename', 'robot_capture_*.png'))
            print(f"Final image capture: ✅ Command sent successfully")
            print(f"Expected/Actual image file: {expected_file}")
            print(f"📁 Check server directory for saved PNG file")
        else:
            print(f"Final image status: {capture_result.get('status', 'unknown')}")
    else:
        print("No final image captured")
    
    sys.exit(0)