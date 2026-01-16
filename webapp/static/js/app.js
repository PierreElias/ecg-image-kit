/**
 * ECG Digitizer Web App - Frontend JavaScript
 */

// State
let currentFile = null;
let currentResults = null;
let signalChart = null;

// DOM Elements
const uploadArea = document.getElementById('uploadArea');
const fileInput = document.getElementById('fileInput');
const previewSection = document.getElementById('previewSection');
const previewImage = document.getElementById('previewImage');
const processBtn = document.getElementById('processBtn');
const resultsSection = document.getElementById('resultsSection');
const sampleImages = document.getElementById('sampleImages');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    initializeUpload();
    loadSampleImages();
    initializeTabs();
});

// Upload functionality
function initializeUpload() {
    // Click to upload
    uploadArea.addEventListener('click', () => fileInput.click());

    // File input change
    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFile(e.target.files[0]);
        }
    });

    // Drag and drop
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });

    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('dragover');
    });

    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            handleFile(e.dataTransfer.files[0]);
        }
    });

    // Process button
    processBtn.addEventListener('click', processImage);

    // Download buttons
    document.getElementById('downloadCsvBtn').addEventListener('click', downloadCSV);
    document.getElementById('downloadVizBtn').addEventListener('click', downloadVisualization);
    document.getElementById('newImageBtn').addEventListener('click', resetApp);
}

// Handle file selection
function handleFile(file) {
    // Validate file type
    const validTypes = ['image/png', 'image/jpeg', 'image/jpg', 'image/bmp', 'image/tiff', 'image/gif'];
    if (!validTypes.includes(file.type)) {
        showError('Please select a valid image file (PNG, JPG, JPEG, BMP, TIFF, or GIF)');
        return;
    }

    // Validate file size (50MB)
    if (file.size > 50 * 1024 * 1024) {
        showError('File size exceeds 50MB limit');
        return;
    }

    currentFile = file;

    // Show preview
    const reader = new FileReader();
    reader.onload = (e) => {
        previewImage.src = e.target.result;
        previewSection.style.display = 'block';
        resultsSection.style.display = 'none';
    };
    reader.readAsDataURL(file);
}

// Process the image
async function processImage() {
    if (!currentFile) {
        showError('Please select an image first');
        return;
    }

    // Show loading state
    const btnText = processBtn.querySelector('.btn-text');
    const btnLoading = processBtn.querySelector('.btn-loading');
    btnText.style.display = 'none';
    btnLoading.style.display = 'flex';
    processBtn.disabled = true;

    try {
        const formData = new FormData();
        formData.append('image', currentFile);
        formData.append('lead_layout', document.getElementById('leadLayout').value);
        formData.append('grid_color', document.getElementById('gridColor').value);

        const response = await fetch('/api/digitize', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Processing failed');
        }

        currentResults = data;
        displayResults(data);

    } catch (error) {
        showError(error.message);
    } finally {
        btnText.style.display = 'flex';
        btnLoading.style.display = 'none';
        processBtn.disabled = false;
    }
}

// Process sample image
async function processSampleImage(filename) {
    // Show loading
    const btnText = processBtn.querySelector('.btn-text');
    const btnLoading = processBtn.querySelector('.btn-loading');

    // Set preview first
    previewImage.src = `/api/samples/${filename}`;
    previewSection.style.display = 'block';
    btnText.style.display = 'none';
    btnLoading.style.display = 'flex';
    processBtn.disabled = true;

    try {
        const response = await fetch('/api/digitize-sample', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                filename: filename,
                lead_layout: document.getElementById('leadLayout').value,
                grid_color: document.getElementById('gridColor').value
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Processing failed');
        }

        currentResults = data;
        displayResults(data);

    } catch (error) {
        showError(error.message);
    } finally {
        btnText.style.display = 'flex';
        btnLoading.style.display = 'none';
        processBtn.disabled = false;
    }
}

