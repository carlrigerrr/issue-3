"""
Scheduler methods for the main application window
This module contains all the scheduler-related methods that can be mixed into the main window class
"""

from PySide6.QtWidgets import QDialog, QMessageBox, QTreeWidgetItem
from PySide6.QtCore import Qt
from ui.scheduler_window import ChannelManagerDialog, ScheduleEditDialog


def manage_channels(self):
    """Open channel management dialog"""
    try:
        dialog = ChannelManagerDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh_scheduler_data()
    except Exception as e:
        self.log(f"❌ Error opening channel manager: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to open channel manager:\n{str(e)}")

def add_schedule(self):
    """Add a new upload schedule"""
    try:
        # Check if we have channels first
        channels = self.db.get_channels()
        if not any(c['is_active'] for c in channels):
            QMessageBox.warning(self, "No Channels", 
                              "Please add and configure at least one YouTube channel first.")
            self.manage_channels()
            return
        
        dialog = ScheduleEditDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self.refresh_scheduler_data()
    except Exception as e:
        self.log(f"❌ Error adding schedule: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to add schedule:\n{str(e)}")

def edit_schedule(self):
    """Edit selected schedule"""
    try:
        selected_items = self.schedule_tree.selectedItems()
        if not selected_items:
            return
        
        item = selected_items[0]
        schedule_data = item.data(0, Qt.UserRole)
        
        if schedule_data:
            dialog = ScheduleEditDialog(self, schedule_data)
            if dialog.exec() == QDialog.Accepted:
                self.refresh_scheduler_data()
    except Exception as e:
        self.log(f"❌ Error editing schedule: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to edit schedule:\n{str(e)}")

