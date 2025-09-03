"""
Background Worker Threads for UI Operations
Prevents UI hanging by moving blocking operations to background threads
"""

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QMessageBox
import json
import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from core.twitch_api import TwitchAPI
except ImportError:
    # Fallback for testing
    TwitchAPI = None


class FileLoadWorker(QThread):
    """Background worker for loading files and configurations"""
    
    # Signals to communicate with UI thread
    load_completed = Signal(dict, str)  # data, message
    load_started = Signal()
    
    def __init__(self, file_path, file_type="json"):
        super().__init__()
        self.file_path = file_path
        self.file_type = file_type
    
    def run(self):
        """Load file in background"""
        try:
            self.load_started.emit()
            
            if not os.path.exists(self.file_path):
                self.load_completed.emit({}, f"File not found: {self.file_path}")
                return
            
            if self.file_type == "json":
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self.load_completed.emit(data, "File loaded successfully")
            else:
                self.load_completed.emit({}, "Unsupported file type")
                
        except Exception as e:
            self.load_completed.emit({}, f"Error loading file: {str(e)}")


class TwitchTestWorker(QThread):
    """Background worker for testing Twitch API credentials"""
    
    # Signals to communicate with UI thread
    test_completed = Signal(bool, str)  # success, message
    test_started = Signal()
    
    def __init__(self, client_id, client_secret):
        super().__init__()
        self.client_id = client_id
        self.client_secret = client_secret
    
    def run(self):
        """Run the Twitch API test in background"""
        try:
            self.test_started.emit()
            
            # Import TwitchAPI dynamically to avoid import issues
            if TwitchAPI is None:
                try:
                    from core.twitch_api import TwitchAPI as TwitchAPIClass
                except ImportError:
                    self.test_completed.emit(False, "TwitchAPI module not found")
                    return
            else:
                TwitchAPIClass = TwitchAPI
            
            # Create TwitchAPI instance and test
            twitch_api = TwitchAPIClass(self.client_id, self.client_secret)
            success, message = twitch_api.authenticate()
            
            if success:
                self.test_completed.emit(True, "Twitch API credentials are working correctly!")
            else:
                self.test_completed.emit(False, "Failed to authenticate with Twitch API. Please check your credentials.")
                
        except Exception as e:
            self.test_completed.emit(False, f"Error testing Twitch credentials: {str(e)}")


class SettingsSaveWorker(QThread):
    """Background worker for saving settings"""
    
    # Signals to communicate with UI thread
    save_completed = Signal(bool, str)  # success, message
    save_started = Signal()
    
    def __init__(self, settings_data, credentials_dir):
        super().__init__()
        self.settings_data = settings_data
        self.credentials_dir = credentials_dir
    
    def run(self):
        """Save settings in background"""
        try:
            self.save_started.emit()
            
            # Create credentials directory if it doesn't exist
            os.makedirs(self.credentials_dir, exist_ok=True)
            
            # Save Twitch credentials
            if 'twitch' in self.settings_data:
                twitch_file = os.path.join(self.credentials_dir, "twitch_credentials.json")
                with open(twitch_file, 'w', encoding='utf-8') as f:
                    json.dump(self.settings_data['twitch'], f, indent=2)
            
            # Save other settings as needed
            # Add more file operations here if needed
            
            self.save_completed.emit(True, "Settings saved successfully!")
            
        except Exception as e:
            self.save_completed.emit(False, f"Error saving settings: {str(e)}")


class SystemHealthWorker(QThread):
    """Background worker for system health checks"""
    
    # Signals to communicate with UI thread
    health_completed = Signal(str)  # health info text
    health_started = Signal()
    
    def run(self):
        """Check system health in background"""
        try:
            self.health_started.emit()
            
            info_text = "🖥️ System Information:\n\n"
            
            # Check required modules
            modules = [
                ("PySide6", "PySide6"),
                ("requests", "requests"),
                ("moviepy", "moviepy"), 
                ("openpyxl", "openpyxl")
            ]
            
            for module_name, import_name in modules:
                try:
                    __import__(import_name)
                    info_text += f"✅ {module_name}\n"
                except ImportError:
                    info_text += f"❌ {module_name}\n"
            
            # Check internet connection
            try:
                import requests
                response = requests.get('https://api.twitch.tv/helix', timeout=5)
                info_text += "✅ Internet Connection\n"
            except:
                info_text += "❌ Internet Connection\n"
            
            # Check FFmpeg
            try:
                import subprocess
                result = subprocess.run(['ffmpeg', '-version'], 
                                      capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    info_text += "✅ FFmpeg\n"
                else:
                    info_text += "❌ FFmpeg\n"
            except:
                info_text += "❌ FFmpeg\n"
            
            # Check disk space
            try:
                import shutil
                total, used, free = shutil.disk_usage("/")
                free_gb = free // (1024**3)
                info_text += f"💾 Free Disk Space: {free_gb} GB\n"
            except:
                info_text += "❓ Could not check disk space\n"
            
            # Check Python version
            import sys
            info_text += f"🐍 Python: {sys.version.split()[0]}\n"
            
            self.health_completed.emit(info_text)
            
        except Exception as e:
            self.health_completed.emit(f"❌ Error checking system health: {str(e)}")
