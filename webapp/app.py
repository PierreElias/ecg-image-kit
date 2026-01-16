"""
ECG Digitizer Web Application

A Flask-based web app for digitizing ECG images into time-series data.
Based on the Open-ECG-Digitizer architecture.
"""

import os
import uuid
import json
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

from api.digitizer import ECGDigitizer
from api.utils import allowed_file, cleanup_old_files

app = Flask(__name__)
CORS(app)

# Configuration
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max upload
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
app.config['OUTPUT_FOLDER'] = os.path.join(os.path.dirname(__file__), 'outputs')
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'bmp', 'tiff', 'gif'}

# Ensure folders exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

# Initialize digitizer
digitizer = ECGDigitizer()


@app.route('/')
def index():
    """Serve the main web interface."""
    return render_template('index.html')


@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
        'version': '1.0.0'
    })


@app.route('/api/digitize', methods=['POST'])
def digitize_ecg():
    """
    Digitize an uploaded ECG image.

    Accepts: multipart/form-data with 'image' file
    Returns: JSON with extracted signal data and visualization
    """
    # Validate request
    if 'image' not in request.files:
        return jsonify({'error': 'No image file provided'}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    if not allowed_file(file.filename, app.config['ALLOWED_EXTENSIONS']):
        return jsonify({
            'error': f'Invalid file type. Allowed: {", ".join(app.config["ALLOWED_EXTENSIONS"])}'
        }), 400

    # Generate unique ID for this request
    request_id = str(uuid.uuid4())[:8]

    # Save uploaded file
    filename = secure_filename(file.filename)
    base_name = os.path.splitext(filename)[0]
    ext = os.path.splitext(filename)[1]
    saved_filename = f"{base_name}_{request_id}{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    file.save(filepath)

    try:
        # Get optional parameters
        params = {
            'lead_layout': request.form.get('lead_layout', 'standard'),
            'grid_color': request.form.get('grid_color', 'auto'),
            'signal_color': request.form.get('signal_color', 'auto'),
        }

        # Process the image
        result = digitizer.process(filepath, request_id, params)

        # Save outputs
        output_dir = os.path.join(app.config['OUTPUT_FOLDER'], request_id)
        os.makedirs(output_dir, exist_ok=True)

        # Save signal data as CSV
        csv_path = os.path.join(output_dir, 'signals.csv')
        digitizer.save_signals_csv(result['signals'], csv_path)

        # Save visualization
        viz_path = os.path.join(output_dir, 'visualization.png')
        digitizer.save_visualization(result, viz_path)

        # Prepare response
        response = {
            'success': True,
            'request_id': request_id,
            'signals': result['signals'],
            'metadata': result['metadata'],
            'visualization_url': f'/api/output/{request_id}/visualization.png',
            'csv_url': f'/api/output/{request_id}/signals.csv',
            'leads_detected': result['leads_detected'],
            'grid_info': result['grid_info']
        }

        return jsonify(response)

    except Exception as e:
        return jsonify({
            'error': str(e),
            'request_id': request_id
        }), 500
    finally:
        # Cleanup old files periodically
        cleanup_old_files(app.config['UPLOAD_FOLDER'], max_age_hours=1)


@app.route('/api/output/<request_id>/<filename>')
def serve_output(request_id, filename):
    """Serve generated output files."""
    output_dir = os.path.join(app.config['OUTPUT_FOLDER'], request_id)
    return send_from_directory(output_dir, filename)


@app.route('/api/uploads/<filename>')
def serve_upload(filename):
    """Serve uploaded files (for preview)."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/api/sample-images', methods=['GET'])
def get_sample_images():
    """Return list of available sample images."""
    sample_dir = os.path.join(os.path.dirname(__file__), '..', 'sample-data', 'ecg-images')
    if not os.path.exists(sample_dir):
        return jsonify({'samples': []})

    samples = []
    for f in os.listdir(sample_dir):
        if allowed_file(f, app.config['ALLOWED_EXTENSIONS']):
            samples.append({
                'filename': f,
                'url': f'/api/samples/{f}'
            })

    return jsonify({'samples': sorted(samples, key=lambda x: x['filename'])})


@app.route('/api/samples/<filename>')
def serve_sample(filename):
    """Serve sample ECG images."""
    sample_dir = os.path.join(os.path.dirname(__file__), '..', 'sample-data', 'ecg-images')
    return send_from_directory(sample_dir, filename)


@app.route('/api/digitize-sample', methods=['POST'])
def digitize_sample():
    """Digitize a sample image by filename."""
    data = request.get_json()
    if not data or 'filename' not in data:
        return jsonify({'error': 'No filename provided'}), 400

    filename = secure_filename(data['filename'])
    sample_dir = os.path.join(os.path.dirname(__file__), '..', 'sample-data', 'ecg-images')
    filepath = os.path.join(sample_dir, filename)

    if not os.path.exists(filepath):
        return jsonify({'error': 'Sample file not found'}), 404

    request_id = str(uuid.uuid4())[:8]

    try:
        params = {
            'lead_layout': data.get('lead_layout', 'standard'),
            'grid_color': data.get('grid_color', 'auto'),
            'signal_color': data.get('signal_color', 'auto'),
        }

        result = digitizer.process(filepath, request_id, params)

        output_dir = os.path.join(app.config['OUTPUT_FOLDER'], request_id)
        os.makedirs(output_dir, exist_ok=True)

        csv_path = os.path.join(output_dir, 'signals.csv')
        digitizer.save_signals_csv(result['signals'], csv_path)

        viz_path = os.path.join(output_dir, 'visualization.png')
        digitizer.save_visualization(result, viz_path)

        response = {
            'success': True,
            'request_id': request_id,
            'signals': result['signals'],
            'metadata': result['metadata'],
            'visualization_url': f'/api/output/{request_id}/visualization.png',
            'csv_url': f'/api/output/{request_id}/signals.csv',
            'leads_detected': result['leads_detected'],
            'grid_info': result['grid_info']
        }

        return jsonify(response)

    except Exception as e:
        return jsonify({
            'error': str(e),
            'request_id': request_id
        }), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
