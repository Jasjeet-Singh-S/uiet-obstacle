import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
from sklearn.cluster import DBSCAN
import argparse
import os

class HorizonAnalyzer:
    def __init__(self):
        self.image = None
        self.gray = None
        self.edges = None
        self.horizon_lines = []
        self.horizon_segments = []
        
    def load_image(self, image_path):
        """Load and preprocess the image"""
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found: {image_path}")
            
        self.image = cv2.imread(image_path)
        if self.image is None:
            raise ValueError("Could not load image. Check if the file is a valid image.")
            
        self.image = cv2.cvtColor(self.image, cv2.COLOR_BGR2RGB)
        self.gray = cv2.cvtColor(self.image, cv2.COLOR_RGB2GRAY)
        print(f"Image loaded: {self.image.shape}")
        
    def detect_sky_regions(self):
        """Detect potential sky regions using color and brightness analysis"""
        height, width = self.image.shape[:2]
        
        # Convert to HSV for better color analysis
        hsv = cv2.cvtColor(self.image, cv2.COLOR_RGB2HSV)
        
        # Sky is typically in the upper portion and has specific characteristics
        upper_half = self.gray[:height//2, :]
        
        # Find relatively uniform, bright regions that could be sky
        # Apply strong blur to identify large uniform regions
        blurred = cv2.GaussianBlur(upper_half, (21, 21), 0)
        
        # Threshold to find bright regions
        bright_threshold = np.percentile(blurred, 70)
        sky_mask = blurred > bright_threshold
        
        return sky_mask, upper_half
    
    def detect_clear_horizons(self):
        """Detect clear, unobstructed horizons by analyzing sky-ground transitions"""
        height, width = self.image.shape[:2]
        
        # Get potential sky regions
        sky_mask, upper_region = self.detect_sky_regions()
        
        # Scan horizontally to find continuous sky-ground boundaries
        horizon_candidates = []
        
        # Focus on the middle portion of the image where horizons are likely
        start_y = int(height * 0.25)
        end_y = int(height * 0.75)
        
        for y in range(start_y, end_y, 5):  # Sample every 5 pixels
            continuous_segments = []
            current_segment_start = None
            current_segment_length = 0
            
            for x in range(0, width):
                # Check if this point represents a clear horizon
                if self.is_clear_horizon_point(x, y):
                    if current_segment_start is None:
                        current_segment_start = x
                        current_segment_length = 1
                    else:
                        current_segment_length += 1
                else:
                    # End current segment if it exists and is long enough
                    if current_segment_start is not None and current_segment_length > 50:
                        continuous_segments.append({
                            'x_start': current_segment_start,
                            'x_end': current_segment_start + current_segment_length,
                            'y_pos': y,
                            'length': current_segment_length
                        })
                    current_segment_start = None
                    current_segment_length = 0
            
            # Don't forget the last segment
            if current_segment_start is not None and current_segment_length > 50:
                continuous_segments.append({
                    'x_start': current_segment_start,
                    'x_end': current_segment_start + current_segment_length,
                    'y_pos': y,
                    'length': current_segment_length
                })
            
            # Add significant segments
            for segment in continuous_segments:
                if segment['length'] > width * 0.1:  # At least 10% of image width
                    horizon_candidates.append(segment)
        
        return horizon_candidates
    
    def is_clear_horizon_point(self, x, y, check_radius=15):
        """Check if a specific point represents a clear horizon boundary"""
        height, width = self.image.shape[:2]
        
        # Ensure we have enough space above and below
        if y < check_radius or y >= height - check_radius or x < 5 or x >= width - 5:
            return False
        
        # Get regions above and below this point
        above_region = self.gray[y-check_radius:y, x-5:x+5]
        below_region = self.gray[y:y+check_radius, x-5:x+5]
        
        if above_region.size == 0 or below_region.size == 0:
            return False
        
        above_mean = np.mean(above_region)
        below_mean = np.mean(below_region)
        above_std = np.std(above_region)
        below_std = np.std(below_region)
        
        # Check for clear sky-ground characteristics
        brightness_diff = above_mean - below_mean
        
        # Sky should be brighter and more uniform
        if brightness_diff > 10 and above_std < below_std * 1.5:
            return True
            
        # Alternative: check for significant contrast
        if abs(brightness_diff) > 20:
            return True
            
        return False
    
    def merge_nearby_horizons(self, candidates, y_threshold=30, x_gap_threshold=100):
        """Merge horizon segments that are close together"""
        if not candidates:
            return []
        
        # Sort by y position
        candidates.sort(key=lambda x: x['y_pos'])
        
        # Group by similar y positions
        groups = []
        current_group = [candidates[0]]
        
        for candidate in candidates[1:]:
            # Check if this candidate is close enough to the current group
            group_y_avg = np.mean([c['y_pos'] for c in current_group])
            
            if abs(candidate['y_pos'] - group_y_avg) <= y_threshold:
                current_group.append(candidate)
            else:
                groups.append(current_group)
                current_group = [candidate]
        
        groups.append(current_group)
        
        # For each group, merge segments that are close horizontally
        merged_horizons = []
        
        for group in groups:
            # Sort by x position
            group.sort(key=lambda x: x['x_start'])
            
            merged_segments = []
            current_merged = group[0].copy()
            
            for segment in group[1:]:
                # Check if segments are close enough horizontally
                gap = segment['x_start'] - current_merged['x_end']
                
                if gap <= x_gap_threshold:
                    # Merge segments
                    current_merged['x_end'] = max(current_merged['x_end'], segment['x_end'])
                    current_merged['length'] = current_merged['x_end'] - current_merged['x_start']
                    current_merged['y_pos'] = (current_merged['y_pos'] + segment['y_pos']) / 2
                else:
                    # Save current merged segment and start new one
                    merged_segments.append(current_merged)
                    current_merged = segment.copy()
            
            merged_segments.append(current_merged)
            
            # Only keep substantial segments
            for segment in merged_segments:
                if segment['length'] > self.image.shape[1] * 0.08:  # At least 8% of width
                    merged_horizons.append(segment)
        
        return merged_horizons
    
    def filter_best_horizons(self, horizons, max_horizons=3):
        """Select the best horizon candidates"""
        if not horizons:
            return []
        
        # Score each horizon based on length and position
        scored_horizons = []
        
        height, width = self.image.shape[:2]
        
        for horizon in horizons:
            # Length score (longer is better)
            length_score = horizon['length'] / width
            
            # Position score (middle of image is preferred)
            y_center = height / 2
            position_score = 1 - abs(horizon['y_pos'] - y_center) / (height / 2)
            
            # Continuity score (check how continuous the horizon actually is)
            continuity_score = self.calculate_continuity_score(horizon)
            
            total_score = length_score * 0.4 + position_score * 0.3 + continuity_score * 0.3
            
            scored_horizons.append((horizon, total_score))
        
        # Sort by score and take the best ones
        scored_horizons.sort(key=lambda x: x[1], reverse=True)
        
        # Filter out horizons that are too similar
        final_horizons = []
        for horizon, score in scored_horizons:
            is_duplicate = False
            for existing in final_horizons:
                y_diff = abs(horizon['y_pos'] - existing['y_pos'])
                x_overlap = min(horizon['x_end'], existing['x_end']) - max(horizon['x_start'], existing['x_start'])
                x_overlap_ratio = x_overlap / min(horizon['length'], existing['length']) if min(horizon['length'], existing['length']) > 0 else 0
                
                if y_diff < 40 and x_overlap_ratio > 0.5:
                    is_duplicate = True
                    break
            
            if not is_duplicate:
                final_horizons.append(horizon)
                
            if len(final_horizons) >= max_horizons:
                break
        
        return final_horizons
    
    def calculate_continuity_score(self, horizon):
        """Calculate how continuous a horizon line is"""
        y = int(horizon['y_pos'])
        x_start = int(horizon['x_start'])
        x_end = int(horizon['x_end'])
        
        # Sample points along the horizon and check continuity
        sample_points = 10
        valid_points = 0
        
        for i in range(sample_points):
            x = int(x_start + (x_end - x_start) * i / (sample_points - 1))
            if self.is_clear_horizon_point(x, y, check_radius=10):
                valid_points += 1
        
        return valid_points / sample_points
    
    def analyze_image(self, image_path):
        """Main function to analyze the image and detect clear horizons"""
        try:
            # Load image
            self.load_image(image_path)
            
            # Detect clear horizon candidates
            print("Scanning for clear horizon boundaries...")
            horizon_candidates = self.detect_clear_horizons()
            print(f"Found {len(horizon_candidates)} initial horizon candidates")
            
            if not horizon_candidates:
                return 0, 0
            
            # Merge nearby horizons
            merged_horizons = self.merge_nearby_horizons(horizon_candidates)
            print(f"Merged into {len(merged_horizons)} distinct horizons")
            
            # Filter to get the best horizons
            best_horizons = self.filter_best_horizons(merged_horizons, max_horizons=2)
            self.horizon_segments = best_horizons
            print(f"Selected {len(best_horizons)} best horizons")
            
            # Calculate results
            num_horizons = len(best_horizons)
            longest_horizon = max([h['length'] for h in best_horizons]) if best_horizons else 0
            
            return num_horizons, longest_horizon
            
        except Exception as e:
            print(f"Error analyzing image: {str(e)}")
            return 0, 0
    
    def visualize_results(self, save_path=None):
        """Visualize the detected horizons on the image"""
        if self.image is None:
            print("No image loaded")
            return
            
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        
        # Original image
        axes[0, 0].imshow(self.image)
        axes[0, 0].set_title('Original Image', fontsize=14)
        axes[0, 0].axis('off')
        
        # Sky detection visualization
        sky_mask, upper_region = self.detect_sky_regions()
        axes[0, 1].imshow(sky_mask, cmap='gray')
        axes[0, 1].set_title('Sky Region Detection', fontsize=14)
        axes[0, 1].axis('off')
        
        # Image with detected horizons
        result_image = self.image.copy()
        colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255)]
        
        for i, horizon in enumerate(self.horizon_segments):
            y = int(horizon['y_pos'])
            x_start = int(horizon['x_start'])
            x_end = int(horizon['x_end'])
            color = colors[i % len(colors)]
            
            # Draw the horizon line with thick line
            cv2.line(result_image, (x_start, y), (x_end, y), color, 6)
            
            # Add endpoints
            cv2.circle(result_image, (x_start, y), 10, color, -1)
            cv2.circle(result_image, (x_end, y), 10, color, -1)
            
            # Add label with background
            label = f'Clear Horizon {i+1}: {horizon["length"]:.0f}px'
            (text_width, text_height), baseline = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
            
            # Draw background rectangle for text
            cv2.rectangle(result_image, (x_start, y-text_height-20), 
                         (x_start + text_width + 15, y-5), (0, 0, 0), -1)
            
            # Draw text
            cv2.putText(result_image, label, (x_start + 8, y-12), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        
        axes[1, 0].imshow(result_image)
        axes[1, 0].set_title(f'Clear Horizons Detected: {len(self.horizon_segments)}', 
                            fontsize=14, fontweight='bold', color='darkblue')
        axes[1, 0].axis('off')
        
        # Statistics
        if self.horizon_segments:
            lengths = [h['length'] for h in self.horizon_segments]
            y_positions = [h['y_pos'] for h in self.horizon_segments]
            
            bars = axes[1, 1].bar(range(1, len(lengths)+1), lengths, 
                                 color=['darkred', 'darkgreen', 'darkblue'][:len(lengths)])
            axes[1, 1].set_title('Clear Horizon Lengths', fontsize=14)
            axes[1, 1].set_xlabel('Horizon Number', fontsize=12)
            axes[1, 1].set_ylabel('Length (pixels)', fontsize=12)
            
            # Add value labels on bars
            for i, (bar, length) in enumerate(zip(bars, lengths)):
                axes[1, 1].text(bar.get_x() + bar.get_width()/2, 
                               bar.get_height() + max(lengths)*0.02, 
                               f'{length:.0f}px', ha='center', va='bottom', 
                               fontweight='bold', fontsize=11)
                
            # Add y-position info
            for i, y_pos in enumerate(y_positions):
                axes[1, 1].text(i + 1, max(lengths) * 0.1, 
                               f'Y: {y_pos:.0f}', ha='center', va='bottom',
                               fontsize=10, style='italic')
                
            axes[1, 1].set_ylim(0, max(lengths) * 1.15)
            axes[1, 1].grid(axis='y', alpha=0.3)
        else:
            axes[1, 1].text(0.5, 0.5, 'No Clear Horizons Detected', 
                           horizontalalignment='center', verticalalignment='center',
                           fontsize=16, color='red', fontweight='bold')
            axes[1, 1].set_title('No Results', fontsize=14)
            axes[1, 1].set_xlim(0, 1)
            axes[1, 1].set_ylim(0, 1)
        
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"Visualization saved to: {save_path}")
        
        plt.show()

