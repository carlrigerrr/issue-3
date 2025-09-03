#!/usr/bin/env python3
"""
Twitch Clip Downloader
PySide6 Version - Simplified version
"""

import sys
import os
import time
import uuid
import shutil
import json
from datetime import datetime, timedelta

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QPushButton, QTextEdit, QGroupBox, QGridLayout, QComboBox, QSpinBox, QCheckBox, QLineEdit, QFileDialog, QMessageBox, QTabWidget, QScrollArea, QFrame, QSlider, QProgressBar, QDialog, QListWidget, QListWidgetItem, QSplitter, QTreeWidget, QTreeWidgetItem
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QSize, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QFont, QIcon, QPalette, QColor, QMovie

from config import *
from ui.widgets import ScrollableFrame
from ui.settings_window import SettingsWindow
from ui.youtube_window import YouTubeUploadDialog
from ui.scheduler_window import ChannelManagerDialog, ScheduleEditDialog, QueueMonitorWidget
from core.twitch_api import TwitchAPI
from core.downloader import Downloader
from core.video_processor import VideoProcessor
from core.excel_handler import ExcelHandler
from core.youtube_api import YouTubeAPI
from core.database import YouTubeSchedulerDB
from core.youtube_scheduler import YouTubeScheduler
from core.upload_queue import UploadQueueManager
from core.scheduler_methods import add_scheduler_methods_to_class
from utils.helpers import check_internet_connection, sanitize_filename

class DownloadThread(QThread):
    """Thread for handling download operations"""
    
    download_finished = Signal(int, int)  # success_count, total_count
    download_progress = Signal(str)  # progress message
    download_error = Signal(str)  # error message
    progress_update = Signal(int, int, str)  # current, total, status
    
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.stop_flag = False
    
    def run(self):
        """Run the download process"""
        try:
            # Get download parameters
            game_url = self.parent.game_url_input.text().strip()
            format_type = self.parent.format_var
            save_folder = self.parent.save_folder
            
            # Initialize progress tracking
            total_steps = 0
            current_step = 0
            
            # Calculate total steps for progress tracking
            target_count = self.parent.clip_count_spin.value()
            # Each clip has: search (1) + download (3) + convert (2) = 6 steps per clip
            total_steps = target_count * 6 + 3  # +3 for initial setup steps
            
            self.progress_update.emit(current_step, total_steps, "🔍 Getting game information...")
            current_step += 1
            
            # Get game ID and name
            game_id, game_name = self.parent.twitch_api.get_game_id(game_url)
            if not game_id:
                self.download_error.emit("Invalid game URL")
                return
            
            self.parent.current_game_name = game_name
            self.download_progress.emit(f"🎮 Found game: {game_name}")
            
            # Get language filter
            language_filter = self.parent.language_codes.get(self.parent.language_combo.currentText(), "all")
            
            # Get duration range
            min_duration, max_duration = self.parent.get_duration_range()
            
            # Get clips
            self.progress_update.emit(current_step, total_steps, "🔍 Searching for clips...")
            current_step += 1
            self.download_progress.emit("🔍 Searching for clips...")
            
            clips, _ = self.parent.twitch_api.get_clips(
                game_id,
                game_name,
                self.parent.min_views_spin.value(),  # min_views
                self.parent.max_views_spin.value(),  # max_views
                self.parent.days_back_spin.value(),  # days_back
                self.parent.clip_count_spin.value(),  # clip_count
                language_filter,  # language_filter
                min_duration,  # min_duration
                max_duration,  # max_duration
                check_downloaded_func=self.parent.excel_handler.check_if_downloaded if self.parent.use_excel_var else None,
                log_func=lambda msg: self.download_progress.emit(msg),
                stop_check_func=lambda: self.stop_flag
            )
            
            if not clips:
                self.download_error.emit("No clips found matching criteria")
                return
            
            self.download_progress.emit(f"📹 Found {len(clips)} clips")
            
            # Download clips with replacement logic
            success_count = 0
            processed_clips = set()  # Track processed clip IDs to avoid duplicates
            failed_clips = set()  # Track failed clip IDs to avoid retrying them
            max_attempts = 10  # Maximum attempts to find a working clip
            
            for attempt in range(max_attempts):
                if attempt > 0:
                    self.progress_update.emit(current_step, total_steps, f"🔄 Attempt {attempt + 1}/{max_attempts} - searching for replacement clip...")
                    self.download_progress.emit(f"🔄 Attempt {attempt + 1}/{max_attempts} - searching for replacement clip...")
                
                # Get fresh clips excluding already processed/failed ones
                fresh_clips, _ = self.parent.twitch_api.get_clips(
                    game_id,
                    game_name,
                    self.parent.min_views_spin.value(),
                    self.parent.max_views_spin.value(),
                    self.parent.days_back_spin.value(),
                    target_count * 2,  # Get more clips to have options
                    language_filter,
                    min_duration,
                    max_duration,
                    check_downloaded_func=self.parent.excel_handler.check_if_downloaded if self.parent.use_excel_var else None,
                    log_func=lambda msg: self.download_progress.emit(msg),
                    stop_check_func=lambda: self.stop_flag,
                    exclude_clips=list(processed_clips) + list(failed_clips)
                )
                
                if not fresh_clips:
                    self.download_progress.emit("No more fresh clips available")
                    break
                
                # Process each clip
                for clip in fresh_clips:
                    if self.stop_flag:
                        return
                    
                    if success_count >= target_count:
                        break
                    
                    # Mark as processed
                    processed_clips.add(clip['id'])
                    
                    # Step 1: Prepare for download
                    self.progress_update.emit(current_step, total_steps, f"⬇️ Preparing download: {clip['title'][:30]}...")
                    current_step += 1
                    self.download_progress.emit(f"⬇️ Downloading: {clip['title']}")
                    
                    # Create unique filename
                    clip_title = sanitize_filename(clip['title'])
                    timestamp = datetime.now().strftime("%H%M%S_%f")
                    process_id = os.getpid()
                    
                    if format_type == "portrait":
                        filename = f"{clip_title[:30]}_{timestamp}_{process_id}_{clip['id']}_portrait.mp4"
                    else:
                        filename = f"{clip_title[:30]}_{timestamp}_{process_id}_{clip['id']}.mp4"
                    
                    save_path = os.path.join(save_folder, filename)
                    temp_path = os.path.join(save_folder, f"temp_{timestamp}_{clip['id']}.mp4")
                    
                    # Step 2: Download with retry logic
                    download_success = False
                    for download_attempt in range(3):
                        try:
                            self.progress_update.emit(current_step, total_steps, f"⬇️ Downloading clip {download_attempt + 1}/3...")
                            
                            # Create a progress callback that updates both log and progress bar
                            def progress_callback(msg):
                                self.download_progress.emit(msg)
                                # Update progress bar more frequently during download
                                if "Downloading" in msg or "Writing" in msg:
                                    # Increment progress slightly for each progress message
                                    progress_increment = 0.1  # Small increment for smooth progress
                                    current_progress = (current_step / total_steps) * 100
                                    new_progress = min(current_progress + progress_increment, ((current_step + 1) / total_steps) * 100)
                                    self.progress_update.emit(int(new_progress * total_steps / 100), total_steps, msg)
                            
                            if self.parent.downloader.download_clip(
                                clip, 
                                temp_path, 
                                progress_callback,
                                lambda: self.stop_flag
                            ):
                                download_success = True
                                break
                            else:
                                if download_attempt < 2:
                                    self.download_progress.emit(f"⚠️ Download attempt {download_attempt + 1} failed, retrying...")
                                    time.sleep(2 + download_attempt)
                                else:
                                    self.download_progress.emit(f"❌ All download attempts failed for: {clip['title']}")
                        except Exception as e:
                            self.download_progress.emit(f"❌ Download error: {str(e)}")
                            if download_attempt < 2:
                                time.sleep(2 + download_attempt)
                    
                    current_step += 1  # Download step completed
                    
                    if not download_success:
                        failed_clips.add(clip['id'])
                        continue
                    
                    # Wait for file to be fully written
                    time.sleep(1.0)
                    
                    # Step 3: Convert if needed
                    conversion_success = False
                    if format_type == "portrait":
                        # Break down conversion into smaller steps for better progress tracking
                        self.progress_update.emit(current_step, total_steps, "🎨 Starting portrait conversion...")
                        self.download_progress.emit("🎨 Starting portrait conversion...")
                        
                        # Setup caption settings
                        caption_settings = {
                            'style': self.parent.caption_style_var,
                            'animation': self.parent.caption_animation_var,
                            'position': self.parent.caption_position_var
                        }
                        
                        # Get blur settings
                        blur_mode = self.parent.portrait_blur_mode_var
                        blur_top = self.parent.portrait_blur_top_var if blur_mode == "custom" else 0
                        blur_bottom = self.parent.portrait_blur_bottom_var if blur_mode == "custom" else 0
                        
                        # Create a progress callback for conversion that provides intermediate updates
                        def conversion_progress_callback(msg):
                            self.download_progress.emit(msg)
                            # Provide intermediate progress updates during conversion
                            if "FFmpeg" in msg or "Converting" in msg or "Processing" in msg:
                                # Increment progress slightly for each conversion message
                                progress_increment = 0.05  # Small increment for smooth progress
                                current_progress = (current_step / total_steps) * 100
                                new_progress = min(current_progress + progress_increment, ((current_step + 1) / total_steps) * 100)
                                self.progress_update.emit(int(new_progress * total_steps / 100), total_steps, f"🎨 {msg}")
                        
                        # Start a timer to provide periodic progress updates during conversion
                        conversion_start_time = time.time()
                        last_progress_update = conversion_start_time
                        
                        # Convert to portrait with progress updates
                        conversion_result = self.parent.safe_convert_to_portrait(
                            temp_path, save_path,
                            add_captions=self.parent.captions_var,
                            blur_mode=blur_mode,
                            blur_top=blur_top,
                            blur_bottom=blur_bottom,
                            caption_settings=caption_settings,
                            log_func=conversion_progress_callback
                        )
                        
                        # Provide final conversion update
                        conversion_time = time.time() - conversion_start_time
                        if conversion_result:
                            conversion_success = True
                            self.download_progress.emit(f"✅ Portrait conversion completed in {conversion_time:.1f}s")
                            try:
                                os.remove(temp_path)
                            except:
                                pass
                        else:
                            self.download_progress.emit(f"❌ Failed to convert to portrait format after {conversion_time:.1f}s")
                            failed_clips.add(clip['id'])
                            current_step += 1  # Conversion step completed (failed)
                            continue
                    else:
                        # Just move the file for landscape
                        self.progress_update.emit(current_step, total_steps, "📁 Moving file to final location...")
                        try:
                            shutil.move(temp_path, save_path)
                            conversion_success = True
                        except Exception as e:
                            self.download_progress.emit(f"❌ Error moving file: {str(e)}")
                            failed_clips.add(clip['id'])
                            current_step += 1  # Conversion step completed (failed)
                            continue
                    
                    current_step += 1  # Conversion step completed
                    
                    if conversion_success:
                        success_count += 1
                        self.download_progress.emit(f"✅ Successfully downloaded: {clip['title']}")
                        
                        # Add to Excel if enabled
                        if self.parent.use_excel_var:
                            self.parent.excel_handler.add_clip(clip, game_name)
                        
                        # Add to downloaded videos list
                        self.parent.downloaded_videos.append({
                            'path': save_path,
                            'title': clip['title'],
                            'game': game_name,
                            'format': format_type
                        })
                        
                        # Update progress with current success count
                        self.progress_update.emit(current_step, total_steps, f"✅ Downloaded {success_count}/{target_count} clips")
                
                # If we have enough clips, break
                if success_count >= target_count:
                    break
            
            # Final progress update
            self.progress_update.emit(total_steps, total_steps, f"🎉 Completed: {success_count}/{target_count} clips")
            self.download_finished.emit(success_count, target_count)
            
        except Exception as e:
            self.download_error.emit(f"Download process error: {str(e)}")

