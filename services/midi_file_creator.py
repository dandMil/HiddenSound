"""MIDI file creation utilities."""

import random
from fractions import Fraction

import librosa
import numpy as np
import pretty_midi

from services.audio_detection import detect_tempo, detect_time_signature


def create_midi_variation(
    original_pm: pretty_midi.PrettyMIDI,
    note_rows: list[dict],
    instrument_index: int = 0,
    output_path: str = "variation.mid",
    pitch_shift_range: int = 3,
    timing_variation: float = 0.05,
    velocity_variation: int = 10,
    skip_probability: float = 0.05,
) -> pretty_midi.PrettyMIDI:
    """
    Create a variation of a MIDI file from note rows.
    
    Args:
        original_pm: The original PrettyMIDI object (for tempo/time signature)
        note_rows: List of note row dictionaries from notes_to_rows()
        instrument_index: Which instrument to base the variation on
        output_path: Path to save the variation MIDI file
        pitch_shift_range: Max semitones to shift pitches up/down (default: ±3)
        timing_variation: Max beat variation for timing (default: 0.05 beats)
        velocity_variation: Max velocity variation (default: ±10)
        skip_probability: Probability of skipping each note (default: 0.05 = 5%)
    
    Returns:
        The created PrettyMIDI object
    """
    # Get original instrument properties
    if not original_pm.instruments:
        raise ValueError("Original MIDI has no instruments")
    
    original_instrument = original_pm.instruments[instrument_index]
    
    # Create new MIDI file
    new_pm = pretty_midi.PrettyMIDI()
    
    # Copy tempo and time signature from original
    if original_pm.time_signature_changes:
        for ts in original_pm.time_signature_changes:
            new_pm.time_signature_changes.append(
                pretty_midi.TimeSignature(ts.numerator, ts.denominator, ts.time)
            )
    else:
        # Default to 4/4
        new_pm.time_signature_changes.append(pretty_midi.TimeSignature(4, 4, 0))
    
    # Get tempo (BPM) - estimate if needed
    tempo = original_pm.estimate_tempo() if hasattr(original_pm, 'estimate_tempo') else 120.0
    
    # Create new instrument with same properties
    new_instrument = pretty_midi.Instrument(
        program=original_instrument.program,
        is_drum=original_instrument.is_drum,
        name=original_instrument.name + " (variation)"
    )
    
    # Get beats per measure from time signature
    beats_per_measure = (
        new_pm.time_signature_changes[0].numerator
        if new_pm.time_signature_changes
        else 4
    )
    
    # Convert beats to seconds using tempo
    beats_per_second = tempo / 60.0
    
    # Process each note with variations
    for row in note_rows:
        # Skip some notes randomly
        if random.random() < skip_probability:
            continue
        
        # Calculate absolute beat position
        measure_num = row["measure"] - 1  # Convert to 0-indexed
        beat_in_measure = float(row["beat"])
        absolute_beat = (measure_num * beats_per_measure) + beat_in_measure
        
        # Apply timing variation
        timing_offset = random.uniform(-timing_variation, timing_variation)
        start_beat = absolute_beat + timing_offset
        start_time = start_beat / beats_per_second
        
        # Calculate duration
        duration_beats = float(row["duration_beats"])
        duration_time = duration_beats / beats_per_second
        end_time = start_time + duration_time
        
        # Apply pitch variation
        original_pitch = pretty_midi.note_name_to_number(row["pitch"])
        pitch_shift = random.randint(-pitch_shift_range, pitch_shift_range)
        new_pitch = max(0, min(127, original_pitch + pitch_shift))  # Clamp to valid MIDI range
        
        # Apply velocity variation
        original_velocity = row["velocity"]
        velocity_change = random.randint(-velocity_variation, velocity_variation)
        new_velocity = max(1, min(127, original_velocity + velocity_change))  # Clamp to valid range
        
        # Create note
        note = pretty_midi.Note(
            velocity=new_velocity,
            pitch=new_pitch,
            start=max(0, start_time),  # Ensure non-negative
            end=max(start_time, end_time)
        )
        new_instrument.notes.append(note)
    
    # Sort notes by start time
    new_instrument.notes.sort(key=lambda n: n.start)
    
    # Add instrument to MIDI
    new_pm.instruments.append(new_instrument)
    
    # Save the variation
    new_pm.write(output_path)
    print(f"Variation saved to: {output_path}")
    
    return new_pm


