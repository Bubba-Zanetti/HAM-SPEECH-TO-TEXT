# Model
MODEL_NAME = "large-v3"
DEVICE = "cuda"          # switch to "cpu" to bypass CUDA issues
COMPUTE_TYPE = "float16" # cpu suggestion: "int8"

# Audio capture
AUDIO_SOURCE = "local"  # "local" or "kiwi"
DEVICE_NAME = "VoiceMeeter Aux Output"
SAMPLE_RATE = 16000
CHUNK_SECONDS = 10.0

# KiwiSDR source (used when AUDIO_SOURCE == "kiwi")
KIWI_HOST = "socalmtns.proxy.kiwisdr.com"
KIWI_PORT = 8073
KIWI_PASSWORD = ""
KIWI_FREQ_KHZ = 7262.0
KIWI_MODE = "lsb"
KIWI_LOW_CUT_HZ = 100
KIWI_HIGH_CUT_HZ = 2800

# Decoding
BEAM_SIZE = 5
LANGUAGE = "en"
CONDITION_ON_PREVIOUS_TEXT = True

# Voice identification (pyannote embedding)
ENABLE_VOICE_ID = True
VOICE_ID_MIN_SIMILARITY = 0.72
VOICE_ID_STATE_PATH = "state/voice_id.json"
VOICE_ID_STICKINESS_MARGIN = 0.08
VOICE_ID_NEW_SPEAKER_MIN_CHUNKS = 4
VOICE_ID_SWITCH_MARGIN = 0.06
VOICE_ID_SUBWINDOW_SECONDS = 1.5

# Simple audio gate (prevents lots of garbage output)
RMS_THRESHOLD = 0.001


# QRZ.com callsign lookup (XML API)
# Credentials are read from the environment and must never be committed:
#   set QRZ_USER / QRZ_PASS before running.
ENABLE_QRZ_LOOKUP = True
QRZ_XML_BASE = "https://xmldata.qrz.com/xml/current/"
QRZ_AGENT = "HAMSTT/1.0"
QRZ_MIN_INTERVAL = 0.2   # seconds between lookups, to stay polite to the API