def delete_schedule(self):
    """Delete selected schedule"""
    try:
        selected_items = self.schedule_tree.selectedItems()
        if not selected_items:
            return
        
        item = selected_items[0]
        schedule_data = item.data(0, Qt.UserRole)
        
        if schedule_data:
            reply = QMessageBox.question(
                self, "Delete Schedule",
                f"Are you sure you want to delete the schedule '{schedule_data['schedule_name']}'?",
                QMessageBox.Yes | QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                self.db.delete_schedule(schedule_data['id'])
                self.refresh_scheduler_data()
                self.log(f"🗑️ Deleted schedule: {schedule_data['schedule_name']}")
    except Exception as e:
        self.log(f"❌ Error deleting schedule: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to delete schedule:\n{str(e)}")

def on_schedule_selected(self):
    """Handle schedule selection"""
    has_selection = len(self.schedule_tree.selectedItems()) > 0
    self.edit_schedule_btn.setEnabled(has_selection)
    self.delete_schedule_btn.setEnabled(has_selection)

def start_scheduler(self):
    """Start the YouTube scheduler"""
    try:
        # Check if we have active schedules
        schedules = self.db.get_active_schedules()
        if not schedules:
            QMessageBox.warning(self, "No Schedules", 
                              "Please create at least one active schedule before starting the scheduler.")
            return
        
        if self.scheduler.start_scheduler():
            self.log("▶️ YouTube scheduler started")
        else:
            QMessageBox.warning(self, "Start Failed", "Failed to start scheduler")
    except Exception as e:
        self.log(f"❌ Error starting scheduler: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to start scheduler:\n{str(e)}")

def stop_scheduler(self):
    """Stop the YouTube scheduler"""
    try:
        if self.scheduler.stop_scheduler():
            self.log("⏸️ YouTube scheduler stopped")
        else:
            QMessageBox.warning(self, "Stop Failed", "Failed to stop scheduler")
    except Exception as e:
        self.log(f"❌ Error stopping scheduler: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to stop scheduler:\n{str(e)}")

def view_upload_queue(self):
    """View upload queue details"""
    try:
        status = self.queue_manager.get_queue_status()
        items = self.queue_manager.get_queue_items(limit=20)
        
        message = f"📊 Upload Queue Status:\n\n"
        message += f"Total in queue: {status.get('in_queue', 0)}\n"
        message += f"Pending: {status.get('pending', 0)}\n"
        message += f"Processing: {status.get('processing', 0)}\n"
        message += f"Completed: {status.get('completed', 0)}\n"
        message += f"Failed: {status.get('failed', 0)}\n\n"
        
        if status.get('is_processing'):
            current = status.get('current_task', 'Unknown')
            message += f"Currently processing: {current}\n\n"
        
        if items:
            message += "Recent items:\n"
            for item in items[:5]:
                clip_data = item.get('clip_data', {})
                title = clip_data.get('title', 'Unknown') if clip_data else 'Unknown'
                status_icon = {'pending': '⏳', 'processing': '🔄', 'completed': '✅', 'failed': '❌'}.get(item['status'], '❓')
                message += f"  {status_icon} {title[:40]}...\n"
        
        QMessageBox.information(self, "Upload Queue", message)
    except Exception as e:
        self.log(f"❌ Error viewing queue: {str(e)}")
        QMessageBox.critical(self, "Error", f"Failed to view queue:\n{str(e)}")

def refresh_scheduler_data(self):
    """Refresh scheduler UI data"""
    try:
        # Update channel status
        channels = self.db.get_channels()
        active_channels = [c for c in channels if c['is_active']]
        
        if active_channels:
            self.channel_status_label.setText(f"{len(active_channels)} active channel(s)")
            self.channel_status_label.setStyleSheet("color: green; font-size: 10px; font-weight: bold;")
        else:
            self.channel_status_label.setText("No channels configured")
            self.channel_status_label.setStyleSheet("color: gray; font-size: 10px; font-style: italic;")
        
        # Update schedule tree
        self.schedule_tree.clear()
        schedules = self.db.get_schedules()
        
        for channel in active_channels:
            channel_item = QTreeWidgetItem([f"📺 {channel['channel_name']}", "", ""])
            self.schedule_tree.addTopLevelItem(channel_item)
            
            channel_schedules = [s for s in schedules if s['channel_id'] == channel['id']]
            for schedule in channel_schedules:
                status_text = "🟢 Active" if schedule['is_active'] else "🔴 Inactive"
                
                # Calculate next run time
                next_run = "Not scheduled"
                if schedule['is_active']:
                    days = ", ".join(schedule['days_of_week'])
                    next_run = f"{days} at {schedule['upload_time']}"
                
                schedule_item = QTreeWidgetItem([
                    f"📅 {schedule['schedule_name']}", 
                    status_text, 
                    next_run
                ])
                schedule_item.setData(0, Qt.UserRole, schedule)
                channel_item.addChild(schedule_item)
            
            channel_item.setExpanded(True)
        
        # Update statistics
        stats = self.db.get_statistics()
        stats_text = f"📈 {stats.get('active_channels', 0)} channels, "
        stats_text += f"{stats.get('active_schedules', 0)} schedules, "
        stats_text += f"{stats.get('total_uploads', 0)} uploads"
        self.stats_label.setText(stats_text)
        
    except Exception as e:
        self.log(f"❌ Error refreshing scheduler data: {str(e)}")

# Scheduler Signal Handlers
def on_scheduler_started(self):
    """Handle scheduler started signal"""
    self.scheduler_status_label.setText("📊 Scheduler Status: Running")
    self.scheduler_status_label.setStyleSheet("color: green; font-weight: bold;")
    self.start_scheduler_btn.setEnabled(False)
    self.stop_scheduler_btn.setEnabled(True)

def on_scheduler_stopped(self):
    """Handle scheduler stopped signal"""
    self.scheduler_status_label.setText("📊 Scheduler Status: Stopped")
    self.scheduler_status_label.setStyleSheet("color: red; font-weight: bold;")
    self.start_scheduler_btn.setEnabled(True)
    self.stop_scheduler_btn.setEnabled(False)

def on_scheduler_status_changed(self, status: str):
    """Handle scheduler status change"""
    self.log(f"🎛️ Scheduler: {status}")

def on_job_started(self, job_name: str):
    """Handle job started signal"""
    self.log(f"🚀 Started job: {job_name}")
    self.scheduler_status_label.setText(f"📊 Scheduler Status: Processing {job_name}")

def on_job_completed(self, job_name: str, success: bool, message: str):
    """Handle job completed signal"""
    if success:
        self.log(f"✅ Completed job: {job_name} - {message}")
    else:
        self.log(f"❌ Failed job: {job_name} - {message}")
    
    self.scheduler_status_label.setText("📊 Scheduler Status: Running")
    self.refresh_scheduler_data()


# Function to inject scheduler methods into a class
def add_scheduler_methods_to_class(cls):
    """Add all scheduler methods to a class"""
    cls.manage_channels = manage_channels
    cls.add_schedule = add_schedule
    cls.edit_schedule = edit_schedule
    cls.delete_schedule = delete_schedule
    cls.on_schedule_selected = on_schedule_selected
    cls.start_scheduler = start_scheduler
    cls.stop_scheduler = stop_scheduler
    cls.view_upload_queue = view_upload_queue
    cls.refresh_scheduler_data = refresh_scheduler_data
    cls.on_scheduler_started = on_scheduler_started
    cls.on_scheduler_stopped = on_scheduler_stopped
    cls.on_scheduler_status_changed = on_scheduler_status_changed
    cls.on_job_started = on_job_started
    cls.on_job_completed = on_job_completed