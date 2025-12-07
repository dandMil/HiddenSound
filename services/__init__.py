"""Services module for HiddenSound project."""

from .audio_detection import detect_tempo, detect_time_signature
from .midi_file_creator import (
    create_midi_variation,
    create_postpunk_guitar_pattern,
    wav_to_midi,
)

__all__ = [
    "detect_tempo",
    "detect_time_signature",
    "create_midi_variation",
    "create_postpunk_guitar_pattern",
    "wav_to_midi",
]

