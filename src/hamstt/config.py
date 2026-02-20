# Model
MODEL_NAME = "large-v3"
DEVICE = "cuda"          # switch to "cpu" to bypass CUDA issues
COMPUTE_TYPE = "float16" # cpu suggestion: "int8"

# Audio capture
DEVICE_NAME = "VoiceMeeter Aux Output"
SAMPLE_RATE = 16000
CHUNK_SECONDS = 10.0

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
