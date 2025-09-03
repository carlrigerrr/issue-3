from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, 
                               QLabel, QPushButton, QLineEdit, QSpinBox, QComboBox, 
                               QCheckBox, QGroupBox, QDialog, QDialogButtonBox,
                               QMessageBox, QFileDialog, QTextEdit, QTabWidget)
from PySide6.QtCore import Qt
from config import *
from utils.background_workers import TwitchTestWorker, SettingsSaveWorker, SystemHealthWorker
from utils.ui_helpers import ButtonStateManager, OperationFeedback
import os
import json

class SettingsWindow(QDialog):
    """Settings window for PySide6"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("⚙️ Settings")
        self.setModal(True)
        self.resize(700, 500)
        
        # Initialize worker threads as None
        self.twitch_test_worker = None
        self.settings_save_worker = None
        self.health_check_worker = None
        
        self.setup_ui()
        self.load_current_settings()
    
    def setup_ui(self):
        """Setup the settings UI"""
        layout = QVBoxLayout(self)
        
        # Create tab widget
        tab_widget = QTabWidget()
        layout.addWidget(tab_widget)
        
        # Create tabs
        self.setup_general_tab(tab_widget)
        self.setup_advanced_tab(tab_widget)
        
        # Add buttons
        button_layout = QHBoxLayout()
        
        save_btn = QPushButton("💾 Save Settings")
        save_btn.clicked.connect(self.save_settings)
        button_layout.addWidget(save_btn)
        
        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
    
    def load_current_settings(self):
        """Load current settings from the main application"""
        try:
            # Load Twitch credentials if available
            if self.parent and hasattr(self.parent, 'twitch_api'):
                if self.parent.twitch_api.client_id:
                    self.twitch_client_id_input.setText(self.parent.twitch_api.client_id)
                if self.parent.twitch_api.client_secret:
                    self.twitch_client_secret_input.setText(self.parent.twitch_api.client_secret)
                    
        except Exception as e:
            # Silently handle any errors during loading
            pass
    
    def setup_general_tab(self, tab_widget):
        """Setup general settings tab"""
        general_tab = QWidget()
        layout = QVBoxLayout(general_tab)
        
        # Twitch settings
        twitch_group = QGroupBox("🎮 Twitch Settings")
        twitch_layout = QGridLayout(twitch_group)
        
        twitch_layout.addWidget(QLabel("Client ID:"), 0, 0)
        self.twitch_client_id_input = QLineEdit(DEFAULT_CLIENT_ID)
        twitch_layout.addWidget(self.twitch_client_id_input, 0, 1)
        
        twitch_layout.addWidget(QLabel("Client Secret:"), 1, 0)
        self.twitch_client_secret_input = QLineEdit(DEFAULT_CLIENT_SECRET)
        self.twitch_client_secret_input.setEchoMode(QLineEdit.Password)
        twitch_layout.addWidget(self.twitch_client_secret_input, 1, 1)
        
        # Test Twitch credentials button
        self.test_twitch_btn = QPushButton("🧪 Test Twitch Key")
        self.test_twitch_btn.clicked.connect(self.test_twitch_credentials)
        twitch_layout.addWidget(self.test_twitch_btn, 2, 0, 1, 2)  # Span 2 columns
        
        layout.addWidget(twitch_group)
        
        # Excel settings
        excel_group = QGroupBox("📊 Excel Tracking")
        excel_layout = QVBoxLayout(excel_group)
        
        self.use_excel_checkbox = QCheckBox("Enable Excel tracking")
        self.use_excel_checkbox.setChecked(False)
        excel_layout.addWidget(self.use_excel_checkbox)
        
        excel_file_layout = QHBoxLayout()
        excel_file_layout.addWidget(QLabel("Excel file:"))
        self.excel_file_input = QLineEdit()
        self.excel_file_input.setPlaceholderText("Select Excel file for tracking...")
        excel_file_layout.addWidget(self.excel_file_input)
        
        self.excel_browse_btn = QPushButton("Browse")
        self.excel_browse_btn.clicked.connect(self.browse_excel_file)
        excel_file_layout.addWidget(self.excel_browse_btn)
        
        excel_layout.addLayout(excel_file_layout)
        layout.addWidget(excel_group)
        
        layout.addStretch()
        tab_widget.addTab(general_tab, "🔧 General")
    
    def setup_advanced_tab(self, tab_widget):
        """Setup advanced settings tab"""
        advanced_tab = QWidget()
        layout = QVBoxLayout(advanced_tab)
        
        # API settings
        api_group = QGroupBox("🔌 API Settings")
        api_layout = QGridLayout(api_group)
        
        api_layout.addWidget(QLabel("API timeout (seconds):"), 0, 0)
        self.api_timeout_spin = QSpinBox()
        self.api_timeout_spin.setRange(5, 60)
        self.api_timeout_spin.setValue(API_TIMEOUT)
        api_layout.addWidget(self.api_timeout_spin, 0, 1)
        
        api_layout.addWidget(QLabel("Download timeout (seconds):"), 1, 0)
        self.download_timeout_spin = QSpinBox()
        self.download_timeout_spin.setRange(30, 300)
        self.download_timeout_spin.setValue(DOWNLOAD_TIMEOUT)
        api_layout.addWidget(self.download_timeout_spin, 1, 1)
        
        layout.addWidget(api_group)
        
        # System info
        system_group = QGroupBox("💻 System Information")
        system_layout = QVBoxLayout(system_group)
        
        self.system_info_text = QTextEdit()
        self.system_info_text.setReadOnly(True)
        self.system_info_text.setMaximumHeight(150)
        self.update_system_info()
        system_layout.addWidget(self.system_info_text)
        
        layout.addWidget(system_group)
        
        layout.addStretch()
        tab_widget.addTab(advanced_tab, "⚙️ Advanced")
    
    def browse_excel_file(self):
        """Browse for Excel file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Excel File", "", "Excel Files (*.xlsx *.xls)"
        )
        if file_path:
            self.excel_file_input.setText(file_path)
    
    def update_system_info(self):
        """Update system information display using background thread"""
        # Show loading message
        self.system_info_text.setText("🔄 Checking system information...")
        
        # Create and start background worker
        self.health_check_worker = SystemHealthWorker()
        self.health_check_worker.health_completed.connect(self.on_health_check_completed)
        self.health_check_worker.finished.connect(self.on_health_check_finished)
        self.health_check_worker.start()
    
    def on_health_check_completed(self, info_text):
        """Handle health check completion"""
        self.system_info_text.setText(info_text)
    
    def on_health_check_finished(self):
        """Handle health check thread cleanup"""
        if self.health_check_worker:
            self.health_check_worker.deleteLater()
            self.health_check_worker = None
    
    def test_twitch_credentials(self):
        """Test Twitch API credentials using background thread"""
        client_id = self.twitch_client_id_input.text().strip()
        client_secret = self.twitch_client_secret_input.text().strip()
        
        if not client_id or not client_secret:
            QMessageBox.warning(self, "Missing Credentials", "Please enter both Client ID and Client Secret!")
            return
        
        # Use ButtonStateManager for better UX
        ButtonStateManager.set_loading(self.test_twitch_btn, "🔄 Testing...")
        OperationFeedback.show_operation_started(self.parent, "Testing Twitch API credentials")
        
        # Create and start background worker
        self.twitch_test_worker = TwitchTestWorker(client_id, client_secret)
        self.twitch_test_worker.test_completed.connect(self.on_twitch_test_completed)
        self.twitch_test_worker.finished.connect(self.on_twitch_test_finished)
        self.twitch_test_worker.start()
    
    def on_twitch_test_completed(self, success, message):
        """Handle Twitch test completion"""
        OperationFeedback.show_operation_completed(self.parent, success, message)
        
        if success:
            QMessageBox.information(self, "✅ Success", message)
        else:
            QMessageBox.critical(self, "❌ Error", message)
    
    def on_twitch_test_finished(self):
        """Handle Twitch test thread cleanup"""
        # Use ButtonStateManager to reset button
        ButtonStateManager.reset_button(self.test_twitch_btn)
        
        # Clean up worker
        if self.twitch_test_worker:
            self.twitch_test_worker.deleteLater()
            self.twitch_test_worker = None
    
    def save_settings(self):
        """Save settings using background thread"""
        try:
            # Prepare settings data
            settings_data = {}
            
            # Collect Twitch credentials
            twitch_client_id = self.twitch_client_id_input.text().strip()
            twitch_client_secret = self.twitch_client_secret_input.text().strip()
            
            if twitch_client_id and twitch_client_secret:
                settings_data['twitch'] = {
                    'client_id': twitch_client_id,
                    'client_secret': twitch_client_secret
                }
            
            # Find and manage save button state
            save_btn = None
            for child in self.findChildren(QPushButton):
                if "Save" in child.text():
                    save_btn = child
                    break
            
            ButtonStateManager.set_loading(save_btn, "💾 Saving...")
            OperationFeedback.show_operation_started(self.parent, "Saving settings")
            
            # Create and start background worker
            self.settings_save_worker = SettingsSaveWorker(settings_data, CREDENTIALS_DIR)
            self.settings_save_worker.save_completed.connect(self.on_settings_save_completed)
            self.settings_save_worker.finished.connect(self.on_settings_save_finished)
            self.settings_save_worker.start()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error preparing settings: {str(e)}")
    
    def on_settings_save_completed(self, success, message):
        """Handle settings save completion"""
        OperationFeedback.show_operation_completed(self.parent, success, message)
        
        if success:
            # Update main application
            if self.parent and hasattr(self.parent, 'twitch_api'):
                twitch_client_id = self.twitch_client_id_input.text().strip()
                twitch_client_secret = self.twitch_client_secret_input.text().strip()
                if twitch_client_id and twitch_client_secret:
                    self.parent.twitch_api.client_id = twitch_client_id
                    self.parent.twitch_api.client_secret = twitch_client_secret
            
            QMessageBox.information(self, "Success", message)
            self.accept()
        else:
            QMessageBox.critical(self, "Error", message)
    
    def on_settings_save_finished(self):
        """Handle settings save thread cleanup"""
        # Reset save button using ButtonStateManager
        for child in self.findChildren(QPushButton):
            if "Save" in child.text() or hasattr(child, 'original_text'):
                ButtonStateManager.reset_button(child)
                break
        
        # Clean up worker
        if self.settings_save_worker:
            self.settings_save_worker.deleteLater()
            self.settings_save_worker = None
    
    def closeEvent(self, event):
        """Handle dialog close event and cleanup threads"""
        # Stop and cleanup any running workers
        if self.twitch_test_worker and self.twitch_test_worker.isRunning():
            self.twitch_test_worker.terminate()
            self.twitch_test_worker.wait()
            self.twitch_test_worker.deleteLater()
        
        if self.settings_save_worker and self.settings_save_worker.isRunning():
            self.settings_save_worker.terminate()
            self.settings_save_worker.wait()
            self.settings_save_worker.deleteLater()
        
        if self.health_check_worker and self.health_check_worker.isRunning():
            self.health_check_worker.terminate()
            self.health_check_worker.wait()
            self.health_check_worker.deleteLater()
        
        # Accept the close event
        event.accept()