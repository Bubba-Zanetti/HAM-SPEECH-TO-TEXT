# HAM-SPEECH-TO-TEXT
Capture Ham Radio audio to text and extract callsigns
@'
# HAM-SPEECH-TO-TEXT
Capture Ham Radio audio to text and extract callsigns using OpenAI's Whisper model optimized with faster-whisper.

## Prerequisites

- **Python 3.8+** (or Miniconda3)
- **Git**
- A working audio input device or virtual audio interface

## Setup Instructions

### 1. Clone the Repository

\`\`\`bash
git clone https://github.com/Bubba-Zanetti/HAM-SPEECH-TO-TEXT.git
cd HAM-SPEECH-TO-TEXT
\`\`\`

### 2. Create a Virtual Environment (Recommended)

Using Miniconda:
\`\`\`bash
conda create -n ham-speech python=3.11
conda activate ham-speech
\`\`\`

Or using venv:
\`\`\`bash
python -m venv venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
\`\`\`

### 3. Install Dependencies

\`\`\`bash
pip install faster-whisper sounddevice numpy
\`\`\`

**Dependencies:**
- `faster-whisper`: Optimized Whisper model for fast speech-to-text transcription
- `sounddevice`: For capturing audio from input devices
- `numpy`: Required numerical computations library

### 4. Configure Audio Device

Edit `run_simple.py` and set your audio input device name:

\`\`\`python
DEVICE_NAME = "VoiceMeeter Aux Output"   # set to exact Windows device name
\`\`\`

To find available input devices, run:
\`\`\`bash
python -c "import sounddevice as sd; sd.query_devices()"
\`\`\`

### 5. Run the Application

\`\`\`bash
python run_simple.py
\`\`\`

The application will:
- Listen for audio on the configured device
- Capture 5-second audio chunks
- Transcribe each chunk using Whisper model
- Display the transcribed text and timestamps
- Press `Ctrl+C` to stop

## Configuration

Edit the settings in `run_simple.py`:

\`\`\`python
DEVICE_NAME = "VoiceMeeter Aux Output"   # Audio input device name
SAMPLE_RATE = 16000                      # Sample rate in Hz (16kHz optimal)
CHUNK_SECONDS = 5.0                      # Duration of audio chunks to capture
BEAM_SIZE = 5                            # Whisper beam search size (higher = better accuracy but slower)
\`\`\`

## Troubleshooting

- **"Input device not found"**: Check that your audio device name matches exactly. Use the device query command above to verify.
- **Slow transcription**: Reduce `BEAM_SIZE` or use a shorter `CHUNK_SECONDS`
- **Audio not capturing**: Verify the correct device is selected and audio levels are sufficient
'@ | Set-Content -Path "C:\Users\xbb\Whisper\README.md" -Force