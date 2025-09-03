"""
UI Enhancement utilities for better user feedback during background operations
"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QProgressBar, QPushButton
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QMovie, QPixmap


class LoadingIndicator(QWidget):
    """A simple loading indicator widget"""
    
    def __init__(self, message="Loading...", parent=None):
        super().__init__(parent)
        self.setup_ui(message)
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_dots)
        self.dots = 0
        self.base_message = message
    
    def setup_ui(self, message):
        """Setup the loading indicator UI"""
        layout = QHBoxLayout(self)
        
        self.label = QLabel(message)
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)
    
    def start(self):
        """Start the loading animation"""
        self.timer.start(500)  # Update every 500ms
        self.setVisible(True)
    
    def stop(self):
        """Stop the loading animation"""
        self.timer.stop()
        self.setVisible(False)
    
    def update_dots(self):
        """Update the loading dots animation"""
        self.dots = (self.dots + 1) % 4
        dots_text = "." * self.dots
        self.label.setText(f"{self.base_message}{dots_text}")


class ButtonStateManager:
    """Manages button states during background operations"""
    
    @staticmethod
    def set_loading(button, loading_text="🔄 Loading..."):
        """Set button to loading state"""
        if button:
            button.setEnabled(False)
            button.original_text = button.text()
            button.setText(loading_text)
    
    @staticmethod
    def reset_button(button):
        """Reset button to original state"""
        if button and hasattr(button, 'original_text'):
            button.setEnabled(True)
            button.setText(button.original_text)
            delattr(button, 'original_text')


class OperationFeedback:
    """Provides feedback for long-running operations"""
    
    @staticmethod
    def show_operation_started(parent, message="Operation started..."):
        """Show feedback when operation starts"""
        if hasattr(parent, 'log'):
            parent.log(f"🔄 {message}")
    
    @staticmethod
    def show_operation_completed(parent, success, message):
        """Show feedback when operation completes"""
        if hasattr(parent, 'log'):
            if success:
                parent.log(f"✅ {message}")
            else:
                parent.log(f"❌ {message}")


def smooth_enable_disable(widget, enable=True, duration=200):
    """Smoothly enable/disable a widget with animation"""
    try:
        # Create opacity animation
        animation = QPropertyAnimation(widget, b"opacity")
        animation.setDuration(duration)
        animation.setEasingCurve(QEasingCurve.InOutQuad)
        
        if enable:
            animation.setStartValue(0.5)
            animation.setEndValue(1.0)
            widget.setEnabled(True)
        else:
            animation.setStartValue(1.0)
            animation.setEndValue(0.5)
            animation.finished.connect(lambda: widget.setEnabled(False))
        
        animation.start()
    except:
        # Fallback to immediate enable/disable
        widget.setEnabled(enable)
