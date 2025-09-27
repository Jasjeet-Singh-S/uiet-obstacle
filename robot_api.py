"""
Robot API - Clean interface for AI agents to interact with the robot simulator
"""
import time
import threading
from typing import Dict, Tuple, Optional, Any


class RobotAPI:
    """
    Clean API wrapper for robot simulator functions.
    Provides a simple interface for AI agents to control the robot and get information.
    """
    
    def __init__(self):
        """Initialize the Robot API by importing necessary functions from script.py"""
        # Import functions locally to avoid circular imports and initialization issues
        try:
            from script import (
                move_absolute, move_relative, capture_image, 
                get_current_position, get_collision_count, 
                reset_sim, stop_robot, run_websocket_listener,
                shared_state
            )
            
            # Store function references
            self._move_absolute = move_absolute
            self._move_relative = move_relative
            self._capture_image = capture_image
            self._get_position = get_current_position
            self._get_collisions = get_collision_count
            self._reset = reset_sim
            self._stop = stop_robot
            self._shared_state = shared_state
            
            # Start WebSocket listener if not already running
            self._ensure_websocket_connection()
            
            print("[RobotAPI] ✅ Robot API initialized successfully")
            
        except ImportError as e:
            print(f"[RobotAPI] ❌ Failed to import robot functions: {e}")
            raise
    
    def _ensure_websocket_connection(self):
        """Ensure WebSocket connection is established"""
        try:
            from script import run_websocket_listener
            # Start WebSocket listener in daemon thread if not already running
            ws_thread = threading.Thread(target=run_websocket_listener, daemon=True)
            ws_thread.start()
            time.sleep(2)  # Give time for connection
            print("[RobotAPI] 🔗 WebSocket connection established")
        except Exception as e:
            print(f"[RobotAPI] ⚠️ WebSocket connection issue: {e}")
    
    # ==== MOVEMENT METHODS ====
    
    def move_to(self, x: float, z: float) -> Dict[str, Any]:
        """
        Move robot to absolute position (x, z)
        
        Args:
            x: Target x coordinate
            z: Target z coordinate
            
        Returns:
            Dict with move result information
        """
        print(f"[RobotAPI] Moving to position ({x}, {z})")
        
        before_collisions = self.get_collision_count()
        before_position = self.get_position()
        
        result = self._move_absolute(x, z)
        
        after_collisions = self.get_collision_count()
        after_position = self.get_position()
        
        move_info = {
            'success': result not in ['timeout', 'collision'],
            'result_type': result,
            'start_position': before_position,
            'end_position': after_position,
            'collisions_before': before_collisions,
            'collisions_after': after_collisions,
            'new_collisions': after_collisions - before_collisions if (after_collisions and before_collisions) else 0,
            'collision_occurred': after_collisions > before_collisions if (after_collisions and before_collisions) else False
        }
        
        return move_info
    
    def move_relative(self, turn_angle: float, distance: float) -> Dict[str, Any]:
        """
        Move robot relative to current position
        
        Args:
            turn_angle: Angle to turn (degrees)
            distance: Distance to move forward
            
        Returns:
            Dict with move result information
        """
        print(f"[RobotAPI] Relative move: turn {turn_angle}°, distance {distance}")
        
        before_collisions = self.get_collision_count()
        before_position = self.get_position()
        
        result = self._move_relative(turn_angle, distance)
        
        after_collisions = self.get_collision_count()
        after_position = self.get_position()
        
        move_info = {
            'success': result not in ['timeout', 'collision'],
            'result_type': result,
            'start_position': before_position,
            'end_position': after_position,
            'turn_angle': turn_angle,
            'distance': distance,
            'collisions_before': before_collisions,
            'collisions_after': after_collisions,
            'new_collisions': after_collisions - before_collisions if (after_collisions and before_collisions) else 0,
            'collision_occurred': after_collisions > before_collisions if (after_collisions and before_collisions) else False
        }
        
        return move_info
    
    def is_position_safe(self, x: float, z: float) -> bool:
        """
        Test if a position is safe (no collision) by attempting to move there
        WARNING: This actually moves the robot! Use carefully.
        
        Args:
            x: Target x coordinate
            z: Target z coordinate
            
        Returns:
            True if position is safe, False if collision occurs
        """
        move_result = self.move_to(x, z)
        return not move_result['collision_occurred']
    
    # ==== SENSING METHODS ====
    
    def get_position(self) -> Dict[str, float]:
        """
        Get current robot position
        
        Returns:
            Dict with 'x' and 'z' coordinates
        """
        return self._get_position()
    
    def get_collision_count(self) -> int:
        """
        Get total number of collisions that have occurred
        
        Returns:
            Number of collisions
        """
        count = self._get_collisions()
        return count if count is not None else 0
    
    def capture_image(self) -> Dict[str, Any]:
        """
        Capture an image from robot's camera
        
        Returns:
            Dict with capture information including FOV details
        """
        print("[RobotAPI] 📷 Capturing image...")
        result = self._capture_image()
        
        if result:
            print(f"[RobotAPI] ✅ Image capture successful")
            return {
                'success': True,
                'timestamp': result.get('timestamp'),
                'position': self.get_position(),
                'filename': result.get('filename'),
                'expected_filename': result.get('expected_filename'),
                'status': result.get('status', 'completed'),
                'camera_info': {
                    'fov_vertical': 75,  # degrees
                    'fov_horizontal_approx': 100,  # depends on aspect ratio
                    'rotation_range': '±180°',
                    'current_rotation': 0,  # would need to track this
                    'note': 'FOV: 75° vertical, ~100-110° horizontal depending on screen aspect ratio'
                }
            }
        else:
            print(f"[RobotAPI] ❌ Image capture failed")
            return {
                'success': False,
                'timestamp': None,
                'position': self.get_position(),
                'error': 'Capture command failed',
                'camera_info': {
                    'fov_vertical': 75,
                    'fov_horizontal_approx': 100,
                    'note': 'Camera FOV info (capture failed)'
                }
            }

    def get_camera_info(self) -> Dict[str, Any]:
        """
        Get detailed camera configuration information
        
        Returns:
            Dict with camera specifications
        """
        return {
            'fov_vertical_degrees': 75,
            'fov_horizontal_degrees_approx': 100,  # Depends on aspect ratio
            'camera_type': 'PerspectiveCamera',
            'rotation_range_degrees': 360,  # -180 to +180
            'near_plane': 0.1,
            'far_plane': 1000,
            'position_relative_to_robot': {'x': 0, 'y': 0.5, 'z': 0},
            'coverage_area': {
                'description': '75° cone of vision from robot head',
                'effective_range': 'Can see objects within ~1000 units distance',
                'blind_spots': 'Behind robot (±90° from forward direction)'
            },
            'comparison': {
                'human_fov': '~60° focused, ~120° peripheral',
                'robot_fov': '75° (similar to human focused vision)',
                'coverage_percentage': '75/360 = ~20.8% of full circle per capture'
            }
        }
    
    # ==== CONTROL METHODS ====
    
    def stop(self) -> bool:
        """
        Stop robot movement
        
        Returns:
            True if stop command sent successfully
        """
        print("[RobotAPI] 🛑 Stopping robot")
        try:
            self._stop()
            return True
        except Exception as e:
            print(f"[RobotAPI] ❌ Stop failed: {e}")
            return False
    
    def reset(self) -> bool:
        """
        Reset robot to origin position
        
        Returns:
            True if reset successful
        """
        print("[RobotAPI] 🔄 Resetting robot to origin")
        try:
            self._reset()
            time.sleep(2)  # Give time for reset to complete
            return True
        except Exception as e:
            print(f"[RobotAPI] ❌ Reset failed: {e}")
            return False
    
    # ==== UTILITY METHODS ====
    
    def get_state_info(self) -> Dict[str, Any]:
        """
        Get comprehensive state information about the robot
        
        Returns:
            Dict with all relevant state information
        """
        return {
            'position': self.get_position(),
            'collision_count': self.get_collision_count(),
            'timestamp': int(time.time() * 1000)
        }
    
    def calculate_distance(self, pos1: Dict[str, float], pos2: Dict[str, float]) -> float:
        """
        Calculate Euclidean distance between two positions
        
        Args:
            pos1: First position dict with 'x' and 'z' keys
            pos2: Second position dict with 'x' and 'z' keys
            
        Returns:
            Distance between positions
        """
        import math
        dx = pos2['x'] - pos1['x']
        dz = pos2['z'] - pos1['z']
        return math.sqrt(dx*dx + dz*dz)
    
    def is_in_bounds(self, x: float, z: float, margin: float = 5.0) -> bool:
        """
        Check if position is within simulator bounds
        
        Args:
            x: X coordinate
            z: Z coordinate  
            margin: Safety margin from edges
            
        Returns:
            True if position is within bounds
        """
        # Simulator floor is 100x100 centered at origin
        max_coord = 50 - margin
        min_coord = -50 + margin
        
        return (min_coord <= x <= max_coord) and (min_coord <= z <= max_coord)
    
    def get_safe_random_position(self, margin: float = 10.0) -> Dict[str, float]:
        """
        Generate a random position within safe bounds
        
        Args:
            margin: Safety margin from edges
            
        Returns:
            Dict with random 'x' and 'z' coordinates
        """
        import random
        
        max_coord = 50 - margin
        min_coord = -50 + margin
        
        return {
            'x': random.uniform(min_coord, max_coord),
            'z': random.uniform(min_coord, max_coord)
        }
    
    def calculate_camera_coverage(self, robot_position: Dict[str, float] = None, camera_rotation: float = 0) -> Dict[str, Any]:
        """
        Calculate what area the camera can see from current/given position
        
        Args:
            robot_position: Robot position dict (uses current if None)
            camera_rotation: Camera rotation in degrees (0 = forward)
            
        Returns:
            Dict with coverage area information
        """
        import math
        
        if robot_position is None:
            robot_position = self.get_position()
        
        # Camera specs
        fov_vertical = 75  # degrees
        fov_horizontal = 100  # approximate
        max_range = 50  # practical range in simulator
        
        # Convert rotation to radians
        rotation_rad = math.radians(camera_rotation)
        
        # Calculate the viewing cone
        half_fov_h = math.radians(fov_horizontal / 2)
        
        # Camera direction vectors
        forward_x = math.sin(rotation_rad)
        forward_z = math.cos(rotation_rad)
        
        # Left and right edges of FOV
        left_angle = rotation_rad - half_fov_h
        right_angle = rotation_rad + half_fov_h
        
        return {
            'robot_position': robot_position,
            'camera_rotation_degrees': camera_rotation,
            'fov_horizontal_degrees': fov_horizontal,
            'fov_vertical_degrees': fov_vertical,
            'max_range': max_range,
            'coverage_cone': {
                'center_direction': {'x': forward_x, 'z': forward_z},
                'left_edge_angle_degrees': math.degrees(left_angle),
                'right_edge_angle_degrees': math.degrees(right_angle),
                'coverage_area_percentage': fov_horizontal / 360 * 100
            },
            'blind_spots': {
                'behind_degrees': f"{camera_rotation + 180 - fov_horizontal/2:.0f} to {camera_rotation + 180 + fov_horizontal/2:.0f}",
                'description': f"Cannot see {360 - fov_horizontal}° behind robot"
            },
            'optimal_positions': self._calculate_optimal_viewing_positions(robot_position, camera_rotation)
        }
    
    def _calculate_optimal_viewing_positions(self, robot_pos: Dict[str, float], rotation: float) -> Dict[str, Any]:
        """Helper to calculate optimal positions for full area coverage"""
        import math
        
        fov = 100  # horizontal FOV
        positions_for_full_coverage = math.ceil(360 / fov)  # How many positions needed for 360° view
        
        optimal_rotations = []
        for i in range(positions_for_full_coverage):
            angle = i * (360 / positions_for_full_coverage)
            optimal_rotations.append(angle)
        
        return {
            'positions_needed_for_full_coverage': positions_for_full_coverage,
            'optimal_rotation_angles': optimal_rotations,
            'overlap_percentage': (fov * positions_for_full_coverage - 360) / 360 * 100 if fov * positions_for_full_coverage > 360 else 0
        }
    
    # ==== TESTING METHODS ====
    
    def test_connection(self) -> bool:
        """
        Test if robot API is working properly
        
        Returns:
            True if all basic functions work
        """
        print("[RobotAPI] 🧪 Testing robot connection...")
        
        try:
            # Test basic functions
            pos = self.get_position()
            collisions = self.get_collision_count()
            
            print(f"[RobotAPI] Current position: {pos}")
            print(f"[RobotAPI] Current collisions: {collisions}")
            
            # Test stop command
            self.stop()
            
            print("[RobotAPI] ✅ Connection test successful")
            return True
            
        except Exception as e:
            print(f"[RobotAPI] ❌ Connection test failed: {e}")
            return False


