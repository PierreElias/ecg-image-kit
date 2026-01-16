"""
ECG Digitizer - Core signal extraction module.

This module implements the ECG digitization pipeline:
1. Image preprocessing and enhancement
2. Grid detection using spectral/autocorrelation analysis
3. Signal trace segmentation
4. Lead region detection
5. Signal extraction and digitization
"""

import os
import numpy as np
import cv2
from PIL import Image
from scipy import signal, ndimage
from scipy.fft import fft2, fftshift
from skimage import filters, morphology, measure
from typing import Dict, List, Tuple, Optional, Any
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt


class ECGDigitizer:
    """
    ECG Image Digitizer

    Extracts time-series signal data from ECG images using
    image processing and signal analysis techniques.
    """

    # Standard 12-lead ECG layout configurations
    LEAD_LAYOUTS = {
        'standard': {
            'rows': 4,
            'cols': 3,
            'leads': [
                ['I', 'aVR', 'V1', 'V4'],
                ['II', 'aVL', 'V2', 'V5'],
                ['III', 'aVF', 'V3', 'V6']
            ],
            'rhythm_strip': 'II'
        },
        'cabrera': {
            'rows': 4,
            'cols': 3,
            'leads': [
                ['aVL', 'I', 'V1', 'V4'],
                ['aVR', 'II', 'V2', 'V5'],
                ['aVF', 'III', 'V3', 'V6']
            ],
            'rhythm_strip': 'II'
        }
    }

    # Standard ECG paper parameters
    STANDARD_GRID = {
        'mm_per_small_box': 1.0,
        'small_boxes_per_large': 5,
        'mv_per_10mm': 1.0,  # Vertical: 10mm = 1mV
        'mm_per_second': 25.0,  # Horizontal: 25mm/s standard speed
    }

    def __init__(self):
        """Initialize the ECG Digitizer."""
        self.last_result = None

    def process(self, image_path: str, request_id: str,
                params: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Main processing pipeline for ECG digitization.

        Args:
            image_path: Path to the ECG image file
            request_id: Unique identifier for this request
            params: Optional parameters (lead_layout, grid_color, signal_color)

        Returns:
            Dictionary containing:
                - signals: Dict of lead names to signal arrays
                - metadata: Processing metadata
                - leads_detected: List of detected lead names
                - grid_info: Grid detection results
                - images: Intermediate processing images
        """
        params = params or {}

        # Load and preprocess image
        image = self._load_image(image_path)
        if image is None:
            raise ValueError(f"Failed to load image: {image_path}")

        # Store original for visualization
        original = image.copy()
        height, width = image.shape[:2]

        # Preprocess
        preprocessed = self._preprocess_image(image)

        # Detect grid
        grid_info = self._detect_grid(preprocessed, params.get('grid_color', 'auto'))

        # Segment signal traces
        signal_mask = self._segment_signals(
            preprocessed,
            grid_info,
            params.get('signal_color', 'auto')
        )

        # Detect lead regions
        lead_regions = self._detect_lead_regions(
            signal_mask,
            grid_info,
            params.get('lead_layout', 'standard')
        )

        # Extract signals from each lead
        signals = {}
        leads_detected = []

        for lead_name, region in lead_regions.items():
            try:
                signal_data = self._extract_signal(
                    signal_mask,
                    region,
                    grid_info
                )
                if signal_data is not None and len(signal_data) > 0:
                    signals[lead_name] = signal_data.tolist()
                    leads_detected.append(lead_name)
            except Exception as e:
                print(f"Warning: Failed to extract {lead_name}: {e}")

        # Calculate time axis based on grid
        if grid_info['pixels_per_mm'] > 0:
            sample_rate = grid_info['pixels_per_mm'] * self.STANDARD_GRID['mm_per_second']
        else:
            sample_rate = 500  # Default 500 Hz

        # Create metadata (ensure all values are JSON serializable)
        metadata = {
            'request_id': request_id,
            'image_size': {'width': int(width), 'height': int(height)},
            'sample_rate_hz': float(sample_rate),
            'grid_detected': bool(grid_info['detected']),
            'pixels_per_mm': float(grid_info['pixels_per_mm']),
            'num_leads_detected': int(len(leads_detected)),
            'processing_params': params
        }

        result = {
            'signals': signals,
            'metadata': metadata,
            'leads_detected': leads_detected,
            'grid_info': {
                'detected': bool(grid_info['detected']),
                'pixels_per_mm': float(grid_info['pixels_per_mm']),
                'pixels_per_small_box': float(grid_info.get('pixels_per_small_box', 0)),
                'confidence': float(grid_info.get('confidence', 0))
            },
            'images': {
                'original': original,
                'preprocessed': preprocessed,
                'signal_mask': signal_mask,
                'lead_regions': lead_regions
            }
        }

        self.last_result = result
        return result

    def _load_image(self, path: str) -> Optional[np.ndarray]:
        """Load image from file path."""
        try:
            # Use PIL for better format support
            pil_image = Image.open(path)

            # Convert to RGB if needed
            if pil_image.mode == 'RGBA':
                # Create white background and composite
                background = Image.new('RGB', pil_image.size, (255, 255, 255))
                background.paste(pil_image, mask=pil_image.split()[3])
                pil_image = background
            elif pil_image.mode != 'RGB':
                pil_image = pil_image.convert('RGB')

            # Convert to numpy array (BGR for OpenCV)
            image = np.array(pil_image)
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)

            return image
        except Exception as e:
            print(f"Error loading image: {e}")
            return None

    def _preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """
        Preprocess image for better signal extraction.

        Steps:
        1. Resize if too large
        2. Denoise
        3. Enhance contrast
        """
        # Resize if image is very large (preserve aspect ratio)
        max_dim = 3000
        h, w = image.shape[:2]
        if max(h, w) > max_dim:
            scale = max_dim / max(h, w)
            new_w, new_h = int(w * scale), int(h * scale)
            image = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)

        # Apply mild denoising
        denoised = cv2.fastNlMeansDenoisingColored(image, None, 5, 5, 7, 21)

        # Enhance contrast using CLAHE on L channel
        lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l = clahe.apply(l)
        enhanced = cv2.merge([l, a, b])
        enhanced = cv2.cvtColor(enhanced, cv2.COLOR_LAB2BGR)

        return enhanced

    def _detect_grid(self, image: np.ndarray,
                     grid_color: str = 'auto') -> Dict[str, Any]:
        """
        Detect ECG grid pattern using spectral analysis.

        Uses autocorrelation and FFT to find periodic grid patterns.
        """
        h, w = image.shape[:2]

        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # Detect grid color if auto
        if grid_color == 'auto':
            grid_color = self._detect_grid_color(image)

        # Create grid mask based on color
        grid_mask = self._create_grid_mask(image, grid_color)

        # Use autocorrelation to find grid spacing
        pixels_per_small_box = self._estimate_grid_spacing_autocorr(grid_mask)

        # Validate using FFT
        fft_spacing = self._estimate_grid_spacing_fft(gray)

        # Use the more reliable estimate
        if pixels_per_small_box > 0 and fft_spacing > 0:
            # Average if both are reasonable
            if abs(pixels_per_small_box - fft_spacing) < min(pixels_per_small_box, fft_spacing) * 0.3:
                pixels_per_small_box = (pixels_per_small_box + fft_spacing) / 2
        elif fft_spacing > 0:
            pixels_per_small_box = fft_spacing

        # Convert to pixels per mm (1 small box = 1mm standard)
        pixels_per_mm = pixels_per_small_box if pixels_per_small_box > 0 else 0

        # Calculate confidence
        confidence = 0.8 if pixels_per_small_box > 0 else 0.3

        return {
            'detected': pixels_per_small_box > 0,
            'pixels_per_mm': float(pixels_per_mm),
            'pixels_per_small_box': float(pixels_per_small_box),
            'grid_color': grid_color,
            'grid_mask': grid_mask,
            'confidence': confidence
        }

    def _detect_grid_color(self, image: np.ndarray) -> str:
        """Detect the predominant grid color."""
        # Convert to HSV
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Define color ranges for common ECG paper colors
        color_ranges = {
            'red': ((0, 50, 50), (10, 255, 255)),
            'red2': ((170, 50, 50), (180, 255, 255)),
            'pink': ((140, 20, 100), (170, 100, 255)),
            'brown': ((10, 50, 50), (20, 200, 200)),
            'green': ((35, 50, 50), (85, 255, 255)),
            'blue': ((100, 50, 50), (130, 255, 255)),
        }

        # Count pixels in each color range
        color_counts = {}
        for color, (lower, upper) in color_ranges.items():
            mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
            color_counts[color] = np.sum(mask > 0)

        # Combine red ranges
        color_counts['red'] = color_counts.get('red', 0) + color_counts.get('red2', 0)
        if 'red2' in color_counts:
            del color_counts['red2']

        # Find dominant color (excluding very low counts)
        total_pixels = image.shape[0] * image.shape[1]
        threshold = total_pixels * 0.01  # At least 1% of image

        valid_colors = {k: v for k, v in color_counts.items() if v > threshold}

        if valid_colors:
            return max(valid_colors, key=valid_colors.get)
        return 'red'  # Default to red (most common)

    def _create_grid_mask(self, image: np.ndarray, grid_color: str) -> np.ndarray:
        """Create a binary mask of the grid lines."""
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Extended color ranges
        color_masks = {
            'red': [((0, 30, 50), (15, 255, 255)),
                    ((165, 30, 50), (180, 255, 255))],
            'pink': [((140, 10, 100), (175, 80, 255))],
            'brown': [((5, 30, 50), (25, 200, 200))],
            'green': [((30, 30, 50), (90, 255, 255))],
            'blue': [((90, 30, 50), (135, 255, 255))],
        }

        ranges = color_masks.get(grid_color, color_masks['red'])

        # Combine masks for this color
        mask = np.zeros(image.shape[:2], dtype=np.uint8)
        for lower, upper in ranges:
            color_mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
            mask = cv2.bitwise_or(mask, color_mask)

        # Clean up the mask
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        return mask

    def _estimate_grid_spacing_autocorr(self, grid_mask: np.ndarray) -> float:
        """Estimate grid spacing using autocorrelation."""
        h, w = grid_mask.shape

        # Take horizontal and vertical profiles
        h_profile = np.mean(grid_mask.astype(float), axis=0)
        v_profile = np.mean(grid_mask.astype(float), axis=1)

        # Compute autocorrelation
        h_corr = np.correlate(h_profile - np.mean(h_profile),
                              h_profile - np.mean(h_profile), mode='full')
        v_corr = np.correlate(v_profile - np.mean(v_profile),
                              v_profile - np.mean(v_profile), mode='full')

        h_corr = h_corr[len(h_corr)//2:]
        v_corr = v_corr[len(v_corr)//2:]

        # Normalize
        if h_corr[0] > 0:
            h_corr = h_corr / h_corr[0]
        if v_corr[0] > 0:
            v_corr = v_corr / v_corr[0]

        # Find first significant peak (grid spacing)
        h_spacing = self._find_first_peak(h_corr, min_distance=5)
        v_spacing = self._find_first_peak(v_corr, min_distance=5)

        # Average horizontal and vertical (should be similar for square grid)
        if h_spacing > 0 and v_spacing > 0:
            return (h_spacing + v_spacing) / 2
        elif h_spacing > 0:
            return h_spacing
        elif v_spacing > 0:
            return v_spacing
        return 0

    def _find_first_peak(self, signal_data: np.ndarray,
                         min_distance: int = 5) -> float:
        """Find the first significant peak in autocorrelation signal."""
        # Skip the zero-lag peak
        signal_data = signal_data[min_distance:]

        if len(signal_data) < min_distance:
            return 0

        # Find peaks
        peaks, properties = signal.find_peaks(
            signal_data,
            height=0.1,  # Minimum correlation of 0.1
            distance=min_distance,
            prominence=0.05
        )

        if len(peaks) > 0:
            return peaks[0] + min_distance

        return 0

    def _estimate_grid_spacing_fft(self, gray: np.ndarray) -> float:
        """Estimate grid spacing using FFT."""
        h, w = gray.shape

        # Use central region for FFT
        margin = 50
        if h > 2 * margin and w > 2 * margin:
            roi = gray[margin:-margin, margin:-margin]
        else:
            roi = gray

        # Compute 2D FFT
        f_transform = fft2(roi.astype(float))
        f_shift = fftshift(f_transform)
        magnitude = np.abs(f_shift)

        # Take log for better visualization
        magnitude = np.log1p(magnitude)

        # Find dominant frequency (excluding DC)
        center_h, center_w = magnitude.shape[0] // 2, magnitude.shape[1] // 2

        # Search for peaks in radial average
        max_radius = min(center_h, center_w) - 10

        # Create radial profile
        y, x = np.ogrid[:magnitude.shape[0], :magnitude.shape[1]]
        r = np.sqrt((x - center_w)**2 + (y - center_h)**2).astype(int)

        radial_mean = ndimage.mean(magnitude, r, index=np.arange(1, max_radius))

        # Find peaks in radial profile
        if len(radial_mean) > 10:
            peaks, _ = signal.find_peaks(radial_mean, height=np.mean(radial_mean),
                                          distance=5)
            if len(peaks) > 0:
                # Convert frequency to spacing
                dominant_freq = peaks[0]
                if dominant_freq > 0:
                    spacing = roi.shape[0] / dominant_freq
                    if 3 < spacing < 100:  # Reasonable range for grid
                        return spacing

        return 0

    def _segment_signals(self, image: np.ndarray, grid_info: Dict,
                         signal_color: str = 'auto') -> np.ndarray:
        """
        Segment ECG signal traces from the image.

        The signal is typically black or dark colored on the grid paper.
        """
        # Convert to different color spaces
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        # Method 1: Dark pixel detection (most ECG signals are black/dark)
        # Threshold for dark pixels
        _, dark_mask = cv2.threshold(gray, 80, 255, cv2.THRESH_BINARY_INV)

        # Method 2: Low saturation + low value (black ink)
        low_sat_mask = cv2.inRange(hsv, (0, 0, 0), (180, 100, 100))

        # Method 3: Adaptive thresholding
        adaptive_mask = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV, 11, 2
        )

        # Combine methods
        combined = cv2.bitwise_or(dark_mask, low_sat_mask)
        combined = cv2.bitwise_and(combined, adaptive_mask)

        # Remove grid lines from the signal mask
        if grid_info.get('grid_mask') is not None:
            grid_mask = grid_info['grid_mask']
            # Dilate grid mask slightly to ensure complete removal
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            dilated_grid = cv2.dilate(grid_mask, kernel, iterations=1)
            combined = cv2.bitwise_and(combined, cv2.bitwise_not(dilated_grid))

        # Morphological operations to clean up
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
        combined = cv2.morphologyEx(combined, cv2.MORPH_OPEN, kernel)
        combined = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, kernel)

        # Remove small noise
        combined = self._remove_small_components(combined, min_size=50)

        return combined

    def _remove_small_components(self, mask: np.ndarray,
                                  min_size: int = 50) -> np.ndarray:
        """Remove small connected components from mask."""
        # Find connected components
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
            mask, connectivity=8
        )

        # Create output mask
        output = np.zeros_like(mask)

        for i in range(1, num_labels):  # Skip background
            if stats[i, cv2.CC_STAT_AREA] >= min_size:
                output[labels == i] = 255

        return output

    def _detect_lead_regions(self, signal_mask: np.ndarray, grid_info: Dict,
                             layout: str = 'standard') -> Dict[str, Dict]:
        """
        Detect regions containing individual ECG leads.

        Uses horizontal profile analysis to find lead rows,
        then divides into columns based on layout.
        """
        h, w = signal_mask.shape

        # Get layout configuration
        layout_config = self.LEAD_LAYOUTS.get(layout, self.LEAD_LAYOUTS['standard'])

        # Find horizontal bands with signal content
        h_profile = np.sum(signal_mask > 0, axis=1).astype(float)

        # Smooth the profile
        if len(h_profile) > 20:
            h_profile = ndimage.gaussian_filter1d(h_profile, sigma=5)

        # Find regions with signal (above threshold)
        threshold = np.max(h_profile) * 0.1
        signal_rows = h_profile > threshold

        # Find contiguous regions
        regions = []
        in_region = False
        start = 0

        for i in range(len(signal_rows)):
            if signal_rows[i] and not in_region:
                in_region = True
                start = i
            elif not signal_rows[i] and in_region:
                in_region = False
                if i - start > h * 0.03:  # Minimum height
                    regions.append((start, i))

        if in_region and len(signal_rows) - start > h * 0.03:
            regions.append((start, len(signal_rows)))

        # If we couldn't detect regions well, use equal division
        expected_rows = layout_config['rows']
        if len(regions) < expected_rows:
            # Divide image into equal horizontal bands
            row_height = h // expected_rows
            regions = [(i * row_height, (i + 1) * row_height)
                       for i in range(expected_rows)]

        # Assign lead names to regions
        lead_regions = {}
        lead_names = ['I', 'II', 'III', 'aVR', 'aVL', 'aVF',
                      'V1', 'V2', 'V3', 'V4', 'V5', 'V6']

        # Standard layout: 4 rows of 3 columns (3 leads per column stacked)
        # Or: 3 rows showing I/II/III, aVR/aVL/aVF, V1-V6
        cols = layout_config['cols']

        for idx, (row_start, row_end) in enumerate(regions[:len(lead_names)]):
            if idx < len(lead_names):
                lead_name = lead_names[idx]

                # Determine column position based on lead type
                if lead_name in ['I', 'II', 'III']:
                    col_idx = 0
                    row_idx = ['I', 'II', 'III'].index(lead_name)
                elif lead_name in ['aVR', 'aVL', 'aVF']:
                    col_idx = 1
                    row_idx = ['aVR', 'aVL', 'aVF'].index(lead_name)
                else:  # V1-V6
                    v_idx = int(lead_name[1]) - 1
                    col_idx = 2 + v_idx // 3
                    row_idx = v_idx % 3

                # Calculate actual region based on grid layout
                col_width = w // 4  # 4 columns typically
                x_start = col_idx * col_width
                x_end = (col_idx + 1) * col_width

                lead_regions[lead_name] = {
                    'y_start': row_start,
                    'y_end': row_end,
                    'x_start': x_start,
                    'x_end': x_end
                }

        # If few regions detected, try simpler approach
        if len(lead_regions) < 6:
            lead_regions = self._simple_lead_detection(signal_mask, lead_names)

        return lead_regions

    def _simple_lead_detection(self, signal_mask: np.ndarray,
                               lead_names: List[str]) -> Dict[str, Dict]:
        """Simple lead detection by dividing image into grid."""
        h, w = signal_mask.shape

        # Assume 3x4 or 4x3 grid
        n_rows = 3
        n_cols = 4
        row_height = h // n_rows
        col_width = w // n_cols

        lead_regions = {}

        for idx, name in enumerate(lead_names[:12]):
            row = idx // n_cols
            col = idx % n_cols

            lead_regions[name] = {
                'y_start': row * row_height,
                'y_end': (row + 1) * row_height,
                'x_start': col * col_width,
                'x_end': (col + 1) * col_width
            }

        return lead_regions

    def _extract_signal(self, signal_mask: np.ndarray, region: Dict,
                        grid_info: Dict) -> Optional[np.ndarray]:
        """
        Extract the ECG signal from a lead region.

        Traces the signal path and converts to voltage values.
        """
        # Extract region of interest
        y1, y2 = region['y_start'], region['y_end']
        x1, x2 = region['x_start'], region['x_end']

        roi = signal_mask[y1:y2, x1:x2]

        if roi.size == 0:
            return None

        h, w = roi.shape

        # For each column, find the center of mass of signal pixels
        signal_values = []

        for col in range(w):
            column = roi[:, col]
            signal_pixels = np.where(column > 0)[0]

            if len(signal_pixels) > 0:
                # Use center of mass for sub-pixel accuracy
                center = np.mean(signal_pixels)
                # Convert to voltage (invert because y increases downward)
                # Normalize to [-1, 1] range relative to center of region
                value = (h/2 - center) / (h/2)
                signal_values.append(value)
            else:
                # No signal detected, use NaN or interpolate
                if len(signal_values) > 0:
                    signal_values.append(signal_values[-1])
                else:
                    signal_values.append(0.0)

        signal_array = np.array(signal_values, dtype=np.float32)

        # Convert to millivolts based on grid calibration
        if grid_info['pixels_per_mm'] > 0:
            # Standard: 10mm = 1mV, so 1mm = 0.1mV
            mm_per_pixel = 1.0 / grid_info['pixels_per_mm']
            # The signal values are normalized [-1, 1] relative to region height
            # Convert based on region height in mm
            region_height_mm = h * mm_per_pixel
            mv_per_unit = region_height_mm / 10.0  # 10mm = 1mV
            signal_array = signal_array * mv_per_unit
        else:
            # Use arbitrary units
            signal_array = signal_array * 2.0  # Scale to approximate mV range

        # Light smoothing to reduce noise
        if len(signal_array) > 5:
            signal_array = ndimage.gaussian_filter1d(signal_array, sigma=1)

        return signal_array

    def save_signals_csv(self, signals: Dict[str, List[float]], path: str):
        """Save extracted signals to CSV file."""
        if not signals:
            return

        # Find maximum length
        max_len = max(len(s) for s in signals.values())

        # Pad shorter signals with NaN
        padded = {}
        for name, data in signals.items():
            padded[name] = data + [float('nan')] * (max_len - len(data))

        # Write CSV
        with open(path, 'w') as f:
            # Header
            f.write('sample,' + ','.join(signals.keys()) + '\n')

            # Data
            for i in range(max_len):
                row = [str(i)]
                for name in signals.keys():
                    val = padded[name][i]
                    row.append(f'{val:.6f}' if not np.isnan(val) else '')
                f.write(','.join(row) + '\n')

    def save_visualization(self, result: Dict, path: str):
        """Generate and save visualization of the digitization results."""
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))

        # Original image
        original = result['images']['original']
        if original is not None:
            axes[0, 0].imshow(cv2.cvtColor(original, cv2.COLOR_BGR2RGB))
            axes[0, 0].set_title('Original ECG Image')
            axes[0, 0].axis('off')

        # Signal mask
        signal_mask = result['images']['signal_mask']
        if signal_mask is not None:
            axes[0, 1].imshow(signal_mask, cmap='gray')
            axes[0, 1].set_title('Detected Signal Traces')
            axes[0, 1].axis('off')

        # Lead regions overlay
        if original is not None and result['images']['lead_regions']:
            overlay = cv2.cvtColor(original.copy(), cv2.COLOR_BGR2RGB)
            colors = plt.cm.Set3(np.linspace(0, 1, 12))

            for idx, (name, region) in enumerate(result['images']['lead_regions'].items()):
                color = tuple(int(c * 255) for c in colors[idx % 12][:3])
                cv2.rectangle(
                    overlay,
                    (region['x_start'], region['y_start']),
                    (region['x_end'], region['y_end']),
                    color, 2
                )
                cv2.putText(
                    overlay, name,
                    (region['x_start'] + 5, region['y_start'] + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2
                )

            axes[1, 0].imshow(overlay)
            axes[1, 0].set_title('Detected Lead Regions')
            axes[1, 0].axis('off')

        # Extracted signals
        signals = result['signals']
        if signals:
            ax_signals = axes[1, 1]

            # Plot up to 12 leads
            lead_order = ['I', 'II', 'III', 'aVR', 'aVL', 'aVF',
                          'V1', 'V2', 'V3', 'V4', 'V5', 'V6']

            available_leads = [l for l in lead_order if l in signals]
            n_leads = len(available_leads)

            if n_leads > 0:
                offset = 0
                for i, lead in enumerate(available_leads):
                    data = np.array(signals[lead])
                    # Offset each lead for visibility
                    ax_signals.plot(data + offset, label=lead, linewidth=0.8)
                    offset -= np.nanmax(np.abs(data)) * 1.5 + 0.5

                ax_signals.set_xlabel('Samples')
                ax_signals.set_ylabel('Amplitude (offset for visibility)')
                ax_signals.set_title(f'Extracted Signals ({n_leads} leads)')
                ax_signals.legend(loc='upper right', fontsize=8, ncol=2)
                ax_signals.grid(True, alpha=0.3)
        else:
            axes[1, 1].text(0.5, 0.5, 'No signals extracted',
                           ha='center', va='center', fontsize=14)
            axes[1, 1].axis('off')

        plt.tight_layout()
        plt.savefig(path, dpi=150, bbox_inches='tight')
        plt.close()