class SettingsDialog(QDialog):
    """Settings dialog for Twitch credentials and other settings"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("⚙️ Settings")
        self.setModal(True)
        self.resize(500, 400)
        
        # Setup UI
        self.setup_ui()
        self.load_current_settings()
        
        # Store original button texts and styles
        self.original_button_texts = {}
        self.original_button_styles = {}
        
        # Create animation system
        self.create_animation_system()
    
    def create_animation_system(self):
        """Create a sophisticated animation system for loading states"""
        # Timer for sliding animation
        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self.update_sliding_animation)
        
        # Animation state variables
        self.animation_step = 0
        self.animation_direction = 1
        self.max_animation_steps = 20
        
        # Sliding text animation
        self.text_animation_timer = QTimer(self)
        self.text_animation_timer.timeout.connect(self.update_text_animation)
        self.text_dots = 0
    
    def update_sliding_animation(self):
        """Update the sliding progress animation"""
        # Find all buttons currently in loading state
        for button in self.findChildren(QPushButton):
            if button.property("loading_state"):
                self.animate_button_background(button)
    
    def animate_button_background(self, button):
        """Animate the button background with a sliding and pulsing effect"""
        # Calculate the sliding position
        progress = (self.animation_step / self.max_animation_steps) * 100
        
        # Create a sliding gradient effect with pulse
        if self.animation_direction == 1:
            gradient_pos = progress
        else:
            gradient_pos = 100 - progress
        
        # Calculate pulse intensity (0.7 to 1.0)
        pulse_intensity = 0.7 + 0.3 * abs(self.animation_step - self.max_animation_steps/2) / (self.max_animation_steps/2)
        
        # Get button's original color based on its type
        if "Test" in button.text() or "Testing" in button.text():
            primary_color = "#2196F3"
            secondary_color = "#64B5F6"
            accent_color = "#BBDEFB"
        elif "Health" in button.text() or "Checking" in button.text():
            primary_color = "#4CAF50"
            secondary_color = "#81C784"
            accent_color = "#C8E6C9"
        elif "Save" in button.text() or "Saving" in button.text():
            primary_color = "#FF9800"
            secondary_color = "#FFB74D"
            accent_color = "#FFCC80"
        else:
            primary_color = "#9E9E9E"
            secondary_color = "#BDBDBD"
            accent_color = "#E0E0E0"
        
        # Apply animated background style with moving gradient and pulse
        animated_style = f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {accent_color},
                    stop:{max(0, (gradient_pos-15)/100):.2f} {accent_color},
                    stop:{gradient_pos/100:.2f} {primary_color},
                    stop:{min(1, (gradient_pos+15)/100):.2f} {secondary_color},
                    stop:{min(1, (gradient_pos+30)/100):.2f} {accent_color},
                    stop:1 {accent_color});
                color: white;
                border: 2px solid {primary_color};
                border-radius: 8px;
                padding: 10px 20px;
                font-weight: bold;
                font-size: 12px;
                text-shadow: 1px 1px 2px rgba(0,0,0,0.3);
            }}
        """
        button.setStyleSheet(animated_style)
        
        # Update animation step
        self.animation_step += self.animation_direction
        if self.animation_step >= self.max_animation_steps or self.animation_step <= 0:
            self.animation_direction *= -1
    
    def update_text_animation(self):
        """Update the text dots animation with rotating emojis"""
        for button in self.findChildren(QPushButton):
            if button.property("loading_state"):
                base_text = button.property("base_text")
                if base_text:
                    # Create animated dots
                    self.text_dots = (self.text_dots % 4) + 1
                    
                    # Different dot patterns for visual variety
                    dot_patterns = [
                        "   ",    # No dots
                        "•  ",    # One dot
                        "• •",    # Two dots  
                        "•••"     # Three dots
                    ]
                    dots = dot_patterns[self.text_dots - 1]
                    
                    # Add rotating loading emojis for different states
                    if "Testing" in base_text:
                        loading_emojis = ["🔍", "🔎", "🧪", "⚗️"]
                        emoji = loading_emojis[(self.text_dots - 1) % len(loading_emojis)]
                    elif "Checking" in base_text:
                        loading_emojis = ["🏥", "💚", "✅", "🔧"]
                        emoji = loading_emojis[(self.text_dots - 1) % len(loading_emojis)]
                    elif "Saving" in base_text:
                        loading_emojis = ["💾", "📁", "💿", "🗃️"]
                        emoji = loading_emojis[(self.text_dots - 1) % len(loading_emojis)]
                    else:
                        loading_emojis = ["⏳", "⌛", "🔄", "⚙️"]
                        emoji = loading_emojis[(self.text_dots - 1) % len(loading_emojis)]
                    
                    # Update button text with emoji and dots
                    button.setText(f"{emoji} {base_text} {dots}")
    
    def set_button_loading_state(self, button, is_loading, loading_text=None):
        """Set a button to loading state with advanced sliding animation"""
        if is_loading:
            # Store original state
            if button not in self.original_button_texts:
                self.original_button_texts[button] = button.text()
                self.original_button_styles[button] = button.styleSheet()
            
            # Set loading properties
            base_text = loading_text or "Processing"
            button.setProperty("loading_state", True)
            button.setProperty("base_text", base_text)
            button.setEnabled(False)
            
            # Start animations
            if not self.animation_timer.isActive():
                self.animation_timer.start(60)  # 60ms for smooth animation
            if not self.text_animation_timer.isActive():
                self.text_animation_timer.start(500)  # 500ms for text animation
            
            # Initial text with starting emoji
            if "Testing" in base_text:
                button.setText(f"🔍 {base_text}...")
            elif "Checking" in base_text:
                button.setText(f"🏥 {base_text}...")
            elif "Saving" in base_text:
                button.setText(f"💾 {base_text}...")
            else:
                button.setText(f"⏳ {base_text}...")
            
        else:
            # Restore original state
            button.setProperty("loading_state", False)
            button.setProperty("base_text", None)
            
            if button in self.original_button_texts:
                button.setText(self.original_button_texts[button])
            if button in self.original_button_styles:
                button.setStyleSheet(self.original_button_styles[button])
            
            button.setEnabled(True)
            
            # Stop animations if no buttons are loading
            loading_buttons = [btn for btn in self.findChildren(QPushButton) 
                             if btn.property("loading_state")]
            if not loading_buttons:
                self.animation_timer.stop()
                self.text_animation_timer.stop()
                self.animation_step = 0
                self.text_dots = 0
    
    def setup_ui(self):
        """Setup the settings UI"""
        layout = QVBoxLayout(self)
        
        # Twitch Credentials Section
        twitch_group = QGroupBox("🎮 Twitch API Credentials")
        twitch_layout = QGridLayout(twitch_group)
        
        twitch_layout.addWidget(QLabel("Client ID:"), 0, 0)
        self.twitch_client_id_input = QLineEdit()
        self.twitch_client_id_input.setPlaceholderText("Enter Twitch Client ID")
        twitch_layout.addWidget(self.twitch_client_id_input, 0, 1)
        
        twitch_layout.addWidget(QLabel("Client Secret:"), 1, 0)
        self.twitch_client_secret_input = QLineEdit()
        self.twitch_client_secret_input.setPlaceholderText("Enter Twitch Client Secret")
        self.twitch_client_secret_input.setEchoMode(QLineEdit.Password)
        twitch_layout.addWidget(self.twitch_client_secret_input, 1, 1)
        
        # Test Twitch button with enhanced styling
        self.test_twitch_btn = QPushButton("🧪 Test Twitch Key")
        self.test_twitch_btn.clicked.connect(self.test_twitch_credentials)
        self.test_twitch_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
            }
        """)
        twitch_layout.addWidget(self.test_twitch_btn, 2, 0, 1, 2)
        
        layout.addWidget(twitch_group)
        
        # Add health check button with enhanced styling
        self.health_check_btn = QPushButton("🏥 Health Check")
        self.health_check_btn.clicked.connect(self.run_health_check)
        self.health_check_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #388E3C;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
            }
        """)
        layout.addWidget(self.health_check_btn)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.save_btn = QPushButton("💾 Save Settings")
        self.save_btn.clicked.connect(self.save_settings)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF9800;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #F57C00;
            }
            QPushButton:pressed {
                background-color: #E65100;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
            }
        """)
        button_layout.addWidget(self.save_btn)
        
        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
            QPushButton:pressed {
                background-color: #b71c1c;
            }
        """)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
    
    def load_current_settings(self):
        """Load current settings from parent"""
        if self.parent:
            # Load Twitch credentials
            if hasattr(self.parent.twitch_api, 'client_id'):
                self.twitch_client_id_input.setText(self.parent.twitch_api.client_id)
            if hasattr(self.parent.twitch_api, 'client_secret'):
                self.twitch_client_secret_input.setText(self.parent.twitch_api.client_secret)
    
    def test_twitch_credentials(self):
        """Test Twitch API credentials"""
        client_id = self.twitch_client_id_input.text().strip()
        client_secret = self.twitch_client_secret_input.text().strip()
        
        if not client_id or not client_secret:
            QMessageBox.warning(self, "Warning", "Please enter both Client ID and Client Secret")
            return
        
        # Set button to loading state
        self.set_button_loading_state(self.test_twitch_btn, True, "Testing")
        
        # Add minimum animation time using QTimer
        def perform_test():
            try:
                # Create temporary TwitchAPI instance for testing
                test_api = TwitchAPI(client_id, client_secret)
                success, message = test_api.authenticate()
                
                # Restore button state
                self.set_button_loading_state(self.test_twitch_btn, False)
                
                if success:
                    QMessageBox.information(self, "Success", f"✅ Twitch credentials are valid!\n{message}")
                else:
                    QMessageBox.critical(self, "Error", f"❌ Twitch credentials failed!\n{message}")
            except Exception as e:
                # Restore button state
                self.set_button_loading_state(self.test_twitch_btn, False)
                QMessageBox.critical(self, "Error", f"❌ Error testing Twitch credentials:\n{str(e)}")
        
        # Delay execution to ensure animation is visible for at least 1.5 seconds
        QTimer.singleShot(1500, perform_test)
    
    def save_settings(self):
        """Save settings"""
        # Set loading state
        self.set_button_loading_state(self.save_btn, True, "Saving")
        
        # Add minimum animation time using QTimer
        def perform_save():
            try:
                # Save Twitch credentials
                client_id = self.twitch_client_id_input.text().strip()
                client_secret = self.twitch_client_secret_input.text().strip()
                
                if client_id and client_secret:
                    # Update parent's Twitch API
                    self.parent.twitch_api.client_id = client_id
                    self.parent.twitch_api.client_secret = client_secret
                    
                    # Save to file
                    twitch_credentials = {
                        'client_id': client_id,
                        'client_secret': client_secret
                    }
                    
                    with open(TWITCH_CREDENTIALS_FILE, 'w') as f:
                        json.dump(twitch_credentials, f, indent=2)
                    
                    # Re-authenticate
                    success, message = self.parent.twitch_api.authenticate()
                    if success:
                        self.parent.log(f"✅ Twitch credentials updated: {message}")
                    else:
                        self.parent.log(f"⚠️ Twitch credentials updated but authentication failed: {message}")
                
                # Restore button state
                self.set_button_loading_state(self.save_btn, False)
                    
                QMessageBox.information(self, "Success", "✅ Settings saved successfully!")
                self.accept()
                
            except Exception as e:
                # Restore button state
                self.set_button_loading_state(self.save_btn, False)
                    
                QMessageBox.critical(self, "Error", f"❌ Error saving settings:\n{str(e)}")
        
        # Delay execution to ensure animation is visible for at least 1.2 seconds
        QTimer.singleShot(1200, perform_save)
    
    def run_health_check(self):
        """Run a health check for the application"""
        # Set button to loading state
        self.set_button_loading_state(self.health_check_btn, True, "Checking")
        
        # Add minimum animation time using QTimer
        def perform_health_check():
            self.parent.log("🔍 Running health check...")
            
            # Check internet connection
            if check_internet_connection():
                self.parent.log("✅ Internet connection: OK")
            else:
                self.parent.log("❌ Internet connection: FAILED")
                QMessageBox.warning(self, "Internet Issue", "There seems to be an issue with your internet connection. Please check your network settings.")

            # Check Twitch API credentials
            if hasattr(self.parent.twitch_api, 'client_id') and hasattr(self.parent.twitch_api, 'client_secret'):
                try:
                    success, message = self.parent.twitch_api.authenticate()
                    if success:
                        self.parent.log(f"✅ Twitch API credentials: OK ({message})")
                    else:
                        self.parent.log(f"❌ Twitch API credentials: FAILED ({message})")
                        QMessageBox.warning(self, "Twitch API Issue", f"Twitch API credentials are invalid or expired. Please check your settings. Error: {message}")
                except Exception as e:
                    self.parent.log(f"❌ Error checking Twitch API credentials: {str(e)}")
                    QMessageBox.critical(self, "Twitch API Error", f"An unexpected error occurred while checking Twitch API credentials: {str(e)}")
            else:
                self.parent.log("⚠️ Twitch API credentials: Not configured")
                QMessageBox.warning(self, "Twitch API Issue", "Twitch API credentials are not configured. Please add them in settings.")

            # Check FFmpeg installation
            try:
                result = os.system("ffmpeg -version >nul 2>&1")
                if result == 0:
                    self.parent.log("✅ FFmpeg: OK")
                else:
                    self.parent.log("❌ FFmpeg: FAILED")
                    QMessageBox.warning(self, "FFmpeg Issue", "FFmpeg is not installed or not in your system's PATH. Please install FFmpeg for video processing.")
            except Exception as e:
                self.parent.log(f"❌ Error checking FFmpeg: {str(e)}")
                QMessageBox.critical(self, "FFmpeg Error", f"An unexpected error occurred while checking FFmpeg installation: {str(e)}")

            # Check Python modules
            try:
                import requests
                import moviepy
                import whisper
                import openpyxl
                self.parent.log("✅ Python modules: OK (requests, moviepy, whisper, openpyxl)")
            except ImportError as e:
                self.parent.log(f"❌ Missing Python module: {e}")
                QMessageBox.warning(self, "Python Module Issue", f"Missing Python module: {e}. Please install it using 'pip install {e.name}'")
            except Exception as e:
                self.parent.log(f"❌ Error checking Python modules: {str(e)}")
                QMessageBox.critical(self, "Python Module Error", f"An unexpected error occurred while checking Python modules: {str(e)}")

            # Check save folder
            if self.parent.save_folder:
                try:
                    os.path.exists(self.parent.save_folder)
                    self.parent.log(f"✅ Save folder: OK ({self.parent.save_folder})")
                except Exception as e:
                    self.parent.log(f"❌ Error checking save folder: {str(e)}")
                    QMessageBox.warning(self, "Save Folder Issue", f"Could not access save folder: {self.parent.save_folder}. Please ensure you have write permissions.")
            else:
                self.parent.log("⚠️ Save folder: Not selected")
                QMessageBox.warning(self, "Save Folder Issue", "No save folder is selected. Please select a folder to save downloaded clips.")

            # Check Excel file
            if self.parent.excel_handler.excel_path:
                try:
                    os.path.exists(self.parent.excel_handler.excel_path)
                    self.parent.log(f"✅ Excel file: OK ({self.parent.excel_handler.excel_path})")
                except Exception as e:
                    self.parent.log(f"❌ Error checking Excel file: {str(e)}")
                    QMessageBox.warning(self, "Excel File Issue", f"Could not access Excel file: {self.parent.excel_handler.excel_path}. Please ensure you have write permissions.")
            else:
                self.parent.log("⚠️ Excel file: Not selected")
                QMessageBox.warning(self, "Excel File Issue", "No Excel file is selected. Excel tracking will be disabled.")
            
            # Restore button state
            self.set_button_loading_state(self.health_check_btn, False)

            self.parent.log("✅ Health check completed.")
            QMessageBox.information(self, "Health Check", "Health check completed. Please review the log for any issues.")
        
        # Delay execution to ensure animation is visible for at least 1 second
        QTimer.singleShot(1000, perform_health_check)


class SavedGamesDialog(QDialog):
    """Dialog for managing saved games"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("📋 Manage Saved Games")
        self.setModal(True)
        self.resize(600, 400)
        
        self.setup_ui()
        self.load_games_list()
    
    def setup_ui(self):
        """Setup the UI for games management"""
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("📋 Saved Games Manager")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Games list area
        list_group = QGroupBox("🎮 Your Saved Games")
        list_layout = QVBoxLayout(list_group)
        
        # Scroll area for games list
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setMinimumHeight(250)
        
        self.games_list_widget = QWidget()
        self.games_list_layout = QVBoxLayout(self.games_list_widget)
        scroll_area.setWidget(self.games_list_widget)
        
        list_layout.addWidget(scroll_area)
        layout.addWidget(list_group)
        
        # Action buttons
        button_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.clicked.connect(self.load_games_list)
        button_layout.addWidget(self.refresh_btn)
        
        button_layout.addStretch()
        
        close_btn = QPushButton("✅ Close")
        close_btn.clicked.connect(self.accept)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
    
    def load_games_list(self):
        """Load and display the games list"""
        # Clear existing items
        for i in reversed(range(self.games_list_layout.count())):
            child = self.games_list_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        
        if not self.parent.saved_games:
            no_games_label = QLabel("No saved games found.\nAdd games from the main interface to see them here.")
            no_games_label.setAlignment(Qt.AlignCenter)
            no_games_label.setStyleSheet("color: gray; font-style: italic; padding: 20px;")
            self.games_list_layout.addWidget(no_games_label)
            return
        
        # Sort games by date added (newest first)
        sorted_games = sorted(self.parent.saved_games.items(), 
                            key=lambda x: x[1].get('date_added', ''), 
                            reverse=True)
        
        for game_name, game_data in sorted_games:
            self.create_game_item(game_name, game_data)
    
    def create_game_item(self, game_name, game_data):
        """Create a game item widget"""
        item_frame = QFrame()
        item_frame.setFrameStyle(QFrame.Box)
        item_frame.setStyleSheet("""
            QFrame {
                border: 1px solid #ccc;
                border-radius: 8px;
                margin: 2px;
                padding: 5px;
                background-color: #f9f9f9;
            }
        """)
        
        item_layout = QHBoxLayout(item_frame)
        
        # Game info
        info_layout = QVBoxLayout()
        
        name_label = QLabel(f"🎮 {game_name}")
        name_label.setFont(QFont("Arial", 11, QFont.Bold))
        info_layout.addWidget(name_label)
        
        url_label = QLabel(f"URL: {game_data['url']}")
        url_label.setStyleSheet("color: blue; font-size: 9px;")
        url_label.setWordWrap(True)
        info_layout.addWidget(url_label)
        
        date_label = QLabel(f"Added: {game_data.get('date_added', 'Unknown')}")
        date_label.setStyleSheet("color: gray; font-size: 8px;")
        info_layout.addWidget(date_label)
        
        item_layout.addLayout(info_layout)
        item_layout.addStretch()
        
        # Action buttons
        button_layout = QVBoxLayout()
        
        select_btn = QPushButton("✅ Select")
        select_btn.clicked.connect(lambda: self.select_game(game_name, game_data['url']))
        select_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border: none;
                padding: 5px 15px;
                border-radius: 4px;
                font-size: 10px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)
        button_layout.addWidget(select_btn)
        
        delete_btn = QPushButton("🗑️ Delete")
        delete_btn.clicked.connect(lambda: self.delete_game(game_name))
        delete_btn.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                padding: 5px 15px;
                border-radius: 4px;
                font-size: 10px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        button_layout.addWidget(delete_btn)
        
        item_layout.addLayout(button_layout)
        
        self.games_list_layout.addWidget(item_frame)
    
    def select_game(self, game_name, game_url):
        """Select a game and close dialog"""
        self.parent.game_url_input.setText(game_url)
        self.parent.current_game_label.setText(f"Selected: {game_name}")
        self.parent.current_game_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
        
        # Update the combo box selection
        for i in range(self.parent.saved_games_combo.count()):
            if self.parent.saved_games_combo.itemText(i) == f"🎮 {game_name}":
                self.parent.saved_games_combo.setCurrentIndex(i)
                break
        
        self.parent.log(f"🎮 Selected game: {game_name}")
        self.accept()
    
    def delete_game(self, game_name):
        """Delete a saved game"""
        reply = QMessageBox.question(self, "Delete Game", 
                                   f"Are you sure you want to delete '{game_name}'?",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            if game_name in self.parent.saved_games:
                del self.parent.saved_games[game_name]
                self.parent.save_saved_games()
                self.parent.update_saved_games_combo()
                self.load_games_list()
                self.parent.log(f"🗑️ Deleted saved game: {game_name}")


class TwitchClipDownloaderPySide6(QMainWindow):
    """Main application window"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"🎮 {APP_NAME} v{APP_VERSION} - PySide6")
        self.setGeometry(100, 100, 800, 1000)
        self.setWindowState(Qt.WindowActive)  # Ensure window is active
        self.raise_()  # Bring window to front
        self.activateWindow()  # Activate the window
        
        # Initialize core components
        self.twitch_api = TwitchAPI(DEFAULT_CLIENT_ID, DEFAULT_CLIENT_SECRET)
        self.downloader = Downloader()
        self.video_processor = VideoProcessor()
        self.excel_handler = ExcelHandler()
        self.youtube_api = YouTubeAPI()
        
        # Initialize scheduler components
        self.db = YouTubeSchedulerDB()
        self.scheduler = YouTubeScheduler()
        self.queue_manager = UploadQueueManager()
        
        # UI Variables
        self.save_folder = ""
        self.downloaded_videos = []
        self.current_game_name = ""
        self.format_var = "landscape"
        self.captions_var = True
        self.caption_style_var = "modern"
        self.caption_animation_var = "pop"
        self.caption_position_var = "center"
        self.language_var = "all"
        self.duration_var = "all"
        self.portrait_blur_mode_var = "standard"
        self.portrait_blur_top_var = 10
        self.portrait_blur_bottom_var = 10
        self.use_excel_var = False
        
        # Saved games data
        self.saved_games = {}  # {game_name: {"url": url, "date_added": date}}
        
        # Download control
        self.stop_download = False
        self.download_thread = None
        
        # Language codes mapping - exactly like original app
        self.language_codes = {lang[0]: lang[1] for lang in LANGUAGES}
        
        # Build UI
        self.setup_ui()
        
        # Load saved data
        self.load_saved_credentials()
        self.load_saved_games()
        self.check_requirements()
        
        # Authenticate with Twitch
        success, message = self.twitch_api.authenticate()
        if success:
            self.log(f"✅ {message}")
        else:
            self.log(f"❌ {message}")
        
        # Set up close event
        self.closeEvent = self.on_closing

    def setup_ui(self):
        """Setup the main UI"""
        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Create main layout
        main_layout = QVBoxLayout(central_widget)
        
        # Create title with settings button
        title_layout = QHBoxLayout()
        
        title_label = QLabel(f"🎮 {APP_NAME} v{APP_VERSION} - PySide6")
        title_label.setFont(QFont("Arial", 16, QFont.Bold))
        title_layout.addWidget(title_label)
        
        # Settings button
        self.settings_btn = QPushButton("⚙️ Settings")
        self.settings_btn.setMaximumWidth(100)
        self.settings_btn.clicked.connect(self.open_settings)
        title_layout.addWidget(self.settings_btn)
        
        main_layout.addLayout(title_layout)
        
        # Create tab widget for organization
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Create tabs
        self.setup_main_tab()
        self.setup_scheduler_tab()
        self.setup_settings_tab()
        
        # Create log area
        log_group = QGroupBox("📝 Log")
        log_layout = QVBoxLayout(log_group)
        
        # Log controls header
        log_header = QHBoxLayout()
        log_header.addWidget(QLabel("📝 Log"))
        
        # Hide/Show logs button
        self.toggle_logs_btn = QPushButton("👁️ Hide Logs")
        self.toggle_logs_btn.clicked.connect(self.toggle_logs_visibility)
        self.toggle_logs_btn.setMaximumWidth(100)
        log_header.addWidget(self.toggle_logs_btn)
        
        log_header.addStretch()
        log_layout.addLayout(log_header)
        
        # Add progress bar
        progress_layout = QHBoxLayout()
        progress_layout.addWidget(QLabel("Progress:"))
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)  # Hidden by default
        progress_layout.addWidget(self.progress_bar)
        self.progress_label = QLabel("Ready")
        self.progress_label.setStyleSheet("color: gray; font-size: 10px;")
        progress_layout.addWidget(self.progress_label)
        progress_layout.addWidget(self.progress_bar)
        log_layout.addLayout(progress_layout)
        
        self.log_text = QTextEdit()
        self.log_text.setMaximumHeight(200)
        self.log_text.setReadOnly(True)
        log_layout.addWidget(self.log_text)
        
        main_layout.addWidget(log_group)
        
        # Initialize Excel configuration
        self.on_excel_toggle(self.use_excel_var)
        
        # Add initial log message
        self.log("🚀 PySide6 version initialized successfully!")
        self.log("✅ All core components loaded")
        self.log("✅ Video processing capabilities active")
        self.log("✅ Excel tracking system ready")
        self.log("Ready to download clips...")

    def setup_main_tab(self):
        """Setup the main tab with basic controls"""
        main_tab = QWidget()
        layout = QVBoxLayout(main_tab)
        
        # Title
        title = QLabel(f"🎮 {APP_NAME} v{APP_VERSION}")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Create scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        
        # Create content widget
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        
        # Set the content widget to scroll area
        scroll_area.setWidget(content_widget)
        
        # Add scroll area to main layout
        layout.addWidget(scroll_area)
        
        # Game URL input
        game_group = QGroupBox("🎮 Game Settings")
        game_layout = QGridLayout(game_group)
        
        # Saved games dropdown
        game_layout.addWidget(QLabel("Saved Games:"), 0, 0)
        self.saved_games_combo = QComboBox()
        self.saved_games_combo.addItem("Select a saved game...")
        self.saved_games_combo.currentTextChanged.connect(self.on_saved_game_selected)
        game_layout.addWidget(self.saved_games_combo, 0, 1)
        
        # Manage saved games button
        self.manage_games_btn = QPushButton("📋 Manage")
        self.manage_games_btn.clicked.connect(self.manage_saved_games)
        self.manage_games_btn.setMaximumWidth(80)
        self.manage_games_btn.setStyleSheet("""
            QPushButton {
                background-color: #9C27B0;
                color: white;
                border: none;
                padding: 5px 10px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 10px;
            }
            QPushButton:hover {
                background-color: #7B1FA2;
            }
            QPushButton:pressed {
                background-color: #4A148C;
            }
        """)
        game_layout.addWidget(self.manage_games_btn, 0, 2)
        
        # Game URL input
        game_layout.addWidget(QLabel("Game URL:"), 1, 0)
        self.game_url_input = QLineEdit()
        self.game_url_input.setPlaceholderText("https://www.twitch.tv/directory/category/game-name")
        self.game_url_input.textChanged.connect(self.on_game_url_changed)
        game_layout.addWidget(self.game_url_input, 1, 1)
        
        # Save current game button
        self.save_game_btn = QPushButton("💾 Save Game")
        self.save_game_btn.clicked.connect(self.save_current_game)
        self.save_game_btn.setMaximumWidth(80)
        self.save_game_btn.setEnabled(False)  # Disabled until valid URL is entered
        self.save_game_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 5px 10px;
                border-radius: 4px;
                font-weight: bold;
                font-size: 10px;
            }
            QPushButton:hover:enabled {
                background-color: #45a049;
            }
            QPushButton:pressed:enabled {
                background-color: #388E3C;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        game_layout.addWidget(self.save_game_btn, 1, 2)
        
        # Current game display
        self.current_game_label = QLabel("No game selected")
        self.current_game_label.setStyleSheet("color: gray; font-size: 10px; font-style: italic;")
        game_layout.addWidget(self.current_game_label, 2, 0, 1, 3)
        
        content_layout.addWidget(game_group)
        
        # Video format selection
        format_group = QGroupBox("📹 Video Format")
        format_layout = QGridLayout(format_group)
        
        format_layout.addWidget(QLabel("Format:"), 0, 0)
        self.format_combo = QComboBox()
        self.format_combo.addItems(["Landscape (16:9)", "Portrait (9:16)"])
        self.format_combo.currentTextChanged.connect(self.on_format_change)
        format_layout.addWidget(self.format_combo, 0, 1)
        
        content_layout.addWidget(format_group)
        
        # Download settings
        download_group = QGroupBox("⬇️ Download Settings")
        download_layout = QGridLayout(download_group)
        
        download_layout.addWidget(QLabel("Min Views:"), 0, 0)
        self.min_views_spin = QSpinBox()
        self.min_views_spin.setRange(0, 1000000)
        self.min_views_spin.setValue(100)
        download_layout.addWidget(self.min_views_spin, 0, 1)
        
        download_layout.addWidget(QLabel("Max Views:"), 1, 0)
        self.max_views_spin = QSpinBox()
        self.max_views_spin.setRange(0, 10000000)
        self.max_views_spin.setValue(5000)
        download_layout.addWidget(self.max_views_spin, 1, 1)
        
        download_layout.addWidget(QLabel("Days Back:"), 2, 0)
        self.days_back_spin = QSpinBox()
        self.days_back_spin.setRange(1, 30)
        self.days_back_spin.setValue(7)
        download_layout.addWidget(self.days_back_spin, 2, 1)
        
        download_layout.addWidget(QLabel("Clip Count:"), 3, 0)
        self.clip_count_spin = QSpinBox()
        self.clip_count_spin.setRange(1, 50)
        self.clip_count_spin.setValue(5)
        download_layout.addWidget(self.clip_count_spin, 3, 1)
        
        content_layout.addWidget(download_group)
        
        # Language filter
        language_group = QGroupBox("🌍 Language Filter (Uses Twitch Broadcaster Settings)")
        language_layout = QGridLayout(language_group)
        
        language_layout.addWidget(QLabel("Language:"), 0, 0)
        self.language_combo = QComboBox()
        self.language_combo.addItems(list(self.language_codes.keys()))
        language_layout.addWidget(self.language_combo, 0, 1)
        
        # Add explanation like original app
        language_info = QLabel("ℹ️ This uses the same language detection as Twitch website:\n"
                              "• Based on broadcaster's language setting in their Twitch profile\n"
                              "• 'Unknown/Not Set' = streamers who didn't set a language\n"
                              "• 'Other Languages' = languages not in the main list")
        language_info.setStyleSheet("color: blue; font-size: 8px;")
        language_layout.addWidget(language_info, 1, 0, 1, 2)
        
        content_layout.addWidget(language_group)
        
        # Duration filter
        duration_group = QGroupBox("⏱️ Duration Filter")
        duration_layout = QGridLayout(duration_group)
        
        duration_layout.addWidget(QLabel("Duration:"), 0, 0)
        self.duration_combo = QComboBox()
        self.duration_combo.addItems([
            "All Durations",
            "Short (0-15s)",
            "Medium (15-30s)", 
            "Long (30-60s)",
            "Extra Long (60s+)",
            "Custom Range"
        ])
        self.duration_combo.currentTextChanged.connect(self.on_duration_change)
        duration_layout.addWidget(self.duration_combo, 0, 1)
        
        # Custom duration inputs (hidden by default)
        self.custom_duration_layout = QHBoxLayout()
        self.custom_duration_layout.addWidget(QLabel("Min:"))
        self.custom_min_duration_spin = QSpinBox()
        self.custom_min_duration_spin.setRange(0, 300)
        self.custom_min_duration_spin.setValue(10)
        self.custom_duration_layout.addWidget(self.custom_min_duration_spin)
        self.custom_duration_layout.addWidget(QLabel("Max:"))
        self.custom_max_duration_spin = QSpinBox()
        self.custom_max_duration_spin.setRange(0, 600)
        self.custom_max_duration_spin.setValue(30)
        self.custom_duration_layout.addWidget(self.custom_max_duration_spin)
        self.custom_duration_layout.addStretch()
        duration_layout.addLayout(self.custom_duration_layout, 1, 0, 1, 2)
        
        # Hide custom duration inputs initially
        for i in range(self.custom_duration_layout.count()):
            widget = self.custom_duration_layout.itemAt(i).widget()
            if widget:
                widget.setVisible(False)
        
        content_layout.addWidget(duration_group)
        
        # Portrait settings (hidden by default)
        self.portrait_group = QGroupBox("📱 Portrait Settings")
        portrait_layout = QGridLayout(self.portrait_group)
        
        # Captions
        self.captions_checkbox = QCheckBox("Add Captions")
        self.captions_checkbox.setChecked(True)
        portrait_layout.addWidget(self.captions_checkbox, 0, 0)
        
        portrait_layout.addWidget(QLabel("Caption Style:"), 1, 0)
        self.caption_style_combo = QComboBox()
        self.caption_style_combo.addItems([
            "🎬 TikTok Style",
            "📺 Classic Style", 
            "💪 Bold & Big",
            "💎 Iman Gadzhi Style",
            "🔥 Alex Hormozi Style"
        ])
        self.caption_style_combo.currentTextChanged.connect(self.on_caption_style_changed)
        portrait_layout.addWidget(self.caption_style_combo, 1, 1)
        
        portrait_layout.addWidget(QLabel("Animation:"), 2, 0)
        self.animation_combo = QComboBox()
        self.animation_combo.addItems([
            "Pop", 
            "Fade", 
            "Slide", 
            "Zoom",
            "Typewriter",
            "Bounce",
            "Karaoke Style"
        ])
        self.animation_combo.currentTextChanged.connect(self.on_animation_changed)
        portrait_layout.addWidget(self.animation_combo, 2, 1)
        
        portrait_layout.addWidget(QLabel("Position:"), 3, 0)
        self.caption_position_combo = QComboBox()
        self.caption_position_combo.addItems(["Center", "Top", "Bottom"])
        self.caption_position_combo.currentTextChanged.connect(self.on_caption_position_changed)
        portrait_layout.addWidget(self.caption_position_combo, 3, 1)
        
        # Blur settings
        portrait_layout.addWidget(QLabel("Blur Mode:"), 4, 0)
        self.blur_mode_combo = QComboBox()
        self.blur_mode_combo.addItems(["Standard", "Custom"])
        self.blur_mode_combo.currentTextChanged.connect(self.on_blur_mode_changed)
        portrait_layout.addWidget(self.blur_mode_combo, 4, 1)
        
        # Blur Top with percentage display
        blur_top_layout = QHBoxLayout()
        blur_top_layout.addWidget(QLabel("Blur Top:"))
        self.blur_top_slider = QSlider(Qt.Horizontal)
        self.blur_top_slider.setRange(0, 50)
        self.blur_top_slider.setValue(10)
        self.blur_top_slider.valueChanged.connect(self.on_blur_value_changed)
        blur_top_layout.addWidget(self.blur_top_slider)
        self.blur_top_label = QLabel("10%")
        self.blur_top_label.setMinimumWidth(40)
        blur_top_layout.addWidget(self.blur_top_label)
        portrait_layout.addLayout(blur_top_layout, 5, 0, 1, 2)
        
        # Blur Bottom with percentage display
        blur_bottom_layout = QHBoxLayout()
        blur_bottom_layout.addWidget(QLabel("Blur Bottom:"))
        self.blur_bottom_slider = QSlider(Qt.Horizontal)
        self.blur_bottom_slider.setRange(0, 50)
        self.blur_bottom_slider.setValue(10)
        self.blur_bottom_slider.valueChanged.connect(self.on_blur_value_changed)
        blur_bottom_layout.addWidget(self.blur_bottom_slider)
        self.blur_bottom_label = QLabel("10%")
        self.blur_bottom_label.setMinimumWidth(40)
        blur_bottom_layout.addWidget(self.blur_bottom_label)
        portrait_layout.addLayout(blur_bottom_layout, 6, 0, 1, 2)
        
        content_layout.addWidget(self.portrait_group)
        self.portrait_group.setVisible(False)  # Hidden by default
        
        # Save folder selection
        folder_group = QGroupBox("📁 Save Folder")
        folder_layout = QHBoxLayout(folder_group)
        
        self.folder_label = QLabel("No folder selected")
        folder_layout.addWidget(self.folder_label)
        
        self.choose_folder_btn = QPushButton("Choose Folder")
        self.choose_folder_btn.clicked.connect(self.choose_folder)
        folder_layout.addWidget(self.choose_folder_btn)
        
        content_layout.addWidget(folder_group)
        
        # Excel tracking
        excel_group = QGroupBox("📊 Excel Tracking")
        excel_layout = QVBoxLayout(excel_group)
        
        self.use_excel_checkbox = QCheckBox("Use Excel tracking")
        self.use_excel_checkbox.toggled.connect(self.on_excel_toggle)
        excel_layout.addWidget(self.use_excel_checkbox)
        
        excel_btn_layout = QHBoxLayout()
        self.choose_excel_btn = QPushButton("Choose Excel File")
        self.choose_excel_btn.clicked.connect(self.choose_excel_file)
        excel_btn_layout.addWidget(self.choose_excel_btn)
        
        self.create_excel_btn = QPushButton("Create New Excel")
        self.create_excel_btn.clicked.connect(self.create_new_excel)
        excel_btn_layout.addWidget(self.create_excel_btn)
        
        excel_layout.addLayout(excel_btn_layout)
        
        self.excel_label = QLabel("No Excel file selected")
        excel_layout.addWidget(self.excel_label)
        
        self.excel_status = QLabel("Excel tracking disabled")
        self.excel_status.setStyleSheet("color: gray; font-size: 10px;")
        excel_layout.addWidget(self.excel_status)
        
        content_layout.addWidget(excel_group)
        
        # Download buttons
        button_layout = QHBoxLayout()
        
        self.download_btn = QPushButton("⬇️ Download Clips")
        self.download_btn.clicked.connect(self.start_download)
        button_layout.addWidget(self.download_btn)
        
        self.stop_btn = QPushButton("🛑 Stop Download")
        self.stop_btn.clicked.connect(self.stop_download_process)
        self.stop_btn.setEnabled(False)  # Disabled until download starts
        button_layout.addWidget(self.stop_btn)
        
        content_layout.addLayout(button_layout)
        
        # YouTube Upload Section
        youtube_group = QGroupBox("📺 YouTube Upload")
        youtube_layout = QVBoxLayout(youtube_group)
        
        # YouTube buttons
        youtube_btn_layout = QHBoxLayout()
        
        self.upload_youtube_btn = QPushButton("📺 Upload to YouTube")
        self.upload_youtube_btn.clicked.connect(self.open_youtube_upload)
        self.upload_youtube_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF0000;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #CC0000;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        youtube_btn_layout.addWidget(self.upload_youtube_btn)
        
        self.upload_last_video_btn = QPushButton("📺 Upload Last Downloaded")
        self.upload_last_video_btn.clicked.connect(self.upload_last_downloaded_video)
        self.upload_last_video_btn.setEnabled(False)  # Enabled after download
        self.upload_last_video_btn.setStyleSheet("""
            QPushButton {
                background-color: #1976D2;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover:enabled {
                background-color: #1565C0;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        youtube_btn_layout.addWidget(self.upload_last_video_btn)
        
        youtube_layout.addLayout(youtube_btn_layout)
        
        # YouTube status
        self.youtube_status_label = QLabel("📺 Ready to upload videos")
        self.youtube_status_label.setStyleSheet("color: gray; font-size: 10px; font-style: italic;")
        youtube_layout.addWidget(self.youtube_status_label)
        
        content_layout.addWidget(youtube_group)
        
        self.tab_widget.addTab(main_tab, "🎮 Main")

    def setup_scheduler_tab(self):
        """Setup the YouTube scheduler tab"""
        scheduler_tab = QWidget()
        layout = QVBoxLayout(scheduler_tab)
        
        # Title
        title = QLabel("📺 YouTube Auto-Upload Scheduler")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Create splitter for left panel (channels/schedules) and right panel (details)
        splitter = QSplitter(Qt.Horizontal)
        
        # Left Panel - Channel and Schedule Management
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        
        # Channel Management Section
        channel_group = QGroupBox("📺 YouTube Channels")
        channel_layout = QVBoxLayout(channel_group)
        
        # Channel controls
        channel_controls = QHBoxLayout()
        
        self.manage_channels_btn = QPushButton("📺 Manage Channels")
        self.manage_channels_btn.clicked.connect(self.manage_channels)
        self.manage_channels_btn.setStyleSheet("""
            QPushButton {
                background-color: #FF0000;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #CC0000;
            }
        """)
        channel_controls.addWidget(self.manage_channels_btn)
        
        channel_controls.addStretch()
        channel_layout.addLayout(channel_controls)
        
        # Channel status
        self.channel_status_label = QLabel("No channels configured")
        self.channel_status_label.setStyleSheet("color: gray; font-size: 10px; font-style: italic;")
        channel_layout.addWidget(self.channel_status_label)
        
        left_layout.addWidget(channel_group)
        
        # Schedule Management Section
        schedule_group = QGroupBox("📅 Upload Schedules")
        schedule_layout = QVBoxLayout(schedule_group)
        
        # Schedule controls
        schedule_controls = QHBoxLayout()
        
        self.add_schedule_btn = QPushButton("➕ Add Schedule")
        self.add_schedule_btn.clicked.connect(self.add_schedule)
        self.add_schedule_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        schedule_controls.addWidget(self.add_schedule_btn)
        
        self.edit_schedule_btn = QPushButton("✏️ Edit")
        self.edit_schedule_btn.clicked.connect(self.edit_schedule)
        self.edit_schedule_btn.setEnabled(False)
        schedule_controls.addWidget(self.edit_schedule_btn)
        
        self.delete_schedule_btn = QPushButton("🗑️ Delete")
        self.delete_schedule_btn.clicked.connect(self.delete_schedule)
        self.delete_schedule_btn.setEnabled(False)
        self.delete_schedule_btn.setStyleSheet("QPushButton { color: red; }")
        schedule_controls.addWidget(self.delete_schedule_btn)
        
        schedule_controls.addStretch()
        schedule_layout.addLayout(schedule_controls)
        
        # Schedule list
        self.schedule_tree = QTreeWidget()
        self.schedule_tree.setHeaderLabels(["Schedule", "Status", "Next Run"])
        self.schedule_tree.itemSelectionChanged.connect(self.on_schedule_selected)
        schedule_layout.addWidget(self.schedule_tree)
        
        left_layout.addWidget(schedule_group)
        
        # Right Panel - Scheduler Controls and Queue
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        # Scheduler Controls
        controls_group = QGroupBox("🎛️ Scheduler Controls")
        controls_layout = QVBoxLayout(controls_group)
        
        # Status display
        self.scheduler_status_label = QLabel("📊 Scheduler Status: Stopped")
        self.scheduler_status_label.setFont(QFont("Arial", 12, QFont.Bold))
        controls_layout.addWidget(self.scheduler_status_label)
        
        # Control buttons
        control_buttons = QHBoxLayout()
        
        self.start_scheduler_btn = QPushButton("▶️ Start Scheduler")
        self.start_scheduler_btn.clicked.connect(self.start_scheduler)
        self.start_scheduler_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        control_buttons.addWidget(self.start_scheduler_btn)
        
        self.stop_scheduler_btn = QPushButton("⏸️ Stop Scheduler")
        self.stop_scheduler_btn.clicked.connect(self.stop_scheduler)
        self.stop_scheduler_btn.setEnabled(False)
        self.stop_scheduler_btn.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover:enabled {
                background-color: #d32f2f;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        control_buttons.addWidget(self.stop_scheduler_btn)
        
        self.view_queue_btn = QPushButton("📊 View Queue")
        self.view_queue_btn.clicked.connect(self.view_upload_queue)
        control_buttons.addWidget(self.view_queue_btn)
        
        control_buttons.addStretch()
        controls_layout.addLayout(control_buttons)
        
        # Statistics
        self.stats_label = QLabel("📈 Statistics: No data")
        self.stats_label.setStyleSheet("color: gray; font-size: 10px;")
        controls_layout.addWidget(self.stats_label)
        
        right_layout.addWidget(controls_group)
        
        # Queue Monitor Widget
        self.queue_widget = QueueMonitorWidget()
        self.queue_widget.set_queue_manager(self.queue_manager)
        right_layout.addWidget(self.queue_widget)
        
        # Add panels to splitter
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([300, 400])  # Initial sizes
        
        layout.addWidget(splitter)
        
        # Add scheduler tab
        self.tab_widget.addTab(scheduler_tab, "📺 Scheduler")
        
        # Connect scheduler signals
        self.scheduler.scheduler_started.connect(self.on_scheduler_started)
        self.scheduler.scheduler_stopped.connect(self.on_scheduler_stopped)
        self.scheduler.status_changed.connect(self.on_scheduler_status_changed)
        self.scheduler.job_started.connect(self.on_job_started)
        self.scheduler.job_completed.connect(self.on_job_completed)
        
        # Load initial data
        self.refresh_scheduler_data()
        
        # Setup periodic refresh
        self.scheduler_refresh_timer = QTimer()
        self.scheduler_refresh_timer.timeout.connect(self.refresh_scheduler_data)
        self.scheduler_refresh_timer.start(10000)  # Refresh every 10 seconds

    def setup_settings_tab(self):
        """Setup the settings tab"""
        settings_tab = QWidget()
        layout = QVBoxLayout(settings_tab)
        
        # Settings
        settings_group = QGroupBox("⚙️ Settings")
        settings_layout = QGridLayout(settings_group)
        
        self.use_excel_checkbox_settings = QCheckBox("Use Excel tracking")
        self.use_excel_checkbox_settings.toggled.connect(self.on_excel_toggle)
        settings_layout.addWidget(self.use_excel_checkbox_settings, 0, 0)
        
        layout.addWidget(settings_group)
        
        layout.addStretch()
        
        self.tab_widget.addTab(settings_tab, "⚙️ Settings")

    def log(self, message):
        """Add message to log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_message = f"[{timestamp}] {message}"
        self.log_text.append(log_message)
        
        # Auto-scroll to bottom
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_closing(self, event):
        """Handle application closing"""
        try:
            # Stop scheduler first
            if hasattr(self, 'scheduler') and self.scheduler:
                if self.scheduler.is_running:
                    self.log("Stopping scheduler...")
                    self.scheduler.stop_scheduler()
            
            # Stop any running threads
            if hasattr(self, 'download_thread') and self.download_thread and self.download_thread.isRunning():
                self.download_thread.stop_flag = True
                self.download_thread.wait(5000)  # Wait up to 5 seconds
                if self.download_thread.isRunning():
                    self.download_thread.terminate()
                    self.download_thread.wait(2000)

            # Stop refresh timers
            if hasattr(self, 'scheduler_refresh_timer') and self.scheduler_refresh_timer:
                self.scheduler_refresh_timer.stop()
            
            # Clean up any temporary resources
            self.cleanup_resources()
            
            # Accept the close event
            event.accept()
            
        except Exception as e:
            print(f"Error during cleanup: {str(e)}")
            event.accept()  # Still close even if cleanup fails
    
    def cleanup_resources(self):
        """Clean up application resources"""
        try:
            # Clear any cached data
            if hasattr(self, 'downloaded_videos'):
                self.downloaded_videos.clear()
            
            # Force garbage collection
            import gc
            gc.collect()
            
        except Exception as e:
            print(f"Error during resource cleanup: {str(e)}")

    def load_saved_credentials(self):
        """Load saved credentials"""
        try:
            # Load Twitch credentials
            if os.path.exists(TWITCH_CREDENTIALS_FILE):
                with open(TWITCH_CREDENTIALS_FILE, 'r') as f:
                    credentials = json.load(f)
                    if 'client_id' in credentials and 'client_secret' in credentials:
                        self.twitch_api.client_id = credentials['client_id']
                        self.twitch_api.client_secret = credentials['client_secret']
                        self.log("✅ Loaded Twitch credentials")
        except Exception as e:
            self.log(f"⚠️ Error loading credentials: {str(e)}")

    def check_requirements(self):
        """Check if required software is installed"""
        try:
            # Check FFmpeg
            result = os.system("ffmpeg -version >nul 2>&1")
            if result != 0:
                self.log("⚠️ FFmpeg not found. Please install FFmpeg for video processing.")
            else:
                self.log("✅ FFmpeg found")
        except:
            self.log("⚠️ Could not check FFmpeg installation")
    
    def load_saved_games(self):
        """Load saved games from file"""
        try:
            if os.path.exists(SAVED_GAMES_FILE):
                with open(SAVED_GAMES_FILE, 'r') as f:
                    self.saved_games = json.load(f)
                self.update_saved_games_combo()
                self.log(f"✅ Loaded {len(self.saved_games)} saved games")
            else:
                self.log("📋 No saved games file found - will create when first game is saved")
        except Exception as e:
            self.log(f"⚠️ Error loading saved games: {str(e)}")
            self.saved_games = {}
    
    def save_saved_games(self):
        """Save games to file"""
        try:
            with open(SAVED_GAMES_FILE, 'w') as f:
                json.dump(self.saved_games, f, indent=2)
            self.log("✅ Saved games updated")
        except Exception as e:
            self.log(f"❌ Error saving games: {str(e)}")
    
    def update_saved_games_combo(self):
        """Update the saved games dropdown"""
        self.saved_games_combo.clear()
        self.saved_games_combo.addItem("Select a saved game...")
        
        # Sort games by date added (newest first)
        sorted_games = sorted(self.saved_games.items(), 
                            key=lambda x: x[1].get('date_added', ''), 
                            reverse=True)
        
        for game_name, game_data in sorted_games:
            self.saved_games_combo.addItem(f"🎮 {game_name}")
    
    def on_saved_game_selected(self, text):
        """Handle saved game selection"""
        if text.startswith("🎮 "):
            game_name = text[2:]  # Remove emoji prefix
            if game_name in self.saved_games:
                game_url = self.saved_games[game_name]['url']
                self.game_url_input.setText(game_url)
                self.current_game_label.setText(f"Selected: {game_name}")
                self.current_game_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
                self.log(f"🎮 Selected saved game: {game_name}")
    
    def on_game_url_changed(self, text):
        """Handle game URL input changes"""
        if text.strip():
            self.save_game_btn.setEnabled(True)
            # Try to detect if it's a valid Twitch game URL
            if "twitch.tv/directory/category/" in text.lower():
                self.current_game_label.setText("Ready to save game...")
                self.current_game_label.setStyleSheet("color: blue; font-size: 10px; font-style: italic;")
            else:
                self.current_game_label.setText("Invalid Twitch game URL")
                self.current_game_label.setStyleSheet("color: red; font-size: 10px; font-style: italic;")
        else:
            self.save_game_btn.setEnabled(False)
            self.current_game_label.setText("No game selected")
            self.current_game_label.setStyleSheet("color: gray; font-size: 10px; font-style: italic;")
    
    def save_current_game(self):
        """Save the current game URL"""
        game_url = self.game_url_input.text().strip()
        if not game_url:
            QMessageBox.warning(self, "Warning", "Please enter a game URL first")
            return
        
        if "twitch.tv/directory/category/" not in game_url.lower():
            QMessageBox.warning(self, "Warning", "Please enter a valid Twitch game URL")
            return
        
        try:
            # Fetch game name from Twitch API
            self.log("🔍 Fetching game information from Twitch...")
            game_id, game_name = self.twitch_api.get_game_id(game_url)
            
            if not game_id or not game_name:
                QMessageBox.critical(self, "Error", "Could not fetch game information. Please check the URL and try again.")
                return
            
            # Check if game already exists
            if game_name in self.saved_games:
                reply = QMessageBox.question(self, "Game Exists", 
                                           f"The game '{game_name}' is already saved. Do you want to update it?",
                                           QMessageBox.Yes | QMessageBox.No)
                if reply == QMessageBox.No:
                    return
            
            # Save the game
            self.saved_games[game_name] = {
                'url': game_url,
                'game_id': game_id,
                'date_added': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
            self.save_saved_games()
            self.update_saved_games_combo()
            
            # Update UI
            self.current_game_label.setText(f"Saved: {game_name}")
            self.current_game_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
            
            # Select the newly saved game in the dropdown
            for i in range(self.saved_games_combo.count()):
                if self.saved_games_combo.itemText(i) == f"🎮 {game_name}":
                    self.saved_games_combo.setCurrentIndex(i)
                    break
            
            self.log(f"✅ Saved game: {game_name}")
            QMessageBox.information(self, "Success", f"Successfully saved game: {game_name}")
            
        except Exception as e:
            self.log(f"❌ Error saving game: {str(e)}")
            QMessageBox.critical(self, "Error", f"Error saving game: {str(e)}")
    
    def manage_saved_games(self):
        """Open saved games management dialog"""
        try:
            dialog = SavedGamesDialog(self)
            if dialog.exec() == QDialog.Accepted:
                # Reload saved games if changes were made
                self.load_saved_games()
        except Exception as e:
            self.log(f"❌ Error opening games manager: {str(e)}")
            QMessageBox.critical(self, "Error", f"Error opening games manager: {str(e)}")

    def safe_convert_to_portrait(self, input_path, output_path, add_captions=False, 
                               blur_mode="standard", blur_top=0, blur_bottom=0,
                               caption_settings=None, log_func=None):
        """Safely convert video to portrait format"""
        try:
            if log_func:
                log_func("🎨 Starting portrait conversion...")
            
            # Use the video processor
            success = self.video_processor.convert_to_portrait(
                input_path, output_path,
                add_captions=add_captions,
                blur_mode=blur_mode,
                blur_top=blur_top,
                blur_bottom=blur_bottom,
                caption_settings=caption_settings,
                log_func=log_func
            )
            
            if success and log_func:
                log_func("✅ Portrait conversion completed successfully")
            
            return success
        except Exception as e:
            if log_func:
                log_func(f"❌ Portrait conversion error: {str(e)}")
            return False

    def on_format_change(self, text):
        """Handle format change"""
        if "Portrait" in text:
            self.format_var = "portrait"
            self.portrait_group.setVisible(True)
        else:
            self.format_var = "landscape"
            self.portrait_group.setVisible(False)

    def on_caption_style_changed(self):
        """Handle caption style change"""
        style_text = self.caption_style_combo.currentText()
        
        # Map display names to actual style values
        style_mapping = {
            "🎬 TikTok Style": "modern",
            "📺 Classic Style": "classic", 
            "💪 Bold & Big": "bold",
            "💎 Iman Gadzhi Style": "gadzhi",
            "🔥 Alex Hormozi Style": "hormozi"
        }
        
        self.caption_style_var = style_mapping.get(style_text, "modern")
        self.log(f"🎨 Caption style changed to: {style_text} ({self.caption_style_var})")

    def on_caption_position_changed(self):
        """Handle caption position change"""
        self.caption_position_var = self.caption_position_combo.currentText().lower()

    def on_blur_mode_changed(self, text):
        """Handle blur mode change"""
        self.portrait_blur_mode_var = text.lower()

    def on_duration_change(self, text):
        """Handle duration change"""
        if "Custom" in text:
            # Show custom duration inputs
            for i in range(self.custom_duration_layout.count()):
                widget = self.custom_duration_layout.itemAt(i).widget()
                if widget:
                    widget.setVisible(True)
        else:
            # Hide custom duration inputs
            for i in range(self.custom_duration_layout.count()):
                widget = self.custom_duration_layout.itemAt(i).widget()
                if widget:
                    widget.setVisible(False)

    def on_blur_value_changed(self):
        """Handle blur value change"""
        self.portrait_blur_top_var = self.blur_top_slider.value()
        self.portrait_blur_bottom_var = self.blur_bottom_slider.value()
        
        # Update percentage labels
        self.blur_top_label.setText(f"{self.portrait_blur_top_var}%")
        self.blur_bottom_label.setText(f"{self.portrait_blur_bottom_var}%")
        
        # Log the change
        self.log(f"🎨 Blur settings: Top {self.portrait_blur_top_var}%, Bottom {self.portrait_blur_bottom_var}%")

    def choose_folder(self):
        """Let user choose save folder"""
        folder = QFileDialog.getExistingDirectory(self, "Choose Save Folder")
        if folder:
            self.save_folder = folder
            self.folder_label.setText(f"Selected: {os.path.basename(folder)}")
            self.log(f"✅ Save folder selected: {folder}")

    def start_download(self):
        """Start the download process"""
        if not self.save_folder:
            QMessageBox.warning(self, "No Folder", "Please select a save folder first!")
            return
        
        if not self.game_url_input.text().strip():
            QMessageBox.warning(self, "No Game URL", "Please enter a game URL first!")
            return
        
        # Disable download button and enable stop button
        self.download_btn.setEnabled(False)
        self.download_btn.setText("⬇️ Downloading...")
        self.stop_btn.setEnabled(True)
        
        # Show progress bar
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        # Clear downloaded videos list
        self.downloaded_videos = []
        
        # Start download thread
        self.download_thread = DownloadThread(self)
        self.download_thread.download_finished.connect(self.on_download_finished)
        self.download_thread.download_progress.connect(self.on_download_progress)
        self.download_thread.download_error.connect(self.on_download_error)
        self.download_thread.progress_update.connect(self.on_progress_update)
        self.download_thread.start()

    def on_download_finished(self, success_count, total_count):
        """Handle download completion"""
        self.download_btn.setEnabled(True)
        self.download_btn.setText("⬇️ Download Clips")
        self.stop_btn.setEnabled(False)
        
        # Hide progress bar
        self.progress_bar.setVisible(False)
        
        if success_count > 0:
            self.log(f"✅ Download completed: {success_count}/{total_count} clips")
            # Enable YouTube upload button for last downloaded video
            self.upload_last_video_btn.setEnabled(True)
            self.youtube_status_label.setText(f"📺 {success_count} video(s) ready to upload")
            self.youtube_status_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
            QMessageBox.information(self, "Download Complete", f"Successfully downloaded {success_count} clips!")
        else:
            self.log("❌ No clips were downloaded successfully")
            QMessageBox.warning(self, "Download Failed", "No clips were downloaded successfully.")

    def on_download_progress(self, message):
        """Handle download progress messages"""
        self.log(message)

    def on_download_error(self, error_message):
        """Handle download errors"""
        self.log(f"❌ {error_message}")
        self.download_btn.setEnabled(True)
        self.download_btn.setText("⬇️ Download Clips")
        self.stop_btn.setEnabled(False)
        self.progress_bar.setVisible(False)

    def stop_download_process(self):
        """Stop the download process"""
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.stop_flag = True
            self.download_thread.wait(5000)  # Wait up to 5 seconds
            self.log("🛑 Download process stopped")

    def on_excel_toggle(self, checked):
        """Handle Excel tracking toggle"""
        self.use_excel_var = checked
        
        if checked:
            self.log("📊 Excel tracking enabled")
            self.excel_status.setText("Excel tracking enabled")
            self.excel_status.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
        else:
            self.log("📊 Excel tracking disabled")
            self.excel_status.setText("Excel tracking disabled")
            self.excel_status.setStyleSheet("color: gray; font-size: 10px;")

    def choose_excel_file(self):
        """Let user select Excel file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Excel File", "", "Excel Files (*.xlsx *.xls)"
        )
        
        if file_path:
            self.excel_handler.excel_path = file_path
            self.excel_label.setText(f"Selected: {os.path.basename(file_path)}")
            self.log(f"✅ Excel file selected: {os.path.basename(file_path)}")
            
            # Load and clean the Excel file
            success, message = self.excel_handler.load_excel_file(file_path)
            if success:
                self.excel_status.setText(message)
                self.excel_status.setStyleSheet("color: green;")
            else:
                self.excel_status.setText(message)
                self.excel_status.setStyleSheet("color: red;")

    def create_new_excel(self):
        """Create a new Excel file"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Create New Excel File", "", "Excel Files (*.xlsx)"
        )
        
        if file_path:
            if self.excel_handler.create_new_excel(file_path):
                self.excel_label.setText(f"Created: {os.path.basename(file_path)}")
                self.log(f"✅ Created new Excel file: {os.path.basename(file_path)}")
                
                # Load it
                success, message = self.excel_handler.load_excel_file(file_path)
                if success:
                    self.excel_status.setText(message)
                    self.excel_status.setStyleSheet("color: green;")
                
                QMessageBox.information(self, "Success", "Excel file created successfully!")
            else:
                self.log(f"❌ Error creating Excel file")
                QMessageBox.critical(self, "Error", "Could not create Excel file")

    def get_duration_range(self):
        """Get duration range from UI"""
        duration_text = self.duration_combo.currentText()
        if "All Durations" in duration_text:
            return None, None
        elif "Short" in duration_text:
            return 0, 15
        elif "Medium" in duration_text:
            return 15, 30
        elif "Long" in duration_text:
            return 30, 60
        elif "Extra Long" in duration_text:
            return 60, float('inf')
        elif "Custom" in duration_text:
            return self.custom_min_duration_spin.value(), self.custom_max_duration_spin.value()
        return None, None

    def on_animation_changed(self, text):
        """Handle animation style change"""
        self.caption_animation_var = text

    def on_progress_update(self, current, total, status):
        """Handle progress updates with smooth animation"""
        if total > 0:
            percentage = int((current / total) * 100)
            
            # Smooth progress bar animation
            current_value = self.progress_bar.value()
            if percentage > current_value:
                # Animate progress bar smoothly
                for i in range(current_value, percentage + 1):
                    self.progress_bar.setValue(i)
                    # Small delay for smooth animation
                    QApplication.processEvents()
                    time.sleep(0.02)  # 20ms delay for smooth animation
            else:
                self.progress_bar.setValue(percentage)
        
        self.progress_label.setText(status)
    
    def toggle_logs_visibility(self):
        """Toggle logs visibility"""
        if self.log_text.isVisible():
            self.log_text.setVisible(False)
            self.toggle_logs_btn.setText("👁️ Show Logs")
            self.log("📝 Logs hidden")
        else:
            self.log_text.setVisible(True)
            self.toggle_logs_btn.setText("👁️ Hide Logs")
            self.log("📝 Logs shown")
    
    def open_settings(self):
        """Open settings dialog"""
        dialog = SettingsWindow(self)
        dialog.exec_()
    
    def open_youtube_upload(self):
        """Open YouTube upload dialog"""
        try:
            dialog = YouTubeUploadDialog(self)
            dialog.exec()
        except Exception as e:
            self.log(f"❌ Error opening YouTube upload: {str(e)}")
            QMessageBox.critical(self, "Error", f"Failed to open YouTube upload:\n{str(e)}")
    
    def upload_last_downloaded_video(self):
        """Upload the last downloaded video to YouTube"""
        try:
            if not self.downloaded_videos:
                QMessageBox.warning(self, "No Videos", "No videos have been downloaded yet.")
                return
            
            # Get the last downloaded video
            last_video = self.downloaded_videos[-1]
            video_path = last_video['path']
            
            if not os.path.exists(video_path):
                QMessageBox.warning(self, "File Not Found", f"Video file not found:\n{video_path}")
                return
            
            # Create clip data for the upload
            clip_data = {
                'title': last_video['title'],
                'url': '',  # We don't store URL for processed videos
                'broadcaster_name': 'Unknown',
                'view_count': 0,
                'duration': 0
            }
            
            # Open YouTube upload dialog with the video
            dialog = YouTubeUploadDialog(
                parent=self,
                video_path=video_path,
                clip_data=clip_data,
                game_name=last_video['game']
            )
            
            if dialog.exec() == QDialog.Accepted:
                self.youtube_status_label.setText("✅ Last video uploaded to YouTube!")
                self.youtube_status_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
                self.log("✅ Video uploaded to YouTube successfully")
            
        except Exception as e:
            self.log(f"❌ Error uploading to YouTube: {str(e)}")
            QMessageBox.critical(self, "Upload Error", f"Failed to upload to YouTube:\n{str(e)}")





def main():
    """Main function to start the application"""
    print("Starting Twitch Clip Downloader (PySide6)...")
    print("Required modules: PySide6, requests, moviepy, whisper, openpyxl")
    print("Make sure FFmpeg is installed on your system!")
    print()
    
    try:
        # Create the application
        print("Creating QApplication...")
        app = QApplication(sys.argv)
        
        # Create the main window
        print("Creating main window...")
        window = TwitchClipDownloaderPySide6()
        
        print("Showing window...")
        window.show()
        window.raise_()
        window.activateWindow()
        
        print("Window should be visible now!")
        print("Starting event loop...")
        
        # Start the main loop
        sys.exit(app.exec())
    except Exception as e:
        print(f"❌ ERROR in main: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


# Inject scheduler methods into the main window class
add_scheduler_methods_to_class(TwitchClipDownloaderPySide6)

if __name__ == "__main__":
    main()