// Display results
function displayResults(data) {
    resultsSection.style.display = 'block';

    // Update metadata
    const metadata = document.getElementById('metadata');
    metadata.innerHTML = `
        <div class="metadata-item">
            <span class="metadata-label">Request ID</span>
            <span class="metadata-value">${data.request_id}</span>
        </div>
        <div class="metadata-item">
            <span class="metadata-label">Leads Detected</span>
            <span class="metadata-value">${data.leads_detected.length}</span>
        </div>
        <div class="metadata-item">
            <span class="metadata-label">Sample Rate</span>
            <span class="metadata-value">${Math.round(data.metadata.sample_rate_hz)} Hz</span>
        </div>
        <div class="metadata-item">
            <span class="metadata-label">Grid Detected</span>
            <span class="metadata-value">${data.grid_info.detected ? 'Yes' : 'No'}</span>
        </div>
        <div class="metadata-item">
            <span class="metadata-label">Pixels/mm</span>
            <span class="metadata-value">${data.grid_info.pixels_per_mm.toFixed(2)}</span>
        </div>
        <div class="metadata-item">
            <span class="metadata-label">Image Size</span>
            <span class="metadata-value">${data.metadata.image_size.width} x ${data.metadata.image_size.height}</span>
        </div>
    `;

    // Update visualization
    document.getElementById('visualizationImage').src = data.visualization_url + '?t=' + Date.now();

    // Update signals table
    updateSignalsTable(data.signals);

    // Update chart
    updateChart(data.signals, data.leads_detected);

    // Scroll to results
    resultsSection.scrollIntoView({ behavior: 'smooth' });
}

// Update signals table
function updateSignalsTable(signals) {
    const header = document.getElementById('signalsHeader');
    const body = document.getElementById('signalsBody');

    const leadNames = Object.keys(signals);
    if (leadNames.length === 0) {
        header.innerHTML = '<th>No signals extracted</th>';
        body.innerHTML = '';
        return;
    }

    // Header
    header.innerHTML = '<th>Sample</th>' + leadNames.map(name => `<th>${name}</th>`).join('');

    // Find max length
    const maxLen = Math.max(...Object.values(signals).map(s => s.length));

    // Show first 100 rows with option to expand
    const rowsToShow = Math.min(100, maxLen);

    body.innerHTML = '';
    for (let i = 0; i < rowsToShow; i++) {
        const row = document.createElement('tr');
        row.innerHTML = `<td>${i}</td>` + leadNames.map(name => {
            const val = signals[name][i];
            return `<td>${val !== undefined ? val.toFixed(4) : '-'}</td>`;
        }).join('');
        body.appendChild(row);
    }

    if (maxLen > 100) {
        const row = document.createElement('tr');
        row.innerHTML = `<td colspan="${leadNames.length + 1}" style="text-align: center; color: var(--text-muted);">
            ... ${maxLen - 100} more rows (download CSV for full data)
        </td>`;
        body.appendChild(row);
    }
}

