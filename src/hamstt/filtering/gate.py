import numpy as np
from hamstt import config


def is_loud_enough(audio: np.ndarray) -> bool:
    rms = float(np.sqrt(np.mean(audio * audio)))
    return rms >= config.RMS_THRESHOLD