# ==== CONVENIENCE FUNCTIONS ====

def create_robot_api() -> RobotAPI:
    """
    Convenience function to create and test a RobotAPI instance
    
    Returns:
        Initialized RobotAPI instance
    """
    api = RobotAPI()
    
    # Test the connection
    if api.test_connection():
        print("[RobotAPI] 🤖 Robot API ready for use!")
        return api
    else:
        print("[RobotAPI] ⚠️ Robot API created but connection issues detected")
        return api


if __name__ == "__main__":
    # Test the API when run directly
    print("=== Testing Robot API ===")
    
    api = create_robot_api()
    
    # Demo basic functionality
    print("\n--- Basic Info ---")
    print(f"Position: {api.get_position()}")
    print(f"Collisions: {api.get_collision_count()}")
    print(f"State: {api.get_state_info()}")
    
    print("\n--- Testing Utilities ---")
    pos1 = {'x': 0, 'z': 0}
    pos2 = {'x': 10, 'z': 10}
    print(f"Distance between {pos1} and {pos2}: {api.calculate_distance(pos1, pos2):.2f}")
    
    random_pos = api.get_safe_random_position()
    print(f"Safe random position: {random_pos}")
    print(f"Is (45, 45) in bounds? {api.is_in_bounds(45, 45)}")
    print(f"Is (60, 60) in bounds? {api.is_in_bounds(60, 60)}")
    
    print("\n--- Camera Information ---")
    camera_info = api.get_camera_info()
    print(f"Camera FOV: {camera_info['fov_vertical_degrees']}° vertical, ~{camera_info['fov_horizontal_degrees_approx']}° horizontal")
    print(f"Coverage per capture: {camera_info['comparison']['coverage_percentage']}")
    
    print("\n--- Camera Coverage Analysis ---")
    coverage = api.calculate_camera_coverage()
    print(f"Current coverage area: {coverage['coverage_cone']['coverage_area_percentage']:.1f}% of full circle")
    print(f"Positions needed for full 360° coverage: {coverage['optimal_positions']['positions_needed_for_full_coverage']}")
    print(f"Optimal rotation angles: {coverage['optimal_positions']['optimal_rotation_angles']}")
    
    print("\n🤖 Robot API test complete!")
