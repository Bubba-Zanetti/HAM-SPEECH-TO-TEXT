"""Handle posting transcriptions to remote endpoint."""

import requests
from datetime import datetime
from hamstt.post import config


class TranscriptionPoster:
    """Posts transcriptions to a remote server."""
    
    def __init__(self, url: str = None, api_key: str = None, timeout: int = None):
        """Initialize poster with optional custom configuration.
        
        Args:
            url: Override endpoint URL
            api_key: Override API key
            timeout: Override request timeout in seconds
        """
        self.url = url or config.ENDPOINT_URL
        self.api_key = api_key or config.API_KEY
        self.timeout = timeout or config.TIMEOUT
    
    def post(self, text: str, timestamp: str = None) -> bool:
        """Post transcription to server.
        
        Args:
            text: Transcribed text to post
            timestamp: Optional timestamp (uses current time if not provided)
        
        Returns:
            True if successful, False otherwise
        """
        if not text.strip():
            return False
        
        if timestamp is None:
            timestamp = datetime.now().strftime("%H:%M:%S")
        
        try:
            response = requests.post(
                self.url,
                json={
                    "key": self.api_key,
                    "timestamp": timestamp,
                    "text": text,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            return True
        except Exception as e:
            # Silently fail as per original requirement
            return False
