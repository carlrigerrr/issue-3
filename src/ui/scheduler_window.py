import os
import json
from datetime import datetime, time, timedelta
from typing import Dict, List, Optional

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, 
    QTextEdit, QComboBox, QGroupBox, QGridLayout, QCheckBox, QSpinBox, 
    QTimeEdit, QListWidget, QListWidgetItem, QTabWidget, QWidget,
    QSplitter, QFrame, QScrollArea, QMessageBox, QFileDialog,
    QProgressBar, QTableWidget, QTableWidgetItem, QHeaderView,
    QTreeWidget, QTreeWidgetItem, QSlider
)
from PySide6.QtCore import Qt, QTime, QTimer, Signal
from PySide6.QtGui import QFont, QIcon

from core.database import YouTubeSchedulerDB
from core.youtube_scheduler import YouTubeScheduler
from core.upload_queue import UploadQueueManager
from config import YOUTUBE_CREDENTIALS_DIR, DEFAULT_YOUTUBE_SETTINGS, LANGUAGES, SAVED_GAMES_FILE

class ChannelManagerDialog(QDialog):
    """Dialog for managing YouTube channels"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.db = YouTubeSchedulerDB()
        
        self.setWindowTitle("📺 YouTube Channel Manager")
        self.setModal(True)
        self.resize(600, 400)
        
        self.setup_ui()
        self.load_channels()
    
    def setup_ui(self):
        """Setup the channel manager UI"""
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("📺 YouTube Channel Manager")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Channel list
        channels_group = QGroupBox("Your YouTube Channels")
        channels_layout = QVBoxLayout(channels_group)
        
        self.channels_list = QListWidget()
        self.channels_list.itemSelectionChanged.connect(self.on_channel_selected)
        channels_layout.addWidget(self.channels_list)
        
        # Channel buttons
        channel_btn_layout = QHBoxLayout()
        
        self.add_channel_btn = QPushButton("➕ Add Channel")
        self.add_channel_btn.clicked.connect(self.add_channel)
        channel_btn_layout.addWidget(self.add_channel_btn)
        
        self.edit_channel_btn = QPushButton("✏️ Edit Channel")
        self.edit_channel_btn.clicked.connect(self.edit_channel)
        self.edit_channel_btn.setEnabled(False)
        channel_btn_layout.addWidget(self.edit_channel_btn)
        
        self.test_channel_btn = QPushButton("🧪 Test Auth")
        self.test_channel_btn.clicked.connect(self.test_channel)
        self.test_channel_btn.setEnabled(False)
        channel_btn_layout.addWidget(self.test_channel_btn)
        
        self.delete_channel_btn = QPushButton("🗑️ Delete")
        self.delete_channel_btn.clicked.connect(self.delete_channel)
        self.delete_channel_btn.setEnabled(False)
        self.delete_channel_btn.setStyleSheet("QPushButton { color: red; }")
        channel_btn_layout.addWidget(self.delete_channel_btn)
        
        channels_layout.addLayout(channel_btn_layout)
        layout.addWidget(channels_group)
        
        # Close button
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
        layout.addWidget(close_btn)
    
    def load_channels(self):
        """Load channels into the list"""
        self.channels_list.clear()
        channels = self.db.get_channels()
        
        for channel in channels:
            item = QListWidgetItem()
            
            status = "🟢" if channel['is_active'] else "🔴"
            upload_count = channel.get('upload_count', 0)
            last_upload = channel.get('last_upload', 'Never')
            
            if last_upload and last_upload != 'Never':
                try:
                    last_upload = datetime.fromisoformat(last_upload).strftime('%Y-%m-%d %H:%M')
                except:
                    last_upload = 'Never'
            
            text = f"{status} {channel['channel_name']}\n"
            text += f"   Uploads: {upload_count} | Last: {last_upload}"
            
            item.setText(text)
            item.setData(Qt.UserRole, channel)
            self.channels_list.addItem(item)
    
    def on_channel_selected(self):
        """Handle channel selection"""
        has_selection = len(self.channels_list.selectedItems()) > 0
        self.edit_channel_btn.setEnabled(has_selection)
        self.test_channel_btn.setEnabled(has_selection)
        self.delete_channel_btn.setEnabled(has_selection)
    
    def add_channel(self):
        """Add a new channel"""
        dialog = ChannelEditDialog(self, None)
        if dialog.exec() == QDialog.Accepted:
            self.load_channels()
    
    def edit_channel(self):
        """Edit selected channel"""
        selected_items = self.channels_list.selectedItems()
        if not selected_items:
            return
        
        channel = selected_items[0].data(Qt.UserRole)
        dialog = ChannelEditDialog(self, channel)
        if dialog.exec() == QDialog.Accepted:
            self.load_channels()
    
    def test_channel(self):
        """Test selected channel authentication"""
        selected_items = self.channels_list.selectedItems()
        if not selected_items:
            return
        
        channel = selected_items[0].data(Qt.UserRole)
        
        # Test authentication
        from core.youtube_api import YouTubeAPI
        youtube_api = YouTubeAPI()
        credentials_path = os.path.join(YOUTUBE_CREDENTIALS_DIR, channel['credentials_file'])
        
        success, message = youtube_api.authenticate(credentials_path)
        
        if success:
            QMessageBox.information(self, "Test Successful", 
                                  f"✅ Authentication successful!\n{message}")
        else:
            QMessageBox.critical(self, "Test Failed", 
                               f"❌ Authentication failed!\n{message}")
    
    def delete_channel(self):
        """Delete selected channel"""
        selected_items = self.channels_list.selectedItems()
        if not selected_items:
            return
        
        channel = selected_items[0].data(Qt.UserRole)
        
        reply = QMessageBox.question(
            self, "Delete Channel",
            f"Are you sure you want to delete channel '{channel['channel_name']}'?\n"
            "This will also delete all associated schedules.",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.db.delete_channel(channel['id'])
            self.load_channels()

class ChannelEditDialog(QDialog):
    """Dialog for adding/editing YouTube channels"""
    
    def __init__(self, parent=None, channel_data=None):
        super().__init__(parent)
        self.parent = parent
        self.db = YouTubeSchedulerDB()
        self.channel_data = channel_data
        self.is_editing = channel_data is not None
        
        title = "Edit Channel" if self.is_editing else "Add New Channel"
        self.setWindowTitle(f"📺 {title}")
        self.setModal(True)
        self.resize(500, 300)
        
        self.setup_ui()
        if self.is_editing:
            self.load_channel_data()
    
    def setup_ui(self):
        """Setup the channel edit UI"""
        layout = QVBoxLayout(self)
        
        # Channel info
        info_group = QGroupBox("Channel Information")
        info_layout = QGridLayout(info_group)
        
        info_layout.addWidget(QLabel("Channel Name:"), 0, 0)
        self.channel_name_input = QLineEdit()
        self.channel_name_input.setPlaceholderText("Enter channel name")
        info_layout.addWidget(self.channel_name_input, 0, 1)
        
        info_layout.addWidget(QLabel("Credentials File:"), 1, 0)
        credentials_layout = QHBoxLayout()
        
        self.credentials_input = QLineEdit()
        self.credentials_input.setPlaceholderText("Select credentials file")
        self.credentials_input.setReadOnly(True)
        credentials_layout.addWidget(self.credentials_input)
        
        self.browse_credentials_btn = QPushButton("📁 Browse")
        self.browse_credentials_btn.clicked.connect(self.browse_credentials)
        credentials_layout.addWidget(self.browse_credentials_btn)
        
        info_layout.addLayout(credentials_layout, 1, 1)
        
        self.active_checkbox = QCheckBox("Channel is active")
        self.active_checkbox.setChecked(True)
        info_layout.addWidget(self.active_checkbox, 2, 0, 1, 2)
        
        layout.addWidget(info_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.save_btn = QPushButton("💾 Save Channel")
        self.save_btn.clicked.connect(self.save_channel)
        self.save_btn.setStyleSheet("""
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
        button_layout.addWidget(self.save_btn)
        
        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
    
    def load_channel_data(self):
        """Load existing channel data"""
        self.channel_name_input.setText(self.channel_data['channel_name'])
        self.credentials_input.setText(self.channel_data['credentials_file'])
        self.active_checkbox.setChecked(self.channel_data['is_active'])
    
    def browse_credentials(self):
        """Browse for credentials file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select YouTube Credentials File",
            YOUTUBE_CREDENTIALS_DIR, "JSON Files (*.json)"
        )
        
        if file_path:
            # Get relative path from credentials directory
            rel_path = os.path.relpath(file_path, YOUTUBE_CREDENTIALS_DIR)
            self.credentials_input.setText(rel_path)
    
    def save_channel(self):
        """Save channel information"""
        channel_name = self.channel_name_input.text().strip()
        credentials_file = self.credentials_input.text().strip()
        is_active = self.active_checkbox.isChecked()
        
        if not channel_name:
            QMessageBox.warning(self, "Validation Error", "Please enter a channel name.")
            return
        
        if not credentials_file:
            QMessageBox.warning(self, "Validation Error", "Please select a credentials file.")
            return
        
        # Check if credentials file exists
        credentials_path = os.path.join(YOUTUBE_CREDENTIALS_DIR, credentials_file)
        if not os.path.exists(credentials_path):
            QMessageBox.critical(self, "File Error", 
                               f"Credentials file not found: {credentials_path}")
            return
        
        try:
            if self.is_editing:
                # Update existing channel
                self.db.update_channel(
                    self.channel_data['id'],
                    channel_name=channel_name,
                    credentials_file=credentials_file,
                    is_active=is_active
                )
            else:
                # Add new channel
                self.db.add_channel(channel_name, credentials_file)
            
            QMessageBox.information(self, "Success", "Channel saved successfully!")
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save channel:\n{str(e)}")

class ScheduleEditDialog(QDialog):
    """Dialog for creating/editing upload schedules"""
    
    def __init__(self, parent=None, schedule_data=None):
        super().__init__(parent)
        self.parent = parent
        self.db = YouTubeSchedulerDB()
        self.schedule_data = schedule_data
        self.is_editing = schedule_data is not None
        
        title = "Edit Schedule" if self.is_editing else "Create New Schedule"
        self.setWindowTitle(f"📅 {title}")
        self.setModal(True)
        self.resize(800, 1000)
        
        # Load saved games and language codes like main downloader
        self.saved_games = {}
        self.language_codes = {lang[0]: lang[1] for lang in LANGUAGES}
        self.load_saved_games()
        
        self.setup_ui()
        if self.is_editing:
            self.load_schedule_data()
        
        # Update time display when time changes
        self.time_edit.timeChanged.connect(self.update_next_run_time)
        
        # Setup timer to update next run time every minute
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_next_run_time)
        self.update_timer.start(60000)  # Update every minute
    
    def setup_ui(self):
        """Setup the schedule edit UI"""
        layout = QVBoxLayout(self)
        
        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        
        # Basic Settings
        basic_group = QGroupBox("Basic Settings")
        basic_layout = QGridLayout(basic_group)
        
        basic_layout.addWidget(QLabel("Schedule Name:"), 0, 0)
        self.schedule_name_input = QLineEdit()
        self.schedule_name_input.setPlaceholderText("Enter schedule name")
        basic_layout.addWidget(self.schedule_name_input, 0, 1)
        
        basic_layout.addWidget(QLabel("YouTube Channel:"), 1, 0)
        self.channel_combo = QComboBox()
        self.load_channels()
        basic_layout.addWidget(self.channel_combo, 1, 1)
        
        self.active_checkbox = QCheckBox("Schedule is active")
        self.active_checkbox.setChecked(True)
        basic_layout.addWidget(self.active_checkbox, 2, 0, 1, 2)
        
        content_layout.addWidget(basic_group)
        
        # Timing Settings - Enhanced with current day first and time calculation
        timing_group = QGroupBox("⏰ When to Upload")
        timing_layout = QGridLayout(timing_group)
        
        timing_layout.addWidget(QLabel("Upload Time:"), 0, 0)
        self.time_edit = QTimeEdit()
        self.time_edit.setTime(QTime(15, 0))  # 3:00 PM default
        self.time_edit.setDisplayFormat("HH:mm")
        timing_layout.addWidget(self.time_edit, 0, 1)
        
        timing_layout.addWidget(QLabel("Days of Week:"), 1, 0)
        days_widget = QWidget()
        days_layout = QVBoxLayout(days_widget)
        days_layout.setContentsMargins(0, 0, 0, 0)
        
        # Order days starting from current day
        current_day = datetime.now().weekday()  # 0=Monday, 6=Sunday
        all_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        ordered_days = all_days[current_day:] + all_days[:current_day]
        
        self.day_checkboxes = {}
        days_row_layout = QHBoxLayout()
        for day in ordered_days:
            checkbox = QCheckBox(day[:3])
            checkbox.setToolTip(day)
            checkbox.toggled.connect(self.update_next_run_time)
            self.day_checkboxes[day] = checkbox
            days_row_layout.addWidget(checkbox)
        
        days_layout.addLayout(days_row_layout)
        
        # Next run time display
        self.next_run_label = QLabel("Next run: Select days and time")
        self.next_run_label.setStyleSheet("color: blue; font-weight: bold; font-size: 11px;")
        days_layout.addWidget(self.next_run_label)
        
        timing_layout.addWidget(days_widget, 1, 1)
        content_layout.addWidget(timing_group)
        
        # Video Settings
        video_group = QGroupBox("📹 Video Settings")
        video_layout = QGridLayout(video_group)
        
        video_layout.addWidget(QLabel("Portrait Videos:"), 0, 0)
        self.portrait_count_spin = QSpinBox()
        self.portrait_count_spin.setRange(0, 10)
        self.portrait_count_spin.setValue(0)
        self.portrait_count_spin.valueChanged.connect(self.on_portrait_count_changed)
        video_layout.addWidget(self.portrait_count_spin, 0, 1)
        
        video_layout.addWidget(QLabel("Landscape Videos:"), 1, 0)
        self.landscape_count_spin = QSpinBox()
        self.landscape_count_spin.setRange(0, 10)
        self.landscape_count_spin.setValue(1)
        video_layout.addWidget(self.landscape_count_spin, 1, 1)
        
        content_layout.addWidget(video_group)
        
        # Portrait Settings (like main downloader)
        self.portrait_group = QGroupBox("📱 Portrait Settings")
        portrait_layout = QGridLayout(self.portrait_group)
        
        # Add captions checkbox
        self.add_captions_checkbox = QCheckBox("Add Captions")
        self.add_captions_checkbox.setChecked(True)
        portrait_layout.addWidget(self.add_captions_checkbox, 0, 0)
        
        # Caption style
        portrait_layout.addWidget(QLabel("Caption Style:"), 1, 0)
        self.caption_style_combo = QComboBox()
        self.caption_style_combo.addItems([
            "🎬 TikTok Style",
            "📺 Classic Style", 
            "💪 Bold & Big",
            "💎 Iman Gadzhi Style",
            "🔥 Alex Hormozi Style"
        ])
        portrait_layout.addWidget(self.caption_style_combo, 1, 1)
        
        # Animation
        portrait_layout.addWidget(QLabel("Animation:"), 2, 0)
        self.animation_combo = QComboBox()
        self.animation_combo.addItems([
            "Pop", "Fade", "Slide", "Zoom",
            "Typewriter", "Bounce", "Karaoke Style"
        ])
        portrait_layout.addWidget(self.animation_combo, 2, 1)
        
        # Position
        portrait_layout.addWidget(QLabel("Position:"), 3, 0)
        self.caption_position_combo = QComboBox()
        self.caption_position_combo.addItems(["Center", "Top", "Bottom"])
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
        self.blur_top_slider.valueChanged.connect(self.update_blur_labels)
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
        self.blur_bottom_slider.valueChanged.connect(self.update_blur_labels)
        blur_bottom_layout.addWidget(self.blur_bottom_slider)
        self.blur_bottom_label = QLabel("10%")
        self.blur_bottom_label.setMinimumWidth(40)
        blur_bottom_layout.addWidget(self.blur_bottom_label)
        portrait_layout.addLayout(blur_bottom_layout, 6, 0, 1, 2)
        
        # Initially hide custom blur controls
        self.blur_top_slider.setVisible(False)
        self.blur_bottom_slider.setVisible(False)
        self.blur_top_label.setVisible(False)
        self.blur_bottom_label.setVisible(False)
        
        content_layout.addWidget(self.portrait_group)
        self.portrait_group.setVisible(False)  # Hidden by default
        
        # Twitch Source Settings - Enhanced like main downloader
        twitch_group = QGroupBox("🎮 Twitch Source Settings")
        twitch_layout = QGridLayout(twitch_group)
        
        # Saved games dropdown (like main downloader)
        twitch_layout.addWidget(QLabel("Saved Games:"), 0, 0)
        self.saved_games_combo = QComboBox()
        self.saved_games_combo.addItem("Select a saved game...")
        self.update_saved_games_combo()
        self.saved_games_combo.currentTextChanged.connect(self.on_saved_game_selected)
        twitch_layout.addWidget(self.saved_games_combo, 0, 1, 1, 2)
        
        twitch_layout.addWidget(QLabel("Game URL:"), 1, 0)
        self.game_url_input = QLineEdit()
        self.game_url_input.setPlaceholderText("https://www.twitch.tv/directory/category/game-name")
        twitch_layout.addWidget(self.game_url_input, 1, 1, 1, 2)
        
        twitch_layout.addWidget(QLabel("Min Views:"), 2, 0)
        self.min_views_spin = QSpinBox()
        self.min_views_spin.setRange(0, 1000000)
        self.min_views_spin.setValue(100)
        twitch_layout.addWidget(self.min_views_spin, 2, 1)
        
        twitch_layout.addWidget(QLabel("Max Views:"), 3, 0)
        self.max_views_spin = QSpinBox()
        self.max_views_spin.setRange(0, 10000000)
        self.max_views_spin.setValue(5000)
        twitch_layout.addWidget(self.max_views_spin, 3, 1)
        
        twitch_layout.addWidget(QLabel("Days Back:"), 4, 0)
        self.days_back_spin = QSpinBox()
        self.days_back_spin.setRange(1, 30)
        self.days_back_spin.setValue(7)
        twitch_layout.addWidget(self.days_back_spin, 4, 1)
        
        # Language filter - full options like main downloader
        twitch_layout.addWidget(QLabel("Language:"), 5, 0)
        self.language_combo = QComboBox()
        self.language_combo.addItems(list(self.language_codes.keys()))
        twitch_layout.addWidget(self.language_combo, 5, 1)
        
        # Add language explanation
        language_info = QLabel("ℹ️ Based on broadcaster's language setting in Twitch profile")
        language_info.setStyleSheet("color: blue; font-size: 8px;")
        twitch_layout.addWidget(language_info, 6, 0, 1, 2)
        
        # Duration filter - enhanced like main downloader
        twitch_layout.addWidget(QLabel("Duration:"), 7, 0)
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
        twitch_layout.addWidget(self.duration_combo, 7, 1)
        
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
        twitch_layout.addLayout(self.custom_duration_layout, 8, 0, 1, 2)
        
        # Hide custom duration inputs initially
        for i in range(self.custom_duration_layout.count()):
            widget = self.custom_duration_layout.itemAt(i).widget()
            if widget:
                widget.setVisible(False)
        
        content_layout.addWidget(twitch_group)
        
        # Excel Tracking Settings
        excel_group = QGroupBox("📊 Excel Tracking")
        excel_layout = QVBoxLayout(excel_group)
        
        self.use_excel_checkbox = QCheckBox("Use Excel tracking for downloaded clips")
        self.use_excel_checkbox.setChecked(True)
        excel_layout.addWidget(self.use_excel_checkbox)
        
        excel_info = QLabel("ℹ️ Uses the same Excel file configured in main downloader")
        excel_info.setStyleSheet("color: blue; font-size: 8px;")
        excel_layout.addWidget(excel_info)
        
        content_layout.addWidget(excel_group)
        
        # YouTube Settings
        youtube_group = QGroupBox("📺 YouTube Settings")
        youtube_layout = QGridLayout(youtube_group)
        
        youtube_layout.addWidget(QLabel("Privacy:"), 0, 0)
        self.privacy_combo = QComboBox()
        self.privacy_combo.addItems(["private", "unlisted", "public"])
        youtube_layout.addWidget(self.privacy_combo, 0, 1)
        
        youtube_layout.addWidget(QLabel("Title Template:"), 1, 0)
        self.title_template_input = QLineEdit()
        self.title_template_input.setPlaceholderText("{original_title}")
        youtube_layout.addWidget(self.title_template_input, 1, 1, 1, 2)
        
        youtube_layout.addWidget(QLabel("Description Template:"), 2, 0)
        self.description_template_input = QTextEdit()
        self.description_template_input.setPlaceholderText("Auto upload from Twitch\\n\\nGame: {game}\\nStreamer: {broadcaster}")
        self.description_template_input.setMaximumHeight(80)
        youtube_layout.addWidget(self.description_template_input, 2, 1, 1, 2)
        
        youtube_layout.addWidget(QLabel("Tags:"), 3, 0)
        self.tags_input = QLineEdit()
        self.tags_input.setPlaceholderText("gaming, twitch, clips (comma separated)")
        youtube_layout.addWidget(self.tags_input, 3, 1, 1, 2)
        
        content_layout.addWidget(youtube_group)
        
        # Set scroll content
        scroll.setWidget(content)
        layout.addWidget(scroll)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.save_btn = QPushButton("💾 Save Schedule")
        self.save_btn.clicked.connect(self.save_schedule)
        self.save_btn.setStyleSheet("""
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
        button_layout.addWidget(self.save_btn)
        
        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
    
    def load_channels(self):
        """Load channels into combo box"""
        channels = self.db.get_channels()
        for channel in channels:
            if channel['is_active']:
                self.channel_combo.addItem(channel['channel_name'], channel['id'])
    
    def load_schedule_data(self):
        """Load existing schedule data"""
        data = self.schedule_data
        
        self.schedule_name_input.setText(data['schedule_name'])
        self.active_checkbox.setChecked(data['is_active'])
        
        # Set channel
        for i in range(self.channel_combo.count()):
            if self.channel_combo.itemData(i) == data['channel_id']:
                self.channel_combo.setCurrentIndex(i)
                break
        
        # Set time
        time_parts = data['upload_time'].split(':')
        self.time_edit.setTime(QTime(int(time_parts[0]), int(time_parts[1])))
        
        # Set days
        for day in data['days_of_week']:
            if day in self.day_checkboxes:
                self.day_checkboxes[day].setChecked(True)
        
        # Video settings
        self.portrait_count_spin.setValue(data['portrait_count'])
        self.landscape_count_spin.setValue(data['landscape_count'])
        
        # Portrait settings
        portrait_settings = data.get('portrait_settings', {})
        if portrait_settings:
            self.add_captions_checkbox.setChecked(portrait_settings.get('add_captions', True))
            
            # Map internal style to UI display
            style_reverse_map = {
                "modern": "🎬 TikTok Style",
                "classic": "📺 Classic Style", 
                "bold": "💪 Bold & Big",
                "gadzhi": "💎 Iman Gadzhi Style",
                "hormozi": "🔥 Alex Hormozi Style"
            }
            
            style_display = style_reverse_map.get(portrait_settings.get('caption_style', 'modern'), "🎬 TikTok Style")
            self.caption_style_combo.setCurrentText(style_display)
            
            animation = portrait_settings.get('animation', 'pop').title()
            self.animation_combo.setCurrentText(animation)
            
            position = portrait_settings.get('position', 'center').title()
            self.caption_position_combo.setCurrentText(position)
            
            blur_mode = portrait_settings.get('blur_mode', 'standard').title()
            self.blur_mode_combo.setCurrentText(blur_mode)
            
            self.blur_top_slider.setValue(portrait_settings.get('blur_top', 10))
            self.blur_bottom_slider.setValue(portrait_settings.get('blur_bottom', 10))
            self.update_blur_labels()
        
        # Show portrait group if needed
        self.portrait_group.setVisible(data['portrait_count'] > 0)
        
        # Twitch settings
        self.game_url_input.setText(data['game_url'] or '')
        self.min_views_spin.setValue(data['min_views'])
        self.max_views_spin.setValue(data['max_views'])
        self.days_back_spin.setValue(data['days_back'])
        
        # Language filter - find display name from code
        language_code = data['language_filter']
        language_display = "All Languages"  # Default
        for display, code in self.language_codes.items():
            if code == language_code:
                language_display = display
                break
        self.language_combo.setCurrentText(language_display)
        
        # Duration filter - map internal format to display
        duration_filter = data['duration_filter']
        if duration_filter == "all":
            self.duration_combo.setCurrentText("All Durations")
        elif "-" in duration_filter and duration_filter not in ["0-15", "15-30", "30-60"]:
            # Custom range
            self.duration_combo.setCurrentText("Custom Range")
            try:
                min_dur, max_dur = duration_filter.split('-')
                self.custom_min_duration_spin.setValue(int(min_dur))
                self.custom_max_duration_spin.setValue(int(max_dur))
            except:
                pass
        else:
            duration_map = {
                "0-15": "Short (0-15s)",
                "15-30": "Medium (15-30s)", 
                "30-60": "Long (30-60s)",
                "60+": "Extra Long (60s+)"
            }
            display = duration_map.get(duration_filter, "All Durations")
            self.duration_combo.setCurrentText(display)
        
        # Excel tracking
        self.use_excel_checkbox.setChecked(data.get('use_excel', True))
        
        # YouTube settings
        self.privacy_combo.setCurrentText(data['privacy_status'])
        self.title_template_input.setText(data['title_template'] or '')
        self.description_template_input.setPlainText(data['description_template'] or '')
        self.tags_input.setText(data['tags'] or '')
        
        # Update next run time display
        self.update_next_run_time()
    
    def load_saved_games(self):
        """Load saved games from file (like main downloader)"""
        try:
            if os.path.exists(SAVED_GAMES_FILE):
                with open(SAVED_GAMES_FILE, 'r') as f:
                    self.saved_games = json.load(f)
        except Exception:
            self.saved_games = {}
    
    def update_saved_games_combo(self):
        """Update saved games dropdown"""
        self.saved_games_combo.clear()
        self.saved_games_combo.addItem("Select a saved game...")
        
        # Sort games by most recently added
        sorted_games = sorted(self.saved_games.items(), 
                            key=lambda x: x[1].get('date_added', ''), 
                            reverse=True)
        
        for game_name, game_data in sorted_games:
            self.saved_games_combo.addItem(f"🎮 {game_name}")
    
    def on_saved_game_selected(self, text):
        """Handle saved game selection"""
        if text.startswith("🎮 "):
            game_name = text[2:]  # Remove emoji
            if game_name in self.saved_games:
                game_url = self.saved_games[game_name]['url']
                self.game_url_input.setText(game_url)
    
    def on_portrait_count_changed(self, value):
        """Handle portrait count change - show/hide portrait settings"""
        self.portrait_group.setVisible(value > 0)
    
    def on_blur_mode_changed(self, text):
        """Handle blur mode change"""
        is_custom = text.lower() == "custom"
        self.blur_top_slider.setVisible(is_custom)
        self.blur_bottom_slider.setVisible(is_custom)
        self.blur_top_label.setVisible(is_custom)
        self.blur_bottom_label.setVisible(is_custom)
    
    def update_blur_labels(self):
        """Update blur percentage labels"""
        self.blur_top_label.setText(f"{self.blur_top_slider.value()}%")
        self.blur_bottom_label.setText(f"{self.blur_bottom_slider.value()}%")
    
    def on_duration_change(self, text):
        """Handle duration filter change"""
        is_custom = text == "Custom Range"
        for i in range(self.custom_duration_layout.count()):
            widget = self.custom_duration_layout.itemAt(i).widget()
            if widget:
                widget.setVisible(is_custom)
    
    def update_next_run_time(self):
        """Update the next run time display"""
        try:
            selected_days = [day for day, checkbox in self.day_checkboxes.items() 
                           if checkbox.isChecked()]
            
            if not selected_days:
                self.next_run_label.setText("Next run: Select days and time")
                return
            
            # Get scheduled time
            schedule_time = self.time_edit.time()
            schedule_hour = schedule_time.hour()
            schedule_minute = schedule_time.minute()
            
            # Find next occurrence
            now = datetime.now()
            current_day = now.strftime("%A")
            
            # Convert day names to numbers (Monday=0)
            day_numbers = {
                'Monday': 0, 'Tuesday': 1, 'Wednesday': 2, 'Thursday': 3,
                'Friday': 4, 'Saturday': 5, 'Sunday': 6
            }
            
            selected_day_numbers = [day_numbers[day] for day in selected_days]
            
            # Find the next occurrence
            next_run = None
            for days_ahead in range(8):  # Check next 7 days plus today
                check_date = now + timedelta(days=days_ahead)
                check_day_num = check_date.weekday()
                
                if check_day_num in selected_day_numbers:
                    # Create datetime for this day at schedule time
                    run_time = check_date.replace(
                        hour=schedule_hour, 
                        minute=schedule_minute, 
                        second=0, 
                        microsecond=0
                    )
                    
                    # If it's today, make sure time hasn't passed
                    if days_ahead == 0 and run_time <= now:
                        continue
                    
                    next_run = run_time
                    break
            
            if next_run:
                # Calculate time difference
                time_diff = next_run - now
                
                if time_diff.days > 0:
                    if time_diff.days == 1:
                        time_text = f"Tomorrow at {schedule_time.toString('HH:mm')}"
                    else:
                        time_text = f"In {time_diff.days} days at {schedule_time.toString('HH:mm')}"
                else:
                    hours = time_diff.seconds // 3600
                    minutes = (time_diff.seconds % 3600) // 60
                    
                    if hours > 0:
                        time_text = f"In {hours}h {minutes}m"
                    else:
                        time_text = f"In {minutes} minutes"
                
                day_name = next_run.strftime("%A")
                date_str = next_run.strftime("%m/%d")
                
                self.next_run_label.setText(f"Next run: {time_text} ({day_name} {date_str})")
                self.next_run_label.setStyleSheet("color: green; font-weight: bold; font-size: 11px;")
            else:
                self.next_run_label.setText("Next run: No valid time found")
                self.next_run_label.setStyleSheet("color: red; font-weight: bold; font-size: 11px;")
                
        except Exception as e:
            self.next_run_label.setText(f"Next run: Error calculating time")
            print(f"Error calculating next run time: {e}")

    def save_schedule(self):
        """Save schedule configuration"""
        # Validate inputs
        schedule_name = self.schedule_name_input.text().strip()
        if not schedule_name:
            QMessageBox.warning(self, "Validation Error", "Please enter a schedule name.")
            return
        
        if self.channel_combo.currentIndex() == -1:
            QMessageBox.warning(self, "Validation Error", "Please select a YouTube channel.")
            return
        
        # Get selected days
        selected_days = [day for day, checkbox in self.day_checkboxes.items() 
                        if checkbox.isChecked()]
        
        if not selected_days:
            QMessageBox.warning(self, "Validation Error", "Please select at least one day.")
            return
        
        game_url = self.game_url_input.text().strip()
        if not game_url:
            QMessageBox.warning(self, "Validation Error", "Please enter a game URL.")
            return
        
        # Get duration filter
        duration_filter = self.duration_combo.currentText()
        if duration_filter == "Custom Range":
            min_dur = self.custom_min_duration_spin.value()
            max_dur = self.custom_max_duration_spin.value()
            duration_filter = f"{min_dur}-{max_dur}"
        else:
            # Map to the format expected by the scheduler
            duration_map = {
                "All Durations": "all",
                "Short (0-15s)": "0-15",
                "Medium (15-30s)": "15-30", 
                "Long (30-60s)": "30-60",
                "Extra Long (60s+)": "60+"
            }
            duration_filter = duration_map.get(duration_filter, "all")
        
        # Get language filter (use the code, not display name)
        language_display = self.language_combo.currentText()
        language_filter = self.language_codes.get(language_display, "all")
        
        # Portrait settings
        portrait_settings = {}
        if self.portrait_count_spin.value() > 0:
            # Map UI values to internal format
            style_map = {
                "🎬 TikTok Style": "modern",
                "📺 Classic Style": "classic", 
                "💪 Bold & Big": "bold",
                "💎 Iman Gadzhi Style": "gadzhi",
                "🔥 Alex Hormozi Style": "hormozi"
            }
            
            portrait_settings = {
                'add_captions': self.add_captions_checkbox.isChecked(),
                'caption_style': style_map.get(self.caption_style_combo.currentText(), "modern"),
                'animation': self.animation_combo.currentText().lower(),
                'position': self.caption_position_combo.currentText().lower(),
                'blur_mode': self.blur_mode_combo.currentText().lower(),
                'blur_top': self.blur_top_slider.value(),
                'blur_bottom': self.blur_bottom_slider.value()
            }
        
        # Prepare schedule configuration
        schedule_config = {
            'schedule_name': schedule_name,
            'days_of_week': selected_days,
            'upload_time': self.time_edit.time().toString('HH:mm'),
            'videos_per_upload': self.portrait_count_spin.value() + self.landscape_count_spin.value(),
            'portrait_count': self.portrait_count_spin.value(),
            'landscape_count': self.landscape_count_spin.value(),
            'game_url': game_url,
            'min_views': self.min_views_spin.value(),
            'max_views': self.max_views_spin.value(),
            'days_back': self.days_back_spin.value(),
            'language_filter': language_filter,
            'duration_filter': duration_filter,
            'portrait_settings': portrait_settings,
            'privacy_status': self.privacy_combo.currentText(),
            'title_template': self.title_template_input.text().strip(),
            'description_template': self.description_template_input.toPlainText().strip(),
            'tags': self.tags_input.text().strip(),
            'use_excel': self.use_excel_checkbox.isChecked()
        }
        
        try:
            channel_id = self.channel_combo.currentData()
            
            if self.is_editing:
                # Update existing schedule
                schedule_config['is_active'] = self.active_checkbox.isChecked()
                self.db.update_schedule(self.schedule_data['id'], **schedule_config)
            else:
                # Create new schedule
                self.db.add_schedule(channel_id, schedule_config)
            
            QMessageBox.information(self, "Success", "Schedule saved successfully!")
            self.accept()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save schedule:\n{str(e)}")

