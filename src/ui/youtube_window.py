import os
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                              QPushButton, QLineEdit, QTextEdit, QComboBox, 
                              QGroupBox, QGridLayout, QFileDialog, QMessageBox,
                              QCheckBox, QSpinBox, QProgressBar)
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QFont

from core.youtube_api import YouTubeAPI
from config import YOUTUBE_CREDENTIALS_DIR, DEFAULT_YOUTUBE_SETTINGS

class YouTubeUploadThread(QThread):
    """Thread for YouTube upload operations"""
    
    upload_finished = Signal(bool, str)  # success, message
    upload_progress = Signal(str)  # progress message
    
    def __init__(self, youtube_api, video_path, upload_settings):
        super().__init__()
        self.youtube_api = youtube_api
        self.video_path = video_path
        self.upload_settings = upload_settings
    
    def run(self):
        """Run the upload process"""
        try:
            success, result = self.youtube_api.upload_video(
                video_path=self.video_path,
                title=self.upload_settings.get('title'),
                description=self.upload_settings.get('description'),
                tags=self.upload_settings.get('tags'),
                privacy_status=self.upload_settings.get('privacy_status'),
                log_func=lambda msg: self.upload_progress.emit(msg)
            )
            
            if success:
                self.upload_finished.emit(True, f"Upload successful! Video ID: {result['video_id']}")
            else:
                self.upload_finished.emit(False, result)
                
        except Exception as e:
            self.upload_finished.emit(False, f"Upload failed: {str(e)}")

