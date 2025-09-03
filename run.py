#!/usr/bin/env python3
"""
Twitch Clip Downloader v2.0 - PySide6
Main Launcher Script

This script sets up the environment and launches the application.
"""

import sys
import os

# Add the src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

# Import and run the main application
from main import main

if __name__ == "__main__":
    main() 