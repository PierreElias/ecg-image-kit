"""
Test script for ECG Digitizer module.
Tests the digitization pipeline with sample images.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.digitizer import ECGDigitizer
import glob

def test_digitizer():
    """Test the ECG digitizer with sample images."""
    print("=" * 60)
    print("ECG Digitizer Test Suite")
    print("=" * 60)

    # Initialize digitizer
    digitizer = ECGDigitizer()
    print("\n[OK] Digitizer initialized successfully")

    # Find sample images
    sample_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        'sample-data', 'ecg-images'
    )

    if not os.path.exists(sample_dir):
        print(f"[ERROR] Sample directory not found: {sample_dir}")
        return False

    # Get image files
    image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.bmp']
    image_files = []
    for ext in image_extensions:
        image_files.extend(glob.glob(os.path.join(sample_dir, ext)))

    print(f"\n[INFO] Found {len(image_files)} sample images")

    if len(image_files) == 0:
        print("[ERROR] No sample images found")
        return False

    # Test with first 5 images
    test_images = image_files[:5]
    results = []

    for i, image_path in enumerate(test_images, 1):
        filename = os.path.basename(image_path)
        print(f"\n[{i}/{len(test_images)}] Testing: {filename}")
        print("-" * 40)

        try:
            result = digitizer.process(
                image_path,
                request_id=f"test_{i:03d}",
                params={'lead_layout': 'standard', 'grid_color': 'auto'}
            )

            # Check results
            leads_detected = result.get('leads_detected', [])
            grid_info = result.get('grid_info', {})
            signals = result.get('signals', {})

            print(f"  Grid detected: {grid_info.get('detected', False)}")
            print(f"  Pixels per mm: {grid_info.get('pixels_per_mm', 0):.2f}")
            print(f"  Leads detected: {len(leads_detected)}")

            if leads_detected:
                print(f"  Lead names: {', '.join(leads_detected[:6])}")
                if len(leads_detected) > 6:
                    print(f"              ... and {len(leads_detected) - 6} more")

            # Check signal data
            total_samples = sum(len(s) for s in signals.values())
            print(f"  Total samples: {total_samples}")

            # Save visualization
            output_dir = os.path.join(os.path.dirname(__file__), 'output')
            os.makedirs(output_dir, exist_ok=True)

            viz_path = os.path.join(output_dir, f'{filename}_result.png')
            digitizer.save_visualization(result, viz_path)
            print(f"  Visualization saved: {viz_path}")

            # Save CSV
            csv_path = os.path.join(output_dir, f'{filename}_signals.csv')
            digitizer.save_signals_csv(result['signals'], csv_path)
            print(f"  CSV saved: {csv_path}")

            results.append({
                'filename': filename,
                'success': True,
                'leads': len(leads_detected),
                'samples': total_samples
            })
            print(f"  [OK] Success!")

        except Exception as e:
            print(f"  [ERROR] Failed: {str(e)}")
            results.append({
                'filename': filename,
                'success': False,
                'error': str(e)
            })

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)

    successful = sum(1 for r in results if r['success'])
    print(f"\nTotal tests: {len(results)}")
    print(f"Successful: {successful}")
    print(f"Failed: {len(results) - successful}")

    if successful > 0:
        avg_leads = sum(r.get('leads', 0) for r in results if r['success']) / successful
        avg_samples = sum(r.get('samples', 0) for r in results if r['success']) / successful
        print(f"\nAverage leads detected: {avg_leads:.1f}")
        print(f"Average samples per image: {avg_samples:.0f}")

    print("\n" + "=" * 60)

    return successful == len(results)


if __name__ == '__main__':
    success = test_digitizer()
    sys.exit(0 if success else 1)