class YouTubeUploadDialog(QDialog):
    """Dialog for uploading videos to YouTube"""
    
    def __init__(self, parent=None, video_path=None, clip_data=None, game_name=None):
        super().__init__(parent)
        self.parent = parent
        self.video_path = video_path
        self.clip_data = clip_data or {}
        self.game_name = game_name or ""
        
        self.youtube_api = YouTubeAPI()
        self.upload_thread = None
        
        self.setWindowTitle("📺 Upload to YouTube")
        self.setModal(True)
        self.resize(600, 500)
        
        self.setup_ui()
        self.populate_default_values()
        
        # Check if YouTube API is available
        if not self.youtube_api.is_available():
            QMessageBox.warning(self, "YouTube API Unavailable", 
                              "YouTube API dependencies not installed.\n"
                              "Please run: pip install google-api-python-client google-auth-oauthlib")
    
    def setup_ui(self):
        """Setup the upload dialog UI"""
        layout = QVBoxLayout(self)
        
        # Title
        title_label = QLabel("📺 Upload Video to YouTube")
        title_label.setFont(QFont("Arial", 14, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        # Authentication Section
        auth_group = QGroupBox("🔐 YouTube Authentication")
        auth_layout = QVBoxLayout(auth_group)
        
        self.auth_status_label = QLabel("❌ Not authenticated")
        self.auth_status_label.setStyleSheet("color: red; font-weight: bold;")
        auth_layout.addWidget(self.auth_status_label)
        
        auth_btn_layout = QHBoxLayout()
        
        self.setup_auth_btn = QPushButton("🔧 Setup Authentication")
        self.setup_auth_btn.clicked.connect(self.setup_authentication)
        auth_btn_layout.addWidget(self.setup_auth_btn)
        
        self.test_auth_btn = QPushButton("🧪 Test Connection")
        self.test_auth_btn.clicked.connect(self.test_authentication)
        self.test_auth_btn.setEnabled(False)
        auth_btn_layout.addWidget(self.test_auth_btn)
        
        auth_layout.addLayout(auth_btn_layout)
        layout.addWidget(auth_group)
        
        # Video Information
        video_group = QGroupBox("📹 Video Information")
        video_layout = QGridLayout(video_group)
        
        video_layout.addWidget(QLabel("Video File:"), 0, 0)
        self.video_file_label = QLabel("No file selected")
        self.video_file_label.setStyleSheet("color: gray; font-style: italic;")
        video_layout.addWidget(self.video_file_label, 0, 1)
        
        self.browse_btn = QPushButton("📁 Browse")
        self.browse_btn.clicked.connect(self.browse_video_file)
        video_layout.addWidget(self.browse_btn, 0, 2)
        
        layout.addWidget(video_group)
        
        # Upload Settings
        settings_group = QGroupBox("⚙️ Upload Settings")
        settings_layout = QGridLayout(settings_group)
        
        settings_layout.addWidget(QLabel("Title:"), 0, 0)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Enter video title")
        settings_layout.addWidget(self.title_input, 0, 1, 1, 2)
        
        settings_layout.addWidget(QLabel("Description:"), 1, 0)
        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText("Enter video description")
        self.description_input.setMaximumHeight(100)
        settings_layout.addWidget(self.description_input, 1, 1, 1, 2)
        
        settings_layout.addWidget(QLabel("Tags:"), 2, 0)
        self.tags_input = QLineEdit()
        self.tags_input.setPlaceholderText("gaming, twitch, clips (comma separated)")
        settings_layout.addWidget(self.tags_input, 2, 1, 1, 2)
        
        settings_layout.addWidget(QLabel("Privacy:"), 3, 0)
        self.privacy_combo = QComboBox()
        self.privacy_combo.addItems(["private", "unlisted", "public"])
        settings_layout.addWidget(self.privacy_combo, 3, 1)
        
        layout.addWidget(settings_group)
        
        # Progress Section
        progress_group = QGroupBox("📊 Upload Progress")
        progress_layout = QVBoxLayout(progress_group)
        
        self.progress_label = QLabel("Ready to upload")
        self.progress_label.setStyleSheet("color: gray;")
        progress_layout.addWidget(self.progress_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        progress_layout.addWidget(self.progress_bar)
        
        layout.addWidget(progress_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.upload_btn = QPushButton("📺 Upload to YouTube")
        self.upload_btn.clicked.connect(self.start_upload)
        self.upload_btn.setEnabled(False)
        self.upload_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF0000;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover:enabled {
                background-color: #CC0000;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        button_layout.addWidget(self.upload_btn)
        
        self.cancel_btn = QPushButton("❌ Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #757575;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #616161;
            }
        """)
        button_layout.addWidget(self.cancel_btn)
        
        layout.addLayout(button_layout)
        
        # Try to authenticate on startup
        QTimer.singleShot(500, self.try_auto_authenticate)
    
    def populate_default_values(self):
        """Populate form with default values"""
        if self.video_path:
            self.video_file_label.setText(os.path.basename(self.video_path))
            self.video_file_label.setStyleSheet("color: green; font-weight: bold;")
        
        # Set default title from clip data
        if self.clip_data.get('title'):
            self.title_input.setText(self.clip_data['title'])
        elif self.video_path:
            self.title_input.setText(os.path.splitext(os.path.basename(self.video_path))[0])
        
        # Set default description
        if self.clip_data and self.game_name:
            description = f"Downloaded from Twitch\n\nGame: {self.game_name}"
            if self.clip_data.get('broadcaster_name'):
                description += f"\nStreamer: {self.clip_data['broadcaster_name']}"
            if self.clip_data.get('url'):
                description += f"\nOriginal: {self.clip_data['url']}"
            self.description_input.setPlainText(description)
        
        # Set default tags
        tags = DEFAULT_YOUTUBE_SETTINGS['default_tags'].copy()
        if self.game_name:
            tags.insert(0, self.game_name.lower())
        self.tags_input.setText(", ".join(tags))
        
        # Set default privacy
        self.privacy_combo.setCurrentText(DEFAULT_YOUTUBE_SETTINGS['privacy_status'])
    
    def try_auto_authenticate(self):
        """Try to authenticate automatically if credentials exist"""
        credentials_file = os.path.join(YOUTUBE_CREDENTIALS_DIR, "client_secret.json")
        if os.path.exists(credentials_file):
            self.test_authentication()
    
    def setup_authentication(self):
        """Guide user through authentication setup"""
        msg = QMessageBox()
        msg.setWindowTitle("YouTube Authentication Setup")
        msg.setIcon(QMessageBox.Information)
        msg.setText("To upload to YouTube, you need to set up authentication:")
        msg.setInformativeText(
            "1. Go to Google Cloud Console (console.cloud.google.com)\n"
            "2. Create a new project or select existing one\n"
            "3. Enable YouTube Data API v3\n"
            "4. Create OAuth 2.0 credentials (Desktop Application)\n"
            "5. Download the JSON file and save as 'client_secret.json'\n"
            "6. Click 'Select Credentials File' below"
        )
        
        browse_btn = msg.addButton("📁 Select Credentials File", QMessageBox.AcceptRole)
        help_btn = msg.addButton("❓ More Help", QMessageBox.HelpRole)
        cancel_btn = msg.addButton("❌ Cancel", QMessageBox.RejectRole)
        
        msg.exec()
        
        if msg.clickedButton() == browse_btn:
            self.select_credentials_file()
        elif msg.clickedButton() == help_btn:
            self.show_detailed_help()
    
    def select_credentials_file(self):
        """Let user select their OAuth2 credentials file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select YouTube Credentials File", 
            "", "JSON Files (*.json)"
        )
        
        if file_path:
            # Copy file to credentials directory
            import shutil
            destination = os.path.join(YOUTUBE_CREDENTIALS_DIR, "client_secret.json")
            try:
                shutil.copy2(file_path, destination)
                QMessageBox.information(self, "Success", 
                                      "Credentials file saved successfully!\n"
                                      "Now click 'Test Connection' to authenticate.")
                self.test_auth_btn.setEnabled(True)
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to copy credentials file:\n{str(e)}")
    
    def show_detailed_help(self):
        """Show detailed help for YouTube API setup"""
        help_dialog = QDialog(self)
        help_dialog.setWindowTitle("YouTube API Setup Help")
        help_dialog.resize(500, 400)
        
        layout = QVBoxLayout(help_dialog)
        
        help_text = QTextEdit()
        help_text.setReadOnly(True)
        help_text.setPlainText(
            "Detailed YouTube API Setup:\n\n"
            "1. Go to https://console.cloud.google.com/\n"
            "2. Create a new project or select an existing one\n"
            "3. Go to 'APIs & Services' > 'Library'\n"
            "4. Search for 'YouTube Data API v3' and enable it\n"
            "5. Go to 'APIs & Services' > 'Credentials'\n"
            "6. Click 'Create Credentials' > 'OAuth client ID'\n"
            "7. If prompted, configure OAuth consent screen first\n"
            "8. Choose 'Desktop Application' as application type\n"
            "9. Download the JSON file\n"
            "10. Save it as 'client_secret.json' in the credentials folder\n\n"
            "Note: For the OAuth consent screen, you can use 'External' user type\n"
            "and add your own email as a test user."
        )
        layout.addWidget(help_text)
        
        close_btn = QPushButton("✅ Close")
        close_btn.clicked.connect(help_dialog.accept)
        layout.addWidget(close_btn)
        
        help_dialog.exec()
    
    def test_authentication(self):
        """Test YouTube authentication"""
        self.auth_status_label.setText("🔄 Testing connection...")
        self.auth_status_label.setStyleSheet("color: orange;")
        self.test_auth_btn.setEnabled(False)
        
        QTimer.singleShot(100, self._perform_auth_test)
    
    def _perform_auth_test(self):
        """Perform the actual authentication test"""
        try:
            success, message = self.youtube_api.authenticate()
            
            if success:
                self.auth_status_label.setText(f"✅ {message}")
                self.auth_status_label.setStyleSheet("color: green; font-weight: bold;")
                self.upload_btn.setEnabled(bool(self.video_path))
                self.test_auth_btn.setText("🔄 Re-authenticate")
            else:
                self.auth_status_label.setText(f"❌ {message}")
                self.auth_status_label.setStyleSheet("color: red; font-weight: bold;")
                self.upload_btn.setEnabled(False)
            
            self.test_auth_btn.setEnabled(True)
            
        except Exception as e:
            self.auth_status_label.setText(f"❌ Error: {str(e)}")
            self.auth_status_label.setStyleSheet("color: red; font-weight: bold;")
            self.test_auth_btn.setEnabled(True)
    
    def browse_video_file(self):
        """Let user select video file to upload"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", 
            "", "Video Files (*.mp4 *.avi *.mov *.mkv)"
        )
        
        if file_path:
            self.video_path = file_path
            self.video_file_label.setText(os.path.basename(file_path))
            self.video_file_label.setStyleSheet("color: green; font-weight: bold;")
            
            # Enable upload button if authenticated
            if self.youtube_api.service:
                self.upload_btn.setEnabled(True)
            
            # Auto-fill title if empty
            if not self.title_input.text():
                self.title_input.setText(os.path.splitext(os.path.basename(file_path))[0])
    
    def start_upload(self):
        """Start the YouTube upload process"""
        if not self.video_path or not os.path.exists(self.video_path):
            QMessageBox.warning(self, "No Video", "Please select a video file to upload.")
            return
        
        if not self.title_input.text().strip():
            QMessageBox.warning(self, "No Title", "Please enter a video title.")
            return
        
        # Prepare upload settings
        tags = [tag.strip() for tag in self.tags_input.text().split(',') if tag.strip()]
        
        upload_settings = {
            'title': self.title_input.text().strip(),
            'description': self.description_input.toPlainText().strip(),
            'tags': tags,
            'privacy_status': self.privacy_combo.currentText()
        }
        
        # Disable UI during upload
        self.upload_btn.setEnabled(False)
        self.upload_btn.setText("📺 Uploading...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        
        # Start upload thread
        self.upload_thread = YouTubeUploadThread(
            self.youtube_api, self.video_path, upload_settings
        )
        self.upload_thread.upload_progress.connect(self.on_upload_progress)
        self.upload_thread.upload_finished.connect(self.on_upload_finished)
        self.upload_thread.start()
    
    def on_upload_progress(self, message):
        """Handle upload progress updates"""
        self.progress_label.setText(message)
        self.progress_label.setStyleSheet("color: blue; font-weight: bold;")
    
    def on_upload_finished(self, success, message):
        """Handle upload completion"""
        self.upload_btn.setEnabled(True)
        self.upload_btn.setText("📺 Upload to YouTube")
        self.progress_bar.setVisible(False)
        
        if success:
            self.progress_label.setText("✅ Upload completed successfully!")
            self.progress_label.setStyleSheet("color: green; font-weight: bold;")
            
            QMessageBox.information(self, "Upload Successful", message)
            self.accept()  # Close dialog
        else:
            self.progress_label.setText("❌ Upload failed")
            self.progress_label.setStyleSheet("color: red; font-weight: bold;")
            
            QMessageBox.critical(self, "Upload Failed", message)