def detect_horizon_segments(image_path, verbose=True, visualize=False, save_path=None):
    """
    Detect horizon segments in an image - function for importing and using in other scripts.
    
    Args:
        image_path (str): Path to the input image
        verbose (bool): Whether to print analysis details (default: True)
        visualize (bool): Whether to show visualization (default: False) 
        save_path (str): Path to save visualization (default: None)
    
    Returns:
        dict: Analysis results containing:
            - num_horizons: Number of clear horizons detected
            - longest_horizon: Length of longest horizon in pixels
            - total_horizon_length: Sum of all horizon lengths
            - horizon_segments: List of detailed segment information
            - image_size: Dictionary with width and height
            - coverage_percentage: Total horizon coverage as % of image width
    """
    try:
        # Create analyzer
        analyzer = HorizonAnalyzer()
        
        if verbose:
            print(f"Analyzing clear horizons in: {image_path}")
            print("-" * 60)
        
        # Analyze the image
        num_horizons, longest_horizon = analyzer.analyze_image(image_path)
        
        # Calculate total horizon length
        total_horizon_length = sum([h['length'] for h in analyzer.horizon_segments]) if analyzer.horizon_segments else 0
        
        # Get image dimensions
        image_width = analyzer.image.shape[1] if analyzer.image is not None else 0
        image_height = analyzer.image.shape[0] if analyzer.image is not None else 0
        
        # Calculate coverage percentage
        coverage_percentage = (total_horizon_length / image_width * 100) if image_width > 0 else 0
        
        # Prepare detailed segment information
        segments = []
        for i, horizon in enumerate(analyzer.horizon_segments):
            segments.append({
                'start_x': int(horizon['x_start']),
                'end_x': int(horizon['x_end']), 
                'y_position': int(horizon['y_pos']),
                'length': int(horizon['length']),
                'coverage_percent': (horizon['length'] / image_width * 100) if image_width > 0 else 0
            })
        
        # Print results if verbose
        if verbose:
            print("\n" + "="*70)
            print("CLEAR HORIZON ANALYSIS RESULTS")
            print("="*70)
            print(f"Number of clear horizons detected: {num_horizons}")
            print(f"Total horizon length: {total_horizon_length:.0f} pixels")
            print(f"Coverage: {coverage_percentage:.1f}% of image width")
            
            if num_horizons > 0:
                print(f"Length of longest clear horizon: {longest_horizon:.2f} pixels")
                print(f"\nDetailed clear horizon information:")
                for i, segment in enumerate(segments):
                    print(f"  Clear Horizon {i+1}:")
                    print(f"    Length: {segment['length']} pixels")
                    print(f"    Y-position: {segment['y_position']}")
                    print(f"    X-range: {segment['start_x']} to {segment['end_x']}")
                    print(f"    Coverage: {segment['coverage_percent']:.1f}% of image width")
            else:
                print("No clear horizons detected in this image.")
        
        # Show visualization if requested
        if visualize or save_path:
            analyzer.visualize_results(save_path)
        
        # Return structured results
        return {
            'num_horizons': num_horizons,
            'longest_horizon': longest_horizon,
            'total_horizon_length': total_horizon_length,
            'horizon_segments': segments,
            'image_size': {'width': image_width, 'height': image_height},
            'coverage_percentage': coverage_percentage
        }
        
    except Exception as e:
        if verbose:
            print(f"Error analyzing image: {str(e)}")
        return {
            'error': str(e),
            'num_horizons': 0,
            'total_horizon_length': 0,
            'horizon_segments': [],
            'image_size': {'width': 0, 'height': 0},
            'coverage_percentage': 0
        }

