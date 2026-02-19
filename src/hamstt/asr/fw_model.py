from faster_whisper import WhisperModel
from hamstt import config


class FasterWhisperASR:
    def __init__(self):
        print("Loading model...")
        self.model = WhisperModel(
            config.MODEL_NAME,
            device=config.DEVICE,
            compute_type=config.COMPUTE_TYPE,
        )

    def transcribe(self, audio, initial_prompt: str | None = None) -> str:
        segments, info = self.model.transcribe(
            audio,
            beam_size=config.BEAM_SIZE,
            language=config.LANGUAGE,
            condition_on_previous_text=config.CONDITION_ON_PREVIOUS_TEXT,
            initial_prompt=initial_prompt,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text
