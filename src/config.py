import os
from datetime import datetime

# Application Info
APP_NAME = "Twitch Clip Downloader"
APP_VERSION = "2.0"

# Directories
CREDENTIALS_DIR = "credentials"
TWITCH_CREDENTIALS_FILE = "credentials/twitch_credentials.json"
SAVED_GAMES_FILE = "credentials/saved_games.json"
YOUTUBE_CREDENTIALS_DIR = "credentials/youtube"
YOUTUBE_DATABASE_FILE = "credentials/youtube_channels.db"

# Create directories if they don't exist
os.makedirs(CREDENTIALS_DIR, exist_ok=True)
os.makedirs(YOUTUBE_CREDENTIALS_DIR, exist_ok=True)

# Default Twitch Credentials
DEFAULT_CLIENT_ID = "k85f4co8x6ce9d3whctoy75axh6k6u"
DEFAULT_CLIENT_SECRET = "o06lcyzb5sc7k5swzyfo1jrc32k2u0"

# Current date for logging
CURRENT_DATE = datetime.now().strftime("%Y-%m-%d")

# Excel settings
EXCEL_CLEANUP_DAYS = 30

# Video processing settings
DEFAULT_FONT_SIZE_DIVISOR = 20
STROKE_WIDTH_DIVISOR = 18

# API timeouts
API_TIMEOUT = 15
DOWNLOAD_TIMEOUT = 60

# Colors for Karaoke style captions
KARAOKE_COLORS = [
    '#FFFF00',  # Yellow
    '#00FF00',  # Bright Green
    '#FFFFFF',  # White
]

# Caption style descriptions
CAPTION_DESCRIPTIONS = {
    "modern": "TikTok style: White text with black outline, word-by-word animation",
    "classic": "Classic style: White text with semi-transparent background",
    "bold": "Bold & Big: Large yellow Impact font for maximum visibility",
    "gadzhi": "Iman Gadzhi style: Gold/yellow text, luxury feel, lower third",
    "hormozi": "Alex Hormozi style: Huge white text, center screen, high impact"
}

# Language options - exactly like Twitch uses
LANGUAGES = [
    ("All Languages", "all"),
    ("English", "en"),
    ("Spanish", "es"),
    ("Portuguese", "pt"),
    ("French", "fr"),
    ("German", "de"),
    ("Italian", "it"),
    ("Russian", "ru"),
    ("Korean", "ko"),
    ("Japanese", "ja"),
    ("Chinese", "zh"),
    ("Polish", "pl"),
    ("Turkish", "tr"),
    ("Dutch", "nl"),
    ("Swedish", "sv"),
    ("Norwegian", "no"),
    ("Danish", "da"),
    ("Finnish", "fi"),
    ("Czech", "cs"),
    ("Hungarian", "hu"),
    ("Romanian", "ro"),
    ("Bulgarian", "bg"),
    ("Ukrainian", "uk"),
    ("Arabic", "ar"),
    ("Hebrew", "he"),
    ("Thai", "th"),
    ("Vietnamese", "vi"),
    ("Indonesian", "id"),
    ("Malaysian", "ms"),
    ("Hindi", "hi"),
    ("Unknown/Not Set", ""),  # For broadcasters who didn't set language
    ("Other Languages", "other")  # Catch-all for other languages
]

# Duration options
DURATION_OPTIONS = [
    ("All Durations", "all"),
    ("Short (0-15 seconds)", "0-15"),
    ("Medium (15-30 seconds)", "15-30"),
    ("Long (30-60 seconds)", "30-60"),
    ("Extra Long (60+ seconds)", "60+"),
    ("Custom Range", "custom")
]

# Caption styles
CAPTION_STYLES = [
    ("🎬 TikTok Style", "modern"),
    ("📺 Classic Style", "classic"),
    ("💪 Bold & Big", "bold"),
    ("💎 Iman Gadzhi Style", "gadzhi"),
    ("🔥 Alex Hormozi Style", "hormozi")
]

# Animation styles
ANIMATION_STYLES = ["pop", "fade", "slide", "zoom", "typewriter", "bounce", "Karaoke Style"]

# Privacy options
PRIVACY_OPTIONS = ["private", "unlisted", "public"]

# Add validation functions for configuration
def validate_config():
    """Validate configuration values and provide defaults if needed"""
    global DEFAULT_CLIENT_ID, DEFAULT_CLIENT_SECRET, API_TIMEOUT, DOWNLOAD_TIMEOUT
    
    # Validate Twitch credentials
    if not DEFAULT_CLIENT_ID or len(DEFAULT_CLIENT_ID) < 10:
        print("⚠️ Warning: Invalid Twitch Client ID in config")
        DEFAULT_CLIENT_ID = "k85f4co8x6ce9d3whctoy75axh6k6u"
    
    if not DEFAULT_CLIENT_SECRET or len(DEFAULT_CLIENT_SECRET) < 10:
        print("⚠️ Warning: Invalid Twitch Client Secret in config")
        DEFAULT_CLIENT_SECRET = "o06lcyzb5sc7k5swzyfo1jrc32k2u0"
    
    # Validate timeouts
    if API_TIMEOUT < 5:
        print("⚠️ Warning: API timeout too low, setting to 15 seconds")
        API_TIMEOUT = 15
    if DOWNLOAD_TIMEOUT < 30:
        print("⚠️ Warning: Download timeout too low, setting to 60 seconds")
        DOWNLOAD_TIMEOUT = 60

# YouTube Upload Settings
DEFAULT_UPLOAD_TIME = "15:00"  # 3:00 PM
MAX_DAILY_UPLOADS = 5
YOUTUBE_SCOPES = [
    'https://www.googleapis.com/auth/youtube.upload',
    'https://www.googleapis.com/auth/youtube.readonly'
]
YOUTUBE_API_SERVICE_NAME = 'youtube'
YOUTUBE_API_VERSION = 'v3'

# Default video settings for YouTube
DEFAULT_YOUTUBE_SETTINGS = {
    'privacy_status': 'private',  # private, unlisted, public
    'category_id': '20',  # Gaming category
    'default_tags': ['twitch', 'clips', 'gaming'],
    'title_template': '{original_title}',
    'description_template': 'Downloaded from Twitch\n\nOriginal: {url}\nGame: {game}\nStreamer: {broadcaster}'
}

# Run validation on import
validate_config()