def analyze_horizon(image_path, visualize=False, save_path=None):
    """
    Analyze horizon in image - function version for importing
    
    Args:
        image_path (str): Path to the input image
        visualize (bool): Show visualization of results (default: False)
        save_path (str): Save visualization to specified path (default: None)
    
    Returns:
        tuple: (num_horizons, longest_horizon, analyzer) - same as original logic
    """
    # Create analyzer
    analyzer = HorizonAnalyzer()
    
    # Analyze the image - exact same logic as main()
    print(f"Analyzing clear horizons in: {image_path}")
    print("-" * 60)
    num_horizons, longest_horizon = analyzer.analyze_image(image_path)
    
    # Print results - exact same as main()
    print("\n" + "="*70)
    print("CLEAR HORIZON ANALYSIS RESULTS")
    print("="*70)
    print(f"Number of clear horizons detected: {num_horizons}")
    
    if num_horizons > 0:
        print(f"Length of longest clear horizon: {longest_horizon:.2f} pixels")
        
        print(f"\nDetailed clear horizon information:")
        for i, horizon in enumerate(analyzer.horizon_segments):
            print(f"  Clear Horizon {i+1}:")
            print(f"    Length: {horizon['length']:.2f} pixels")
            print(f"    Y-position: {horizon['y_pos']:.1f}")
            print(f"    X-range: {horizon['x_start']:.0f} to {horizon['x_end']:.0f}")
            
            # Calculate horizon as percentage of image width
            width_percentage = (horizon['length'] / analyzer.image.shape[1]) * 100
            print(f"    Coverage: {width_percentage:.1f}% of image width")
    else:
        print("No clear horizons detected in this image.")
        print("This means there are no unobstructed sky-ground boundaries.")
    
    # Show visualization if requested - exact same as main()
    if visualize or save_path:
        analyzer.visualize_results(save_path)
    
    return num_horizons, longest_horizon, analyzer

def main():
    parser = argparse.ArgumentParser(description='Detect clear, unobstructed horizons in an image')
    parser.add_argument('image_path', help='Path to the input image')
    parser.add_argument('--visualize', '-v', action='store_true', 
                       help='Show visualization of results')
    parser.add_argument('--save', '-s', type=str, 
                       help='Save visualization to specified path')
    
    args = parser.parse_args()
    
    # Use the new function - keeps exact same functionality
    num_horizons, longest_horizon, analyzer = analyze_horizon(
        args.image_path, 
        args.visualize, 
        args.save
    )

if __name__ == "__main__":
    # Example usage if run directly
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python3 main.py <image_path> [--visualize] [--save output_path]")
        print("\nExample:")
        print("python3 main.py test.png --visualize")
        print("python3 main.py test.png --save results.png")
    else:
        main()