// Update chart
function updateChart(signals, leadNames) {
    const ctx = document.getElementById('signalChart').getContext('2d');

    // Destroy existing chart
    if (signalChart) {
        signalChart.destroy();
    }

    // Prepare datasets
    const colors = [
        '#2563eb', '#dc2626', '#16a34a', '#ca8a04', '#9333ea', '#0891b2',
        '#db2777', '#4f46e5', '#059669', '#d97706', '#7c3aed', '#0284c7'
    ];

    const datasets = leadNames.map((name, idx) => ({
        label: name,
        data: signals[name],
        borderColor: colors[idx % colors.length],
        backgroundColor: 'transparent',
        borderWidth: 1,
        pointRadius: 0,
        tension: 0.1
    }));

    // Create labels (sample numbers)
    const maxLen = Math.max(...Object.values(signals).map(s => s.length));
    const labels = Array.from({ length: maxLen }, (_, i) => i);

    signalChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: datasets
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false
            },
            plugins: {
                legend: {
                    position: 'top',
                    labels: {
                        usePointStyle: true,
                        pointStyle: 'line'
                    }
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            return `${context.dataset.label}: ${context.parsed.y.toFixed(4)} mV`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    title: {
                        display: true,
                        text: 'Sample'
                    },
                    ticks: {
                        maxTicksLimit: 10
                    }
                },
                y: {
                    title: {
                        display: true,
                        text: 'Amplitude (mV)'
                    }
                }
            }
        }
    });

    // Setup lead checkboxes
    const checkboxContainer = document.getElementById('leadCheckboxes');
    checkboxContainer.innerHTML = leadNames.map((name, idx) => `
        <label class="lead-checkbox">
            <input type="checkbox" checked data-lead="${idx}">
            <span style="color: ${colors[idx % colors.length]}">${name}</span>
        </label>
    `).join('');

    // Checkbox event listeners
    checkboxContainer.querySelectorAll('input').forEach(checkbox => {
        checkbox.addEventListener('change', (e) => {
            const idx = parseInt(e.target.dataset.lead);
            signalChart.data.datasets[idx].hidden = !e.target.checked;
            signalChart.update();
        });
    });

    // Show all checkbox
    document.getElementById('showAllLeads').addEventListener('change', (e) => {
        const show = e.target.checked;
        checkboxContainer.querySelectorAll('input').forEach(checkbox => {
            checkbox.checked = show;
        });
        signalChart.data.datasets.forEach(dataset => {
            dataset.hidden = !show;
        });
        signalChart.update();
    });
}

// Load sample images
async function loadSampleImages() {
    try {
        const response = await fetch('/api/sample-images');
        const data = await response.json();

        if (data.samples && data.samples.length > 0) {
            sampleImages.innerHTML = data.samples.slice(0, 6).map(sample => `
                <div class="sample-thumbnail" onclick="processSampleImage('${sample.filename}')">
                    <img src="${sample.url}" alt="${sample.filename}" loading="lazy">
                </div>
            `).join('');
        } else {
            sampleImages.innerHTML = '<p class="no-samples">No sample images available</p>';
        }
    } catch (error) {
        sampleImages.innerHTML = '<p class="no-samples">Could not load samples</p>';
    }
}

// Tabs functionality
function initializeTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;

            // Update buttons
            tabBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');

            // Update panes
            tabPanes.forEach(pane => {
                pane.classList.remove('active');
                if (pane.id === `${tab}Tab`) {
                    pane.classList.add('active');
                }
            });

            // Resize chart if needed
            if (tab === 'chart' && signalChart) {
                setTimeout(() => signalChart.resize(), 100);
            }
        });
    });
}

// Download CSV
function downloadCSV() {
    if (!currentResults) return;

    const link = document.createElement('a');
    link.href = currentResults.csv_url;
    link.download = `ecg_signals_${currentResults.request_id}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

// Download visualization
function downloadVisualization() {
    if (!currentResults) return;

    const link = document.createElement('a');
    link.href = currentResults.visualization_url;
    link.download = `ecg_visualization_${currentResults.request_id}.png`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

// Reset app
function resetApp() {
    currentFile = null;
    currentResults = null;
    fileInput.value = '';
    previewSection.style.display = 'none';
    resultsSection.style.display = 'none';

    // Scroll to top
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// Error handling
function showError(message) {
    const toast = document.getElementById('errorToast');
    const msgEl = document.getElementById('errorMessage');

    msgEl.textContent = message;
    toast.style.display = 'flex';

    // Auto-hide after 5 seconds
    setTimeout(hideError, 5000);
}

function hideError() {
    document.getElementById('errorToast').style.display = 'none';
}

// Make processSampleImage available globally
window.processSampleImage = processSampleImage;
window.hideError = hideError;
