from PySide6.QtWidgets import QScrollArea, QWidget, QVBoxLayout, QFrame
from PySide6.QtCore import Qt

class ScrollableFrame(QScrollArea):
    """Scrollable frame widget for PySide6"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Create the widget that will contain the content
        self.content_widget = QWidget()
        self.setWidget(self.content_widget)
        self.setWidgetResizable(True)
        
        # Create layout for the content widget
        self.layout = QVBoxLayout(self.content_widget)
        self.layout.setAlignment(Qt.AlignTop)
        
        # Set scroll area properties
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFrameShape(QFrame.NoFrame)
    
    def add_widget(self, widget):
        """Add a widget to the scrollable frame"""
        self.layout.addWidget(widget)
    
    def clear(self):
        """Clear all widgets from the frame"""
        while self.layout.count():
            child = self.layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater() 