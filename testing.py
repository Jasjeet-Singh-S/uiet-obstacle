from horizon_detector import analyze_horizon

num_horizons, longest_horizon, analyzer = analyze_horizon('robot_capture_1758929043617.png')
print(f"Found {num_horizons} horizons, longest: {longest_horizon} pixels")