#!/bin/bash
# Launcher script for SSH File Manager
# Automatically activates virtual environment and runs the application

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Check if virtual environment exists
if [ ! -d "$SCRIPT_DIR/venv" ]; then
    echo "Error: Virtual environment not found!"
    echo "Please run: python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
    exit 1
fi

# Activate virtual environment and run the application
source "$SCRIPT_DIR/venv/bin/activate"
python "$SCRIPT_DIR/ssh_file_manager.py" "$@"