class QueueMonitorWidget(QWidget):
    """Widget for monitoring the upload queue"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue_manager = None
        
        self.setup_ui()
        self.setup_timer()
    
    def setup_ui(self):
        """Setup the queue monitor UI"""
        layout = QVBoxLayout(self)
        
        # Status section
        status_group = QGroupBox("Queue Status")
        status_layout = QGridLayout(status_group)
        
        self.queue_size_label = QLabel("Queue Size: 0")
        status_layout.addWidget(self.queue_size_label, 0, 0)
        
        self.processing_label = QLabel("Status: Idle")
        status_layout.addWidget(self.processing_label, 0, 1)
        
        self.current_task_label = QLabel("Current: None")
        status_layout.addWidget(self.current_task_label, 1, 0, 1, 2)
        
        layout.addWidget(status_group)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        # Queue table
        queue_group = QGroupBox("Upload Queue")
        queue_layout = QVBoxLayout(queue_group)
        
        # Queue controls
        controls_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.clicked.connect(self.refresh_queue)
        controls_layout.addWidget(self.refresh_btn)
        
        self.clear_completed_btn = QPushButton("🧹 Clear Completed")
        self.clear_completed_btn.clicked.connect(self.clear_completed)
        controls_layout.addWidget(self.clear_completed_btn)
        
        self.clear_failed_btn = QPushButton("❌ Clear Failed")
        self.clear_failed_btn.clicked.connect(self.clear_failed)
        controls_layout.addWidget(self.clear_failed_btn)
        
        self.retry_failed_btn = QPushButton("🔄 Retry Failed")
        self.retry_failed_btn.clicked.connect(self.retry_failed)
        controls_layout.addWidget(self.retry_failed_btn)
        
        controls_layout.addStretch()
        queue_layout.addLayout(controls_layout)
        
        # Queue table
        self.queue_table = QTableWidget()
        self.queue_table.setColumnCount(6)
        self.queue_table.setHorizontalHeaderLabels([
            "Status", "Video Title", "Channel", "Created", "Uploaded", "Error"
        ])
        
        header = self.queue_table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)  # Video title column
        header.setSectionResizeMode(5, QHeaderView.Stretch)  # Error column
        
        queue_layout.addWidget(self.queue_table)
        layout.addWidget(queue_group)
    
    def setup_timer(self):
        """Setup timer for periodic updates"""
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_status)
        self.update_timer.start(2000)  # Update every 2 seconds
    
    def set_queue_manager(self, queue_manager: UploadQueueManager):
        """Set the queue manager instance"""
        self.queue_manager = queue_manager
        
        # Connect signals
        self.queue_manager.upload_started.connect(self.on_upload_started)
        self.queue_manager.upload_progress.connect(self.on_upload_progress)
        self.queue_manager.upload_completed.connect(self.on_upload_completed)
        self.queue_manager.queue_updated.connect(self.refresh_queue)
        
        self.refresh_queue()
    
    def update_status(self):
        """Update queue status"""
        if not self.queue_manager:
            return
        
        try:
            status = self.queue_manager.get_queue_status()
            
            self.queue_size_label.setText(f"Queue Size: {status.get('in_queue', 0)}")
            
            if status.get('is_processing'):
                current_task = status.get('current_task', 'Unknown')
                self.processing_label.setText("Status: Processing")
                self.current_task_label.setText(f"Current: {current_task}")
            else:
                self.processing_label.setText("Status: Idle")
                self.current_task_label.setText("Current: None")
            
        except Exception as e:
            print(f"Error updating queue status: {str(e)}")
    
    def refresh_queue(self):
        """Refresh the queue table"""
        if not self.queue_manager:
            return
        
        try:
            items = self.queue_manager.get_queue_items(limit=100)
            
            # Handle case where items is None
            if items is None:
                items = []
            
            self.queue_table.setRowCount(len(items))
            
            for row, item in enumerate(items):
                # Status
                status_icons = {
                    'pending': '⏳',
                    'processing': '🔄',
                    'completed': '✅',
                    'failed': '❌'
                }
                status_text = f"{status_icons.get(item['status'], '❓')} {item['status']}"
                self.queue_table.setItem(row, 0, QTableWidgetItem(status_text))
                
                # Video title
                clip_data = item.get('clip_data', {})
                title = clip_data.get('title', 'Unknown') if clip_data else 'Unknown'
                self.queue_table.setItem(row, 1, QTableWidgetItem(title))
                
                # Channel
                channel = item.get('channel_name', 'Unknown')
                self.queue_table.setItem(row, 2, QTableWidgetItem(channel))
                
                # Created time
                created = item.get('created_at', '')
                if created:
                    try:
                        created = datetime.fromisoformat(created).strftime('%m/%d %H:%M')
                    except:
                        pass
                self.queue_table.setItem(row, 3, QTableWidgetItem(created))
                
                # Uploaded time
                uploaded = item.get('uploaded_at', '')
                if uploaded:
                    try:
                        uploaded = datetime.fromisoformat(uploaded).strftime('%m/%d %H:%M')
                    except:
                        pass
                self.queue_table.setItem(row, 4, QTableWidgetItem(uploaded))
                
                # Error message
                error = item.get('error_message', '')
                if len(error) > 50:
                    error = error[:47] + "..."
                self.queue_table.setItem(row, 5, QTableWidgetItem(error))
            
        except Exception as e:
            print(f"Error refreshing queue: {str(e)}")
    
    def on_upload_started(self, title: str):
        """Handle upload started"""
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.current_task_label.setText(f"Current: {title}")
    
    def on_upload_progress(self, message: str, progress: int):
        """Handle upload progress"""
        self.progress_bar.setValue(progress)
    
    def on_upload_completed(self, title: str, success: bool, message: str):
        """Handle upload completed"""
        self.progress_bar.setVisible(False)
        self.current_task_label.setText("Current: None")
        
        # Show notification
        if success:
            print(f"✅ Upload completed: {title}")
        else:
            print(f"❌ Upload failed: {title} - {message}")
    
    def clear_completed(self):
        """Clear completed uploads"""
        if self.queue_manager:
            count = self.queue_manager.clear_queue('completed')
            QMessageBox.information(self, "Queue Cleared", 
                                  f"Cleared {count} completed uploads.")
    
    def clear_failed(self):
        """Clear failed uploads"""
        if self.queue_manager:
            count = self.queue_manager.clear_queue('failed')
            QMessageBox.information(self, "Queue Cleared", 
                                  f"Cleared {count} failed uploads.")
    
    def retry_failed(self):
        """Retry failed uploads"""
        if self.queue_manager:
            count = self.queue_manager.retry_failed_uploads()
            QMessageBox.information(self, "Retrying Failed", 
                                  f"Retrying {count} failed uploads.")