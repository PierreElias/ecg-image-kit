"""Utility functions for the ECG Digitizer web app."""

import os
import time


def allowed_file(filename: str, allowed_extensions: set) -> bool:
    """Check if a file has an allowed extension."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in allowed_extensions


def cleanup_old_files(directory: str, max_age_hours: float = 1) -> int:
    """
    Remove files older than max_age_hours from a directory.

    Returns number of files removed.
    """
    if not os.path.exists(directory):
        return 0

    removed = 0
    now = time.time()
    max_age_seconds = max_age_hours * 3600

    for filename in os.listdir(directory):
        filepath = os.path.join(directory, filename)
        if os.path.isfile(filepath):
            file_age = now - os.path.getmtime(filepath)
            if file_age > max_age_seconds:
                try:
                    os.remove(filepath)
                    removed += 1
                except OSError:
                    pass

    return removed
