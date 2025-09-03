import subprocess
import time
import os
from config import DOWNLOAD_TIMEOUT

class Downloader:
    def __init__(self):
        pass
    
    def download_clip(self, clip_data, save_path, log_func=None, stop_check_func=None):
        """Download a single clip with better error handling and progress updates"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            if stop_check_func and stop_check_func():
                return False
                
            try:
                if log_func:
                    log_func(f"⬇️ Starting download: {clip_data['title']}")
                
                # Use streamlink with progress output
                cmd = [
                    'streamlink',
                    clip_data['url'],
                    'best',
                    '-o', save_path,
                    '--force',
                    '--loglevel', 'info'
                ]
                
                # Start the process and monitor it for progress
                process = subprocess.Popen(
                    cmd, 
                    stdout=subprocess.PIPE, 
                    stderr=subprocess.STDOUT,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                    bufsize=1,
                    universal_newlines=True
                )
                
                # Monitor the process output for progress
                start_time = time.time()
                last_progress_time = start_time
                
                while True:
                    if stop_check_func and stop_check_func():
                        process.terminate()
                        return False
                    
                    # Check if process is still running
                    if process.poll() is not None:
                        break
                    
                    # Read output line by line
                    output = process.stdout.readline()
                    if output:
                        output = output.strip()
                        
                        # Check for download progress indicators
                        if "Downloading" in output or "Writing" in output:
                            current_time = time.time()
                            if current_time - last_progress_time >= 2.0:  # Update every 2 seconds
                                if log_func:
                                    log_func(f"⬇️ Downloading... {output}")
                                last_progress_time = current_time
                        
                        # Check for completion
                        if "Download complete" in output or "Writing complete" in output:
                            if log_func:
                                log_func(f"✅ Download completed: {clip_data['title']}")
                            break
                    
                    # Small delay to prevent high CPU usage
                    time.sleep(0.1)
                
                # Wait for process to complete
                process.wait(timeout=DOWNLOAD_TIMEOUT)
                
                if process.returncode == 0:
                    if log_func:
                        log_func(f"✅ Successfully downloaded: {clip_data['title']}")
                    return True
                else:
                    retry_count += 1
                    if log_func:
                        log_func(f"❌ Download failed (attempt {retry_count}/{max_retries})")
                    if retry_count < max_retries:
                        time.sleep(5)  # Wait before retry
                        
            except subprocess.TimeoutExpired:
                retry_count += 1
                if log_func:
                    log_func(f"⚠️ Download timeout (attempt {retry_count}/{max_retries})")
                if retry_count < max_retries:
                    time.sleep(5)
            except Exception as e:
                retry_count += 1
                if log_func:
                    log_func(f"❌ Error downloading (attempt {retry_count}/{max_retries}): {str(e)}")
                if retry_count < max_retries:
                    time.sleep(5)
        
        return False
    
    def check_streamlink(self):
        """Check if streamlink is installed"""
        try:
            subprocess.run(['streamlink', '--version'], capture_output=True, check=True,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            return True
        except:
            return False
    
    def check_ffmpeg(self):
        """Check if ffmpeg is installed"""
        try:
            subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True,
                         creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            return True
        except:
            return False