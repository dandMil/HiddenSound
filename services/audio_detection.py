"""Audio detection utilities for analyzing WAV files and extracting musical properties."""

import librosa
import numpy as np


def detect_tempo(
    y: np.ndarray, sr: int, hop_length: int = 512
) -> float:
    """
    Detect tempo (BPM) from audio using beat tracking.
    
    Args:
        y: Audio time series
        sr: Sample rate
        hop_length: Audio analysis hop length in samples (default: 512)
    
    Returns:
        Detected tempo in BPM
    """
    tempo_estimates = librosa.beat.tempo(y=y, sr=sr, hop_length=hop_length)
    return float(np.median(tempo_estimates))


def detect_time_signature(
    y: np.ndarray, sr: int, tempo: float, hop_length: int = 512
) -> tuple[int, int]:
    """
    Detect time signature from audio by analyzing beat and onset patterns.
    
    Returns the most likely time signature as (numerator, denominator).
    Common time signatures: 4/4, 3/4, 2/4, 6/8, etc.
    
    Args:
        y: Audio time series
        sr: Sample rate
        tempo: Detected or known tempo in BPM
        hop_length: Audio analysis hop length in samples (default: 512)
    
    Returns:
        Tuple of (numerator, denominator) representing the time signature
    """
    # Track beats to find strong beat positions
    tempo_float, beats = librosa.beat.beat_track(
        y=y, sr=sr, hop_length=hop_length, units='time'
    )
    
    if len(beats) < 4:
        # Not enough beats, default to 4/4
        return (4, 4)
    
    # Calculate intervals between beats
    beat_intervals = np.diff(beats)
    
    # Detect onsets for additional rhythm analysis
    onsets = librosa.onset.onset_detect(
        y=y, sr=sr, hop_length=hop_length, units='time'
    )
    
    # Analyze patterns in beat intervals
    # Look for regular patterns that indicate meter
    # Most common: 4/4 (4 beats per measure)
    
    # Check for 3/4 or 6/8 patterns (groupings of 3)
    # Check for 4/4 patterns (groupings of 4)
    
    # Use autocorrelation on beat intervals to find repeating patterns
    if len(beat_intervals) > 8:
        # Normalize beat intervals
        normalized_intervals = beat_intervals / np.mean(beat_intervals)
        
        # Look for repeating patterns of 3 or 4 beats
        # Check for waltz-like pattern (3/4)
        three_beat_patterns = 0
        four_beat_patterns = 0
        
        # Group beats and check consistency
        for i in range(0, len(normalized_intervals) - 3, 3):
            group = normalized_intervals[i:i+3]
            if np.std(group) < 0.2:  # Relatively consistent
                three_beat_patterns += 1
        
        for i in range(0, len(normalized_intervals) - 4, 4):
            group = normalized_intervals[i:i+4]
            if np.std(group) < 0.2:  # Relatively consistent
                four_beat_patterns += 1
        
        # Determine time signature based on patterns
        if three_beat_patterns > four_beat_patterns * 1.2:
            # Check if it's 3/4 or 6/8 based on subdivision
            # For simplicity, default to 3/4
            return (3, 4)
        elif four_beat_patterns > 0:
            return (4, 4)
        elif len(beats) >= 2 and np.mean(beat_intervals[:2]) < np.mean(beat_intervals[2:]) * 0.7:
            # Might be 2/4 or 2/2
            return (2, 4)
    
    # Default to 4/4 (most common)
    return (4, 4)

