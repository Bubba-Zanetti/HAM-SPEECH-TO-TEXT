# Model
MODEL_NAME = "large-v3"
DEVICE = "cuda"          # switch to "cpu" to bypass CUDA issues
COMPUTE_TYPE = "float16" # cpu suggestion: "int8"

# Audio capture
DEVICE_NAME = "VoiceMeeter Aux Output"
SAMPLE_RATE = 16000
CHUNK_SECONDS = 5.0

# Decoding
BEAM_SIZE = 5
LANGUAGE = "en"

# Simple audio gate (prevents lots of garbage output)
RMS_THRESHOLD = 0.003