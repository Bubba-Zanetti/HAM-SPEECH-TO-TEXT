"""Configuration for posting transcriptions."""

import os

# Endpoint configuration
ENDPOINT_URL = os.getenv("HAMSTT_ENDPOINT_URL", "https://radiotron.com/ingest.php")

# API key - should be a long random secret
API_KEY = os.getenv("HAMSTT_API_KEY", "***REMOVED***")

# Request timeout in seconds
TIMEOUT = int(os.getenv("HAMSTT_POST_TIMEOUT", "2"))
