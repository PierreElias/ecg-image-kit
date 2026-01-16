# ECG Digitizer Web Application

A web-based tool for converting ECG (electrocardiogram) images into digital time-series data.

## Features

- **Image Upload**: Drag-and-drop or click to upload ECG images (PNG, JPG, JPEG, BMP, TIFF)
- **Automatic Grid Detection**: Spectral and autocorrelation-based grid analysis
- **Signal Extraction**: Extracts all 12 standard ECG leads (I, II, III, aVR, aVL, aVF, V1-V6)
- **Multiple Export Formats**: Download as CSV or visualization PNG
- **Interactive Charts**: View extracted signals with Chart.js
- **Sample Images**: Test with included sample ECG images

## Architecture

```
webapp/
├── app.py                 # Flask application entry point
├── api/
│   ├── __init__.py
│   ├── digitizer.py       # Core ECG digitization module
│   └── utils.py           # Utility functions
├── templates/
│   └── index.html         # Main web interface
├── static/
│   ├── css/style.css      # Styles
│   └── js/app.js          # Frontend JavaScript
├── tests/
│   └── test_digitizer.py  # Test suite
├── uploads/               # Temporary upload storage
├── outputs/               # Generated outputs
└── requirements.txt       # Python dependencies
```

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Run the application:
```bash
python app.py
```

3. Open http://localhost:5000 in your browser

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main web interface |
| `/api/health` | GET | Health check |
| `/api/digitize` | POST | Process uploaded ECG image |
| `/api/digitize-sample` | POST | Process a sample image |
| `/api/sample-images` | GET | List available sample images |
| `/api/output/<id>/<file>` | GET | Download generated files |

## Processing Pipeline

1. **Image Loading**: Supports multiple formats with alpha channel handling
2. **Preprocessing**: Denoising and contrast enhancement (CLAHE)
3. **Grid Detection**: 
   - Color-based grid mask creation
   - Autocorrelation for spacing estimation
   - FFT validation
4. **Signal Segmentation**: 
   - Dark pixel detection
   - Adaptive thresholding
   - Grid line removal
5. **Lead Detection**: Region-based lead identification
6. **Signal Extraction**: Column-wise center-of-mass tracing

## Technologies

- **Backend**: Flask, OpenCV, scikit-image, NumPy, SciPy
- **Frontend**: HTML5, CSS3, JavaScript, Chart.js
- **Visualization**: Matplotlib

## Based On

- [Open-ECG-Digitizer](https://github.com/Ahus-AIM/Open-ECG-Digitizer)
- [ECG-Image-Kit](https://github.com/alphanumericslab/ecg-image-kit)

## License

Part of ECG-Image-Kit project.