def wav_to_midi(
    wav_file: str,
    output_midi: str = "output.mid",
    tempo: float | None = None,
    time_signature: tuple[int, int] | None = None,
    hop_length: int = 512,
    min_note_length: float = 0.05,
    pitch_quantize: bool = True,
) -> tuple[pretty_midi.PrettyMIDI, list[dict]]:
    """
    Convert a WAV audio file (single instrument stem) to MIDI and JSON note rows.
    
    NOTE: This function does NOT modify or delete the original WAV file.
    It reads the WAV file and creates a NEW MIDI file. The original file remains unchanged.
    
    This function automatically detects tempo and time signature from the audio,
    then uses pitch detection and onset detection to extract notes.
    Works best for monophonic or single-instrument stems.
    
    Args:
        wav_file: Path to input WAV file (read-only, not modified)
        output_midi: Path to save output MIDI file (new file created)
        tempo: BPM for the output MIDI. If None, will be auto-detected from audio (default: None)
        time_signature: Tuple of (numerator, denominator) for time signature. 
                       If None, will be auto-detected from audio (default: None)
        hop_length: Audio analysis hop length in samples (default: 512)
        min_note_length: Minimum note duration in seconds (default: 0.05)
        pitch_quantize: Whether to snap pitches to nearest semitone (default: True)
    
    Returns:
        Tuple of (PrettyMIDI object, list of note row dictionaries)
    """
    # Load audio file (read-only operation)
    y, sr = librosa.load(wav_file, sr=None)
    print(f"Loaded audio file: {wav_file} (sample rate: {sr} Hz, duration: {len(y)/sr:.2f}s)")
    
    # Detect tempo automatically if not provided
    if tempo is None:
        print("Detecting tempo from audio...")
        tempo = detect_tempo(y, sr, hop_length)
        print(f"Detected tempo: {tempo:.2f} BPM")
    
    # Detect time signature automatically if not provided
    if time_signature is None:
        print("Detecting time signature from audio...")
        time_signature = detect_time_signature(y, sr, tempo, hop_length)
        print(f"Detected time signature: {time_signature[0]}/{time_signature[1]}")
    
    # Detect onsets (when notes start)
    onset_frames = librosa.onset.onset_detect(
        y=y, sr=sr, hop_length=hop_length, units='time'
    )
    
    # If no onsets detected, try a different approach
    if len(onset_frames) == 0:
        # Use energy-based onset detection
        onset_frames = librosa.onset.onset_detect(
            y=y, sr=sr, hop_length=hop_length, units='time', delta=0.1
        )
    
    # Convert onset times to frame indices for pitch analysis
    onset_samples = librosa.time_to_samples(onset_frames, sr=sr)
    
    # Create MIDI file
    pm = pretty_midi.PrettyMIDI()
    pm.time_signature_changes.append(
        pretty_midi.TimeSignature(time_signature[0], time_signature[1], 0.0)
    )
    
    # Create a generic instrument (piano by default, adjust if needed)
    instrument = pretty_midi.Instrument(program=0, name="Audio-to-MIDI")
    
    notes = []
    beats_per_second = tempo / 60.0
    
    # Analyze each onset
    for i, onset_time in enumerate(onset_frames):
        # Determine note end time (next onset or end of audio)
        if i + 1 < len(onset_frames):
            end_time = onset_frames[i + 1]
        else:
            # Last note: use minimum duration or until audio energy drops
            end_time = min(onset_time + 0.5, len(y) / sr)  # Default 0.5s or end of audio
        
        # Ensure minimum note length
        if end_time - onset_time < min_note_length:
            end_time = onset_time + min_note_length
        
        # Extract audio segment for this note
        start_sample = librosa.time_to_samples(onset_time, sr=sr)
        end_sample = librosa.time_to_samples(end_time, sr=sr)
        note_segment = y[start_sample:end_sample]
        
        if len(note_segment) < 1024:  # Need enough samples for analysis
            continue
        
        # Detect fundamental frequency (pitch) using autocorrelation
        # First, try using librosa's pitch detection
        f0, voiced_flag, voiced_probs = librosa.pyin(
            note_segment,
            fmin=librosa.note_to_hz('C2'),  # C2
            fmax=librosa.note_to_hz('C7'),  # C7
            sr=sr
        )
        
        # Get the median of voiced frames (non-NaN values)
        f0_clean = f0[~np.isnan(f0)]
        if len(f0_clean) == 0:
            continue  # Skip if no pitch detected
        
        freq = np.median(f0_clean)
        
        # Convert frequency to MIDI note number
        midi_number = librosa.hz_to_midi(freq)
        
        # Quantize to nearest semitone if requested
        if pitch_quantize:
            midi_number = round(midi_number)
        
        # Clamp to valid MIDI range
        midi_number = max(0, min(127, int(midi_number)))
        
        # Calculate velocity from audio amplitude (normalize to 1-127 range)
        amplitude = np.abs(note_segment).mean()
        velocity = int(np.clip(amplitude * 127 * 2, 1, 127))  # Scale and clamp
        
        # Create MIDI note
        note = pretty_midi.Note(
            velocity=velocity,
            pitch=midi_number,
            start=onset_time,
            end=end_time
        )
        instrument.notes.append(note)
        
        # Calculate beat position for JSON output
        beats_per_measure = time_signature[0]
        total_beats = onset_time * beats_per_second
        measure_num = int(total_beats // beats_per_measure) + 1
        beat_in_measure = total_beats % beats_per_measure
        
        duration_beats = (end_time - onset_time) * beats_per_second
        
        notes.append({
            "measure": measure_num,
            "beat": Fraction(beat_in_measure).limit_denominator(16),
            "pitch": pretty_midi.note_number_to_name(midi_number),
            "velocity": velocity,
            "duration_beats": Fraction(duration_beats).limit_denominator(16),
        })
    
    # Sort notes by start time
    instrument.notes.sort(key=lambda n: n.start)
    
    # Add instrument to MIDI
    pm.instruments.append(instrument)
    
    # Save MIDI file
    pm.write(output_midi)
    print(f"MIDI file created from WAV: {output_midi}")
    print(f"Detected {len(notes)} notes")
    
    return pm, notes


def create_postpunk_guitar_pattern(
    output_midi: str = "postpunk_guitar.mid",
    tempo: float = 140.0,
    key_root: str = "E",
    pattern_length_measures: int = 4,
    use_power_chords: bool = True,
) -> pretty_midi.PrettyMIDI:
    """
    Create a post-punk style guitar pattern MIDI file.
    
    Post-punk guitar patterns typically feature:
    - Fast, driving rhythms (120-160 BPM)
    - Power chords (root + fifth)
    - Repetitive, angular riffs
    - Eighth note patterns with syncopation
    
    Args:
        output_midi: Path to save the output MIDI file
        tempo: BPM for the pattern (default: 140)
        key_root: Root note of the key (default: "E")
        pattern_length_measures: Number of measures to generate (default: 4)
        use_power_chords: Whether to use power chords (root + fifth) or single notes (default: True)
    
    Returns:
        The created PrettyMIDI object
    """
    # Create MIDI file
    pm = pretty_midi.PrettyMIDI()
    pm.time_signature_changes.append(pretty_midi.TimeSignature(4, 4, 0.0))
    
    # Create a distorted guitar instrument (program 30 = Distortion Guitar)
    guitar = pretty_midi.Instrument(program=30, name="Post-Punk Guitar")
    
    # Convert key root to MIDI note number
    root_note = pretty_midi.note_name_to_number(key_root + "2")  # Use octave 2 for power chords
    
    # Calculate timing
    beats_per_second = tempo / 60.0
    beats_per_measure = 4
    
    # Post-punk pattern: driving eighth notes with syncopation
    # Common pattern: downstrokes on beats, upstrokes on off-beats
    pattern = [
        # Measure 1: Strong downstrokes
        (0.0, 0.5),      # Beat 1
        (0.5, 0.5),     # Beat 1.5 (off-beat)
        (1.0, 0.5),     # Beat 2
        (1.5, 0.5),     # Beat 2.5
        (2.0, 0.5),     # Beat 3
        (2.5, 0.5),     # Beat 3.5
        (3.0, 0.5),     # Beat 4
        (3.5, 0.5),     # Beat 4.5
    ]
    
    # Add some variation for subsequent measures
    pattern_variation = [
        # Measure 2: Slight syncopation
        (0.0, 0.5),
        (0.75, 0.5),    # Slight delay
        (1.5, 0.5),
        (2.0, 0.5),
        (2.5, 0.5),
        (3.0, 0.5),
        (3.5, 0.5),
    ]
    
    # Generate notes for each measure
    for measure in range(pattern_length_measures):
        # Alternate between base pattern and variation
        current_pattern = pattern if measure % 2 == 0 else pattern_variation
        
        for beat_offset, duration in current_pattern:
            # Calculate absolute time
            absolute_beat = (measure * beats_per_measure) + beat_offset
            start_time = absolute_beat / beats_per_second
            end_time = (absolute_beat + duration) / beats_per_second
            
            if use_power_chords:
                # Power chord: root + fifth (7 semitones up)
                # Alternate root note slightly for variation (move by 5 semitones every other measure)
                root_pitch = root_note + (measure % 2) * 5
                fifth_pitch = root_pitch + 7
                
                # Add root note
                root_note_obj = pretty_midi.Note(
                    velocity=100,
                    pitch=root_pitch,
                    start=start_time,
                    end=end_time
                )
                guitar.notes.append(root_note_obj)
                
                # Add fifth (power chord)
                fifth_note_obj = pretty_midi.Note(
                    velocity=95,  # Slightly quieter
                    pitch=fifth_pitch,
                    start=start_time,
                    end=end_time
                )
                guitar.notes.append(fifth_note_obj)
            else:
                # Single note pattern
                pitch = root_note + (measure % 4) * 2  # Move up in minor thirds
                note = pretty_midi.Note(
                    velocity=100,
                    pitch=pitch,
                    start=start_time,
                    end=end_time
                )
                guitar.notes.append(note)
    
    # Sort notes by start time
    guitar.notes.sort(key=lambda n: n.start)
    
    # Add instrument to MIDI
    pm.instruments.append(guitar)
    
    # Save MIDI file
    pm.write(output_midi)
    print(f"Post-punk guitar pattern created: {output_midi}")
    print(f"Tempo: {tempo} BPM, Key: {key_root}, Measures: {pattern_length_measures}")
    
    return pm

