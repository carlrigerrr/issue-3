import os
import time
import threading
from datetime import datetime
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass, field
from queue import Queue, Empty

from PySide6.QtCore import QObject, Signal, QTimer

from .database import YouTubeSchedulerDB
from .youtube_api import YouTubeAPI

@dataclass
class UploadTask:
    """Represents a video upload task"""
    queue_id: int
    schedule_id: int
    video_path: str
    clip_data: Dict
    youtube_config: Dict
    credentials_file: str
    channel_name: str
    retry_count: int = 0
    max_retries: int = 3
    created_at: datetime = field(default_factory=datetime.now)

class UploadQueueManager(QObject):
    """Manages the upload queue and processes uploads sequentially"""
    
    # Signals for UI updates
    upload_started = Signal(str)  # video title
    upload_progress = Signal(str, int)  # message, progress percentage
    upload_completed = Signal(str, bool, str)  # video title, success, message
    queue_updated = Signal()
    queue_cleared = Signal()
    
    def __init__(self):
        super().__init__()
        self.db = YouTubeSchedulerDB()
        self.is_processing = False
        self.current_task = None
        self.processing_thread = None
        self.stop_requested = False
        
        # Processing queue
        self.task_queue = Queue()
        self.processing_lock = threading.Lock()
        
        # Timer for checking queue
        self.queue_timer = QTimer()
        self.queue_timer.timeout.connect(self.check_queue)
        self.queue_timer.start(5000)  # Check every 5 seconds
        
        # Load pending tasks on startup
        self._load_pending_tasks()
    
    def _load_pending_tasks(self):
        """Load pending tasks from database on startup"""
        try:
            pending_items = self.db.get_queue_items('pending')
            for item in pending_items:
                # Convert database item to upload task
                task = self._create_upload_task(item)
                if task:
                    self.task_queue.put(task)
            
            if pending_items:
                self.queue_updated.emit()
                
        except Exception as e:
            print(f"Error loading pending tasks: {str(e)}")
    
    def _create_upload_task(self, queue_item: Dict) -> Optional[UploadTask]:
        """Create an upload task from queue database item"""
        try:
            # Get schedule info for the task
            schedule = None
            schedules = self.db.get_schedules()
            for s in schedules:
                if s['id'] == queue_item['schedule_id']:
                    schedule = s
                    break
            
            if not schedule:
                return None
            
            # Get channel info
            channel = self.db.get_channel(schedule['channel_id'])
            if not channel:
                return None
            
            youtube_config = {
                'privacy_status': schedule['privacy_status'],
                'title_template': schedule['title_template'],
                'description_template': schedule['description_template'],
                'tags': schedule['tags']
            }
            
            return UploadTask(
                queue_id=queue_item['id'],
                schedule_id=queue_item['schedule_id'],
                video_path=queue_item['video_path'],
                clip_data=queue_item['clip_data'],
                youtube_config=youtube_config,
                credentials_file=channel['credentials_file'],
                channel_name=channel['channel_name'],
                retry_count=queue_item.get('retry_count', 0)
            )
            
        except Exception as e:
            print(f"Error creating upload task: {str(e)}")
            return None
    
    def add_to_queue(self, schedule_id: int, video_path: str, clip_data: Dict) -> bool:
        """Add a video to the upload queue"""
        try:
            # Add to database first
            queue_id = self.db.add_to_queue(schedule_id, video_path, clip_data)
            
            # Create upload task
            queue_item = {
                'id': queue_id,
                'schedule_id': schedule_id,
                'video_path': video_path,
                'clip_data': clip_data,
                'retry_count': 0
            }
            
            task = self._create_upload_task(queue_item)
            if task:
                self.task_queue.put(task)
                self.queue_updated.emit()
                return True
            
            return False
            
        except Exception as e:
            print(f"Error adding to queue: {str(e)}")
            return False
    
    def check_queue(self):
        """Check if there are tasks to process"""
        if (not self.is_processing and 
            not self.task_queue.empty() and 
            not self.stop_requested):
            self.start_processing()
    
    def start_processing(self):
        """Start processing the upload queue"""
        if self.is_processing:
            return
        
        with self.processing_lock:
            if self.is_processing:  # Double check after acquiring lock
                return
            
            self.is_processing = True
            self.stop_requested = False
            
            # Start processing thread
            self.processing_thread = threading.Thread(target=self._process_queue)
            self.processing_thread.daemon = True
            self.processing_thread.start()
    
    def stop_processing(self):
        """Stop processing the upload queue"""
        self.stop_requested = True
        
        # Wait for current upload to finish
        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join(timeout=30)  # Wait up to 30 seconds
    
    def _process_queue(self):
        """Process upload tasks from the queue"""
        try:
            while not self.stop_requested:
                try:
                    # Get next task (with timeout to allow checking stop_requested)
                    task = self.task_queue.get(timeout=1.0)
                    
                    if self.stop_requested:
                        # Put the task back in queue if we're stopping
                        self.task_queue.put(task)
                        break
                    
                    self.current_task = task
                    self._process_upload_task(task)
                    
                    # Mark task as done
                    self.task_queue.task_done()
                    
                except Empty:
                    # No tasks in queue, continue checking
                    continue
                except Exception as e:
                    print(f"Error processing queue: {str(e)}")
                    continue
            
        finally:
            self.is_processing = False
            self.current_task = None
    
    def _process_upload_task(self, task: UploadTask):
        """Process a single upload task"""
        video_title = task.clip_data.get('title', 'Unknown Video')
        
        try:
            # Update database status
            self.db.update_queue_item(task.queue_id, status='processing')
            self.upload_started.emit(video_title)
            
            # Check if video file exists
            if not os.path.exists(task.video_path):
                raise Exception(f"Video file not found: {task.video_path}")
            
            # Initialize YouTube API
            youtube_api = YouTubeAPI()
            credentials_path = os.path.join("credentials", "youtube", task.credentials_file)
            
            self.upload_progress.emit("Authenticating with YouTube...", 10)
            
            success, auth_message = youtube_api.authenticate(credentials_path)
            if not success:
                raise Exception(f"YouTube authentication failed: {auth_message}")
            
            self.upload_progress.emit("Preparing video metadata...", 20)
            
            # Format title and description
            title = self._format_template(
                task.youtube_config['title_template'],
                task.clip_data
            )
            
            description = self._format_template(
                task.youtube_config['description_template'],
                task.clip_data
            )
            
            # Parse tags
            tags = [tag.strip() for tag in task.youtube_config['tags'].split(',') if tag.strip()]
            
            self.upload_progress.emit("Starting upload to YouTube...", 30)
            
            # Upload video with progress callback
            def upload_progress_callback(message):
                # Extract progress percentage from message if possible
                progress = 50  # Default progress
                if "progress:" in message.lower():
                    try:
                        # Try to extract percentage from message
                        parts = message.lower().split("progress:")
                        if len(parts) > 1:
                            percent_part = parts[1].strip().split()[0].replace('%', '')
                            progress = min(30 + int(float(percent_part) * 0.6), 90)
                    except:
                        pass
                
                self.upload_progress.emit(message, progress)
            
            upload_success, result = youtube_api.upload_video(
                video_path=task.video_path,
                title=title,
                description=description,
                tags=tags,
                privacy_status=task.youtube_config['privacy_status'],
                log_func=upload_progress_callback
            )
            
            if upload_success:
                # Upload successful
                self.upload_progress.emit("Upload completed successfully!", 100)
                
                # Update database
                self.db.update_queue_item(
                    task.queue_id,
                    status='completed',
                    uploaded_at=datetime.now(),
                    youtube_video_id=result['video_id'],
                    youtube_url=result['video_url']
                )
                
                # Clean up video file if requested
                self._cleanup_video_file(task.video_path)
                
                self.upload_completed.emit(video_title, True, 
                                         f"Successfully uploaded: {result['video_url']}")
                
            else:
                # Upload failed
                error_message = str(result)
                
                # Check if we should retry
                if task.retry_count < task.max_retries and self._should_retry_error(error_message):
                    task.retry_count += 1
                    
                    # Update retry count in database
                    self.db.update_queue_item(
                        task.queue_id,
                        retry_count=task.retry_count,
                        error_message=error_message
                    )
                    
                    # Add back to queue for retry
                    retry_delay = min(task.retry_count * 300, 1800)  # Max 30 min delay
                    self.upload_progress.emit(f"Upload failed, retrying in {retry_delay//60} minutes...", 0)
                    
                    # Schedule retry (using QTimer)
                    def schedule_retry():
                        self.task_queue.put(task)
                        self.queue_updated.emit()
                    
                    QTimer.singleShot(retry_delay * 1000, schedule_retry)
                    
                else:
                    # Max retries reached or non-retryable error
                    self.db.update_queue_item(
                        task.queue_id,
                        status='failed',
                        error_message=error_message,
                        retry_count=task.retry_count
                    )
                    
                    self.upload_completed.emit(video_title, False, error_message)
            
        except Exception as e:
            error_message = str(e)
            
            # Update database with error
            self.db.update_queue_item(
                task.queue_id,
                status='failed',
                error_message=error_message
            )
            
            self.upload_completed.emit(video_title, False, error_message)
        
        finally:
            self.queue_updated.emit()
    
    def _format_template(self, template: str, clip_data: Dict) -> str:
        """Format a template string with clip data"""
        if not template:
            return clip_data.get('title', 'Untitled Video')
        
        try:
            return template.format(
                original_title=clip_data.get('title', 'Untitled'),
                broadcaster=clip_data.get('broadcaster_name', 'Unknown'),
                views=clip_data.get('view_count', 0),
                date=datetime.now().strftime('%Y-%m-%d'),
                time=datetime.now().strftime('%H:%M')
            )
        except Exception:
            return clip_data.get('title', 'Untitled Video')
    
    def _should_retry_error(self, error_message: str) -> bool:
        """Determine if an error should be retried"""
        # Don't retry quota exceeded errors
        if "quotaExceeded" in error_message:
            return False
        
        # Don't retry authentication errors
        if "authentication" in error_message.lower():
            return False
        
        # Don't retry file not found errors
        if "not found" in error_message.lower():
            return False
        
        # Retry network/temporary errors
        retry_keywords = [
            "timeout", "connection", "network", "temporary", 
            "service unavailable", "internal error"
        ]
        
        return any(keyword in error_message.lower() for keyword in retry_keywords)
    
    def _cleanup_video_file(self, video_path: str):
        """Clean up video file after successful upload"""
        try:
            # Only delete if it's in the scheduled output directory
            if "output/scheduled" in video_path.replace("\\", "/"):
                if os.path.exists(video_path):
                    os.remove(video_path)
        except Exception as e:
            print(f"Error cleaning up video file: {str(e)}")
    
    # Public API methods
    def get_queue_status(self) -> Dict:
        """Get current queue status"""
        try:
            queue_items = self.db.get_queue_items()
            
            stats = {
                'total': len(queue_items),
                'pending': len([i for i in queue_items if i['status'] == 'pending']),
                'processing': len([i for i in queue_items if i['status'] == 'processing']),
                'completed': len([i for i in queue_items if i['status'] == 'completed']),
                'failed': len([i for i in queue_items if i['status'] == 'failed']),
                'in_queue': self.task_queue.qsize(),
                'is_processing': self.is_processing,
                'current_task': self.current_task.clip_data.get('title', 'Unknown') if self.current_task else None
            }
            
            return stats
            
        except Exception as e:
            print(f"Error getting queue status: {str(e)}")
            return {}
    
    def get_queue_items(self, status: str = None, limit: int = 50) -> List[Dict]:
        """Get queue items with optional filtering"""
        try:
            items = self.db.get_queue_items(status)
            return items[:limit] if limit else items
        except Exception as e:
            print(f"Error getting queue items: {str(e)}")
            return []
    
    def clear_queue(self, status: str = None) -> int:
        """Clear queue items by status"""
        try:
            # Stop processing if clearing all or pending items
            if status in [None, 'pending']:
                self.stop_processing()
                
                # Clear in-memory queue
                while not self.task_queue.empty():
                    try:
                        self.task_queue.get_nowait()
                        self.task_queue.task_done()
                    except Empty:
                        break
            
            count = self.db.clear_queue(status)
            self.queue_updated.emit()
            self.queue_cleared.emit()
            
            return count
            
        except Exception as e:
            print(f"Error clearing queue: {str(e)}")
            return 0
    
    def retry_failed_uploads(self) -> int:
        """Retry all failed uploads"""
        try:
            failed_items = self.db.get_queue_items('failed')
            retry_count = 0
            
            for item in failed_items:
                # Reset status to pending
                self.db.update_queue_item(
                    item['id'], 
                    status='pending', 
                    retry_count=0,
                    error_message=None
                )
                
                # Add back to queue
                task = self._create_upload_task(item)
                if task:
                    task.retry_count = 0  # Reset retry count
                    self.task_queue.put(task)
                    retry_count += 1
            
            if retry_count > 0:
                self.queue_updated.emit()
            
            return retry_count
            
        except Exception as e:
            print(f"Error retrying failed uploads: {str(e)}")
            return 0
    
    def pause_processing(self):
        """Pause queue processing"""
        self.stop_requested = True
    
    def resume_processing(self):
        """Resume queue processing"""
        self.stop_requested = False
        if not self.is_processing and not self.task_queue.empty():
            self.start_processing()
    
    def get_current_task_info(self) -> Optional[Dict]:
        """Get information about the currently processing task"""
        if not self.current_task:
            return None
        
        return {
            'video_title': self.current_task.clip_data.get('title', 'Unknown'),
            'channel_name': self.current_task.channel_name,
            'retry_count': self.current_task.retry_count,
            'started_at': self.current_task.created_at.isoformat()
        }