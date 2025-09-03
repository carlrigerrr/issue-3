import sqlite3
import os
import json
from datetime import datetime
from typing import Optional, List, Dict, Tuple
from config import YOUTUBE_DATABASE_FILE

class YouTubeSchedulerDB:
    """Database manager for YouTube scheduler functionality"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or YOUTUBE_DATABASE_FILE
        self.ensure_database_exists()
    
    def ensure_database_exists(self):
        """Create database and tables if they don't exist"""
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            self.create_tables(conn)
    
    def create_tables(self, conn):
        """Create all required tables"""
        
        # Check if we need to migrate existing tables
        self._migrate_tables(conn)
        
        # YouTube Channels Table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_name TEXT UNIQUE NOT NULL,
            credentials_file TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1,
            created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_upload TIMESTAMP,
            upload_count INTEGER DEFAULT 0
        )
        """)
        
        # Upload Schedules Table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id INTEGER NOT NULL,
            schedule_name TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1,
            
            -- Schedule Settings
            days_of_week TEXT NOT NULL,  -- JSON: ["Monday", "Tuesday"]
            upload_time TEXT NOT NULL,   -- "14:00" (24-hour format)
            
            -- Video Settings
            videos_per_upload INTEGER DEFAULT 1,
            portrait_count INTEGER DEFAULT 0,
            landscape_count INTEGER DEFAULT 1,
            
            -- Twitch Source Settings
            game_url TEXT,
            min_views INTEGER DEFAULT 100,
            max_views INTEGER DEFAULT 5000,
            days_back INTEGER DEFAULT 7,
            language_filter TEXT DEFAULT 'all',
            duration_filter TEXT DEFAULT 'all',
            
            -- Portrait Settings (JSON)
            portrait_settings TEXT,
            
            -- YouTube Settings
            privacy_status TEXT DEFAULT 'private',
            title_template TEXT,
            description_template TEXT,
            tags TEXT,  -- Comma-separated
            
            -- Additional settings
            use_excel BOOLEAN DEFAULT 1,
            
            created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_run TIMESTAMP,
            
            FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE CASCADE
        )
        """)
        
        # Upload Queue Table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS upload_queue (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_id INTEGER NOT NULL,
            video_path TEXT NOT NULL,
            clip_data TEXT,  -- JSON
            status TEXT DEFAULT 'pending',  -- pending, processing, completed, failed
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            uploaded_at TIMESTAMP,
            youtube_video_id TEXT,
            youtube_url TEXT,
            error_message TEXT,
            retry_count INTEGER DEFAULT 0,
            
            FOREIGN KEY (schedule_id) REFERENCES schedules(id) ON DELETE CASCADE
        )
        """)
        
        # Scheduler State Table
        conn.execute("""
        CREATE TABLE IF NOT EXISTS scheduler_state (
            id INTEGER PRIMARY KEY,
            is_running BOOLEAN DEFAULT 0,
            started_at TIMESTAMP,
            last_check TIMESTAMP,
            total_uploads INTEGER DEFAULT 0,
            failed_uploads INTEGER DEFAULT 0
        )
        """)
        
        # Initialize scheduler state if not exists
        conn.execute("""
        INSERT OR IGNORE INTO scheduler_state (id, is_running, total_uploads, failed_uploads)
        VALUES (1, 0, 0, 0)
        """)
        
        conn.commit()
    
    # Channel Management
    def add_channel(self, channel_name: str, credentials_file: str) -> int:
        """Add a new YouTube channel"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
            INSERT INTO channels (channel_name, credentials_file, created_date)
            VALUES (?, ?, ?)
            """, (channel_name, credentials_file, datetime.now()))
            conn.commit()
            return cursor.lastrowid
    
    def get_channels(self) -> List[Dict]:
        """Get all YouTube channels"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
            SELECT * FROM channels ORDER BY created_date DESC
            """)
            return [dict(row) for row in cursor.fetchall()]
    
    def get_channel(self, channel_id: int) -> Optional[Dict]:
        """Get a specific channel by ID"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM channels WHERE id = ?", (channel_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def update_channel(self, channel_id: int, **kwargs) -> bool:
        """Update channel information"""
        if not kwargs:
            return False
            
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [channel_id]
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(f"""
            UPDATE channels SET {set_clause} WHERE id = ?
            """, values)
            conn.commit()
            return cursor.rowcount > 0
    
    def delete_channel(self, channel_id: int) -> bool:
        """Delete a channel and all its schedules"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    # Schedule Management
    def add_schedule(self, channel_id: int, schedule_config: Dict) -> int:
        """Add a new upload schedule"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
            INSERT INTO schedules (
                channel_id, schedule_name, days_of_week, upload_time,
                videos_per_upload, portrait_count, landscape_count,
                game_url, min_views, max_views, days_back,
                language_filter, duration_filter, portrait_settings,
                privacy_status, title_template, description_template, tags,
                use_excel
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                channel_id,
                schedule_config.get('schedule_name'),
                json.dumps(schedule_config.get('days_of_week', [])),
                schedule_config.get('upload_time'),
                schedule_config.get('videos_per_upload', 1),
                schedule_config.get('portrait_count', 0),
                schedule_config.get('landscape_count', 1),
                schedule_config.get('game_url'),
                schedule_config.get('min_views', 100),
                schedule_config.get('max_views', 5000),
                schedule_config.get('days_back', 7),
                schedule_config.get('language_filter', 'all'),
                schedule_config.get('duration_filter', 'all'),
                json.dumps(schedule_config.get('portrait_settings', {})),
                schedule_config.get('privacy_status', 'private'),
                schedule_config.get('title_template'),
                schedule_config.get('description_template'),
                schedule_config.get('tags', ''),
                schedule_config.get('use_excel', True)
            ))
            conn.commit()
            return cursor.lastrowid
    
    def get_schedules(self, channel_id: int = None) -> List[Dict]:
        """Get schedules for a channel or all schedules"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if channel_id:
                cursor = conn.execute("""
                SELECT s.*, c.channel_name 
                FROM schedules s 
                JOIN channels c ON s.channel_id = c.id 
                WHERE s.channel_id = ? 
                ORDER BY s.created_date DESC
                """, (channel_id,))
            else:
                cursor = conn.execute("""
                SELECT s.*, c.channel_name 
                FROM schedules s 
                JOIN channels c ON s.channel_id = c.id 
                ORDER BY s.created_date DESC
                """)
            
            schedules = []
            for row in cursor.fetchall():
                schedule = dict(row)
                # Parse JSON fields
                schedule['days_of_week'] = json.loads(schedule['days_of_week'])
                schedule['portrait_settings'] = json.loads(schedule['portrait_settings'])
                schedules.append(schedule)
            return schedules
    
    def get_active_schedules(self) -> List[Dict]:
        """Get all active schedules"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
            SELECT s.*, c.channel_name, c.credentials_file, c.is_active as channel_active
            FROM schedules s 
            JOIN channels c ON s.channel_id = c.id 
            WHERE s.is_active = 1 AND c.is_active = 1
            ORDER BY s.upload_time
            """)
            
            schedules = []
            for row in cursor.fetchall():
                schedule = dict(row)
                schedule['days_of_week'] = json.loads(schedule['days_of_week'])
                schedule['portrait_settings'] = json.loads(schedule['portrait_settings'])
                schedules.append(schedule)
            return schedules
    
    def update_schedule(self, schedule_id: int, **kwargs) -> bool:
        """Update schedule configuration"""
        if not kwargs:
            return False
            
        # Handle JSON fields
        if 'days_of_week' in kwargs:
            kwargs['days_of_week'] = json.dumps(kwargs['days_of_week'])
        if 'portrait_settings' in kwargs:
            kwargs['portrait_settings'] = json.dumps(kwargs['portrait_settings'])
            
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [schedule_id]
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(f"""
            UPDATE schedules SET {set_clause} WHERE id = ?
            """, values)
            conn.commit()
            return cursor.rowcount > 0
    
    def delete_schedule(self, schedule_id: int) -> bool:
        """Delete a schedule"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    # Queue Management
    def add_to_queue(self, schedule_id: int, video_path: str, clip_data: Dict) -> int:
        """Add video to upload queue"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
            INSERT INTO upload_queue (schedule_id, video_path, clip_data, created_at)
            VALUES (?, ?, ?, ?)
            """, (schedule_id, video_path, json.dumps(clip_data), datetime.now()))
            conn.commit()
            return cursor.lastrowid
    
    def get_queue_items(self, status: str = None) -> List[Dict]:
        """Get items from upload queue"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                if status:
                    cursor = conn.execute("""
                    SELECT q.*, s.schedule_name, c.channel_name 
                    FROM upload_queue q
                    JOIN schedules s ON q.schedule_id = s.id
                    JOIN channels c ON s.channel_id = c.id
                    WHERE q.status = ?
                    ORDER BY q.created_at ASC
                    """, (status,))
                else:
                    cursor = conn.execute("""
                    SELECT q.*, s.schedule_name, c.channel_name 
                    FROM upload_queue q
                    JOIN schedules s ON q.schedule_id = s.id
                    JOIN channels c ON s.channel_id = c.id
                    ORDER BY q.created_at DESC
                    """)
                
                items = []
                for row in cursor.fetchall():
                    item = dict(row)
                    item['clip_data'] = json.loads(item['clip_data']) if item['clip_data'] else {}
                    items.append(item)
                return items
        except sqlite3.OperationalError as e:
            # Table might not exist yet
            if "no such table" in str(e).lower():
                return []
            raise
        except Exception as e:
            print(f"Error in get_queue_items: {str(e)}")
            return []
    
    def update_queue_item(self, item_id: int, **kwargs) -> bool:
        """Update queue item status"""
        if not kwargs:
            return False
            
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values()) + [item_id]
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(f"""
            UPDATE upload_queue SET {set_clause} WHERE id = ?
            """, values)
            conn.commit()
            return cursor.rowcount > 0
    
    def clear_queue(self, status: str = None) -> int:
        """Clear queue items by status"""
        with sqlite3.connect(self.db_path) as conn:
            if status:
                cursor = conn.execute("DELETE FROM upload_queue WHERE status = ?", (status,))
            else:
                cursor = conn.execute("DELETE FROM upload_queue")
            conn.commit()
            return cursor.rowcount
    
    # Scheduler State Management
    def get_scheduler_state(self) -> Dict:
        """Get scheduler state"""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM scheduler_state WHERE id = 1")
            row = cursor.fetchone()
            return dict(row) if row else {}
    
    def update_scheduler_state(self, **kwargs) -> bool:
        """Update scheduler state"""
        if not kwargs:
            return False
            
        set_clause = ", ".join([f"{key} = ?" for key in kwargs.keys()])
        values = list(kwargs.values())
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(f"""
            UPDATE scheduler_state SET {set_clause} WHERE id = 1
            """, values)
            conn.commit()
            return cursor.rowcount > 0
    
    # Utility Methods
    def get_statistics(self) -> Dict:
        """Get scheduler statistics"""
        with sqlite3.connect(self.db_path) as conn:
            # Channel count
            cursor = conn.execute("SELECT COUNT(*) FROM channels WHERE is_active = 1")
            active_channels = cursor.fetchone()[0]
            
            # Schedule count
            cursor = conn.execute("SELECT COUNT(*) FROM schedules WHERE is_active = 1")
            active_schedules = cursor.fetchone()[0]
            
            # Queue stats
            cursor = conn.execute("SELECT status, COUNT(*) FROM upload_queue GROUP BY status")
            queue_stats = dict(cursor.fetchall())
            
            # Upload stats
            cursor = conn.execute("SELECT COUNT(*) FROM upload_queue WHERE status = 'completed'")
            total_uploads = cursor.fetchone()[0]
            
            cursor = conn.execute("SELECT COUNT(*) FROM upload_queue WHERE status = 'failed'")
            failed_uploads = cursor.fetchone()[0]
            
            return {
                'active_channels': active_channels,
                'active_schedules': active_schedules,
                'queue_stats': queue_stats,
                'total_uploads': total_uploads,
                'failed_uploads': failed_uploads
            }
    
    def cleanup_old_queue_items(self, days: int = 7) -> int:
        """Clean up old completed/failed queue items"""
        cutoff_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff_date = cutoff_date.replace(day=cutoff_date.day - days)
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
            DELETE FROM upload_queue 
            WHERE status IN ('completed', 'failed') 
            AND created_at < ?
            """, (cutoff_date,))
            conn.commit()
            return cursor.rowcount
    
    def _migrate_tables(self, conn):
        """Migrate existing database tables to add new columns"""
        try:
            # Check if schedules table exists and has use_excel column
            cursor = conn.execute("PRAGMA table_info(schedules)")
            columns = [column[1] for column in cursor.fetchall()]
            
            if 'schedules' in [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]:
                # Table exists, check if use_excel column exists
                if 'use_excel' not in columns:
                    print("🔧 Migrating schedules table: Adding use_excel column...")
                    conn.execute("ALTER TABLE schedules ADD COLUMN use_excel BOOLEAN DEFAULT 1")
                    conn.commit()
                    print("✅ Migration completed successfully!")
        except Exception as e:
            print(f"Warning: Database migration failed: {str(e)}")