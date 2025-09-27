import matplotlib.pyplot as plt
import matplotlib.image as mpimg
import numpy as np

# Load the PNG image
img = mpimg.imread('robot_capture_1758931422012.png')  # Replace with your actual file path

# Convert to grayscale if it's RGB
if img.ndim == 3:
    img = img.mean(axis=2)  # Simple average across RGB channels

# Plot the image with Y-axis and colorbar as Z-axis
plt.figure(figsize=(8, 6))
plt.imshow(img, cmap='gray', aspect='auto', origin='upper')
plt.colorbar(label='Pixel Intensity (Z-axis)')
plt.ylabel('Y-axis (Pixel Row)')
plt.xlabel('X-axis (Pixel Column)')
plt.title('PNG Pixel Intensity Map')
plt.show()
