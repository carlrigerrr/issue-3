import os
import json
import pickle
from datetime import datetime
from config import (
    YOUTUBE_CREDENTIALS_DIR, YOUTUBE_SCOPES, YOUTUBE_API_SERVICE_NAME, 
    YOUTUBE_API_VERSION, DEFAULT_YOUTUBE_SETTINGS
)

try:
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    YOUTUBE_AVAILABLE = True
except ImportError:
    YOUTUBE_AVAILABLE = False

class YouTubeAPI:
    def __init__(self):
        self.service = None
        self.credentials = None
        self.channel_name = "Default"
        
    def is_available(self):
        """Check if YouTube API dependencies are available"""
        return YOUTUBE_AVAILABLE
    
    def authenticate(self, credentials_file_path=None):
        """Authenticate with YouTube API using OAuth2"""
        if not YOUTUBE_AVAILABLE:
            return False, "YouTube API dependencies not installed"
        
        try:
            if credentials_file_path is None:
                credentials_file_path = os.path.join(YOUTUBE_CREDENTIALS_DIR, "client_secret.json")
            
            if not os.path.exists(credentials_file_path):
                return False, f"Credentials file not found: {credentials_file_path}"
            
            # Token file to store access and refresh tokens
            token_file = os.path.join(YOUTUBE_CREDENTIALS_DIR, "token.pickle")
            
            credentials = None
            
            # Load existing token if available
            if os.path.exists(token_file):
                with open(token_file, 'rb') as token:
                    credentials = pickle.load(token)
            
            # If no valid credentials, get new ones
            if not credentials or not credentials.valid:
                if credentials and credentials.expired and credentials.refresh_token:
                    # Refresh expired token
                    credentials.refresh(Request())
                else:
                    # Get new credentials
                    flow = InstalledAppFlow.from_client_secrets_file(
                        credentials_file_path, YOUTUBE_SCOPES)
                    credentials = flow.run_local_server(port=0)
                
                # Save the credentials for future use
                with open(token_file, 'wb') as token:
                    pickle.dump(credentials, token)
            
            self.credentials = credentials
            self.service = build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION, credentials=credentials)
            
            # Test the connection by getting channel info
            channel_info = self.get_channel_info()
            if channel_info:
                self.channel_name = channel_info.get('title', 'Unknown Channel')
                return True, f"Connected to YouTube channel: {self.channel_name}"
            else:
                return False, "Failed to get channel information"
                
        except Exception as e:
            return False, f"Authentication failed: {str(e)}"
    
    def get_channel_info(self):
        """Get current channel information"""
        if not self.service:
            return None
        
        try:
            request = self.service.channels().list(
                part='snippet',
                mine=True
            )
            response = request.execute()
            
            if response['items']:
                channel = response['items'][0]
                return {
                    'id': channel['id'],
                    'title': channel['snippet']['title'],
                    'description': channel['snippet'].get('description', ''),
                    'subscriber_count': '0',  # Don't request statistics to avoid permission issues
                    'video_count': '0'
                }
            return None
            
        except Exception as e:
            print(f"Error getting channel info: {str(e)}")
            # Try a more basic request
            try:
                request = self.service.channels().list(
                    part='id',
                    mine=True
                )
                response = request.execute()
                if response['items']:
                    return {
                        'id': response['items'][0]['id'],
                        'title': 'YouTube Channel',
                        'description': '',
                        'subscriber_count': '0',
                        'video_count': '0'
                    }
            except Exception as fallback_error:
                print(f"Fallback channel info also failed: {str(fallback_error)}")
            return None
    
    def upload_video(self, video_path, title=None, description=None, tags=None, 
                    category_id=None, privacy_status=None, log_func=None):
        """Upload a video to YouTube"""
        if not self.service:
            return False, "Not authenticated with YouTube"
        
        if not os.path.exists(video_path):
            return False, f"Video file not found: {video_path}"
        
        try:
            if log_func:
                log_func(f"📺 Starting YouTube upload: {os.path.basename(video_path)}")
            
            # Use default settings if not provided
            if title is None:
                title = os.path.splitext(os.path.basename(video_path))[0]
            if description is None:
                description = "Uploaded via Twitch Clip Downloader"
            if tags is None:
                tags = DEFAULT_YOUTUBE_SETTINGS['default_tags'].copy()
            if category_id is None:
                category_id = DEFAULT_YOUTUBE_SETTINGS['category_id']
            if privacy_status is None:
                privacy_status = DEFAULT_YOUTUBE_SETTINGS['privacy_status']
            
            # Prepare video metadata
            body = {
                'snippet': {
                    'title': title,
                    'description': description,
                    'tags': tags,
                    'categoryId': category_id
                },
                'status': {
                    'privacyStatus': privacy_status,
                    'selfDeclaredMadeForKids': False
                }
            }
            
            # Prepare media upload
            media = MediaFileUpload(
                video_path,
                chunksize=-1,  # Upload in single chunk
                resumable=True
            )
            
            if log_func:
                log_func("📺 Uploading to YouTube...")
            
            # Create upload request
            insert_request = self.service.videos().insert(
                part=','.join(body.keys()),
                body=body,
                media_body=media
            )
            
            # Execute upload with progress tracking
            response = None
            while response is None:
                try:
                    status, response = insert_request.next_chunk()
                    if status and log_func:
                        progress = int(status.progress() * 100)
                        log_func(f"📺 Upload progress: {progress}%")
                except Exception as e:
                    if "quotaExceeded" in str(e):
                        return False, "YouTube API quota exceeded. Try again tomorrow."
                    raise e
            
            if 'id' in response:
                video_id = response['id']
                video_url = f"https://www.youtube.com/watch?v={video_id}"
                
                if log_func:
                    log_func(f"✅ Video uploaded successfully!")
                    log_func(f"📺 YouTube URL: {video_url}")
                
                return True, {
                    'video_id': video_id,
                    'video_url': video_url,
                    'title': title,
                    'upload_time': datetime.now().isoformat()
                }
            else:
                return False, "Upload failed - no video ID returned"
                
        except Exception as e:
            error_msg = str(e)
            if "quotaExceeded" in error_msg:
                error_msg = "YouTube API quota exceeded. You can upload again tomorrow."
            elif "uploadLimitExceeded" in error_msg:
                error_msg = "Daily upload limit exceeded for your channel."
            elif "invalidVideoMetadata" in error_msg:
                error_msg = "Invalid video metadata. Check title and description."
            
            if log_func:
                log_func(f"❌ YouTube upload failed: {error_msg}")
            
            return False, error_msg
    
    def test_connection(self):
        """Test YouTube API connection"""
        if not self.service:
            return False, "Not authenticated"
        
        try:
            channel_info = self.get_channel_info()
            if channel_info:
                return True, f"Connected to: {channel_info['title']}"
            else:
                return False, "Could not retrieve channel information"
        except Exception as e:
            return False, f"Connection test failed: {str(e)}"
    
    def get_upload_quota_info(self):
        """Get information about upload quotas (if available)"""
        try:
            # This is informational - actual quotas are managed by Google
            return {
                'daily_uploads_recommended': 6,  # For new developers
                'note': 'Quota limits vary by account. Check YouTube Studio for details.'
            }
        except Exception:
            return None
    
    def format_video_title(self, template, clip_data, game_name=""):
        """Format video title using template and clip data"""
        try:
            return template.format(
                original_title=clip_data.get('title', 'Untitled'),
                game=game_name,
                broadcaster=clip_data.get('broadcaster_name', 'Unknown'),
                views=clip_data.get('view_count', 0),
                date=datetime.now().strftime('%Y-%m-%d')
            )
        except Exception:
            return clip_data.get('title', 'Untitled Video')
    
    def format_video_description(self, template, clip_data, game_name=""):
        """Format video description using template and clip data"""
        try:
            return template.format(
                original_title=clip_data.get('title', 'Untitled'),
                url=clip_data.get('url', ''),
                game=game_name,
                broadcaster=clip_data.get('broadcaster_name', 'Unknown'),
                views=clip_data.get('view_count', 0),
                duration=clip_data.get('duration', 0),
                date=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            )
        except Exception:
            return f"Downloaded from Twitch\n\nGame: {game_name}"