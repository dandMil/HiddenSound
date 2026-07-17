"""Pattern analysis service for analyzing multiple MIDI/WAV files and finding common patterns."""

import os
import copy
from collections import defaultdict, Counter
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
import json
from tempfile import NamedTemporaryFile
import logging
import time

import librosa
import numpy as np
import pretty_midi
import mido
from services.audio_detection import detect_tempo, detect_time_signature
from services.midi_file_creator import wav_to_midi

logger = logging.getLogger(__name__)


def _clamp_key_signature_bytes(data: bytes) -> tuple[bytes, bool]:
    """Helper function to fix invalid key signature bytes in MIDI files."""
    pattern = b"\xff\x59\x02"
    ba = bytearray(data)
    idx = 0
    modified = False

    while idx <= len(ba) - 5:
        if ba[idx : idx + 3] == pattern:
            key_byte = ba[idx + 3]
            key_value = int.from_bytes(bytes([key_byte]), byteorder="big", signed=True)
            if key_value < -7 or key_value > 7:
                ba[idx + 3] = 0
                modified = True
            idx += 5
        else:
            idx += 1
    return bytes(ba), modified


def load_pretty_midi(midi_file: str) -> pretty_midi.PrettyMIDI:
    """Load a MIDI file with error handling for invalid key signatures."""
    try:
        return pretty_midi.PrettyMIDI(midi_file)
    except mido.midifiles.meta.KeySignatureError:
        raw = Path(midi_file).read_bytes()
        patched, modified = _clamp_key_signature_bytes(raw)
        if not modified:
            raise
        with NamedTemporaryFile(suffix=".mid", delete=False) as tmp:
            tmp.write(patched)
            tmp_path = Path(tmp.name)
        try:
            return pretty_midi.PrettyMIDI(tmp_path.as_posix())
        finally:
            tmp_path.unlink(missing_ok=True)


class PatternAnalyzer:
    """Analyzes multiple MIDI/WAV files to find common instruments and note patterns."""
    
    def __init__(self):
        self.analyzed_files: List[Dict[str, Any]] = []
        self.instrument_counter: Counter = Counter()
        self.note_patterns: Dict[str, List[Dict]] = defaultdict(list)
        self.common_patterns: List[Dict[str, Any]] = []
    
    def analyze_file(self, file_path: str) -> Dict[str, Any]:
        """
        Analyze a single MIDI or WAV file.
        
        NOTE: This function is READ-ONLY - it does not modify, move, or delete the original file.
        Any temporary files created during processing are cleaned up automatically.
        
        Args:
            file_path: Path to the MIDI or WAV file
            
        Returns:
            Dictionary containing analysis results
        """
        file_start = time.time()
        file_path_obj = Path(file_path)
        file_ext = file_path_obj.suffix.lower()
        
        logger.debug(f"  Analyzing {file_ext} file: {file_path}")
        
        try:
            if file_ext == '.mid':
                result = self._analyze_midi(file_path)
            elif file_ext in ['.wav', '.mp3', '.flac', '.ogg']:
                result = self._analyze_audio(file_path)
            else:
                raise ValueError(f"Unsupported file format: {file_ext}")
            
            elapsed = time.time() - file_start
            logger.debug(f"  Completed analysis in {elapsed:.2f}s")
            return result
        except Exception as e:
            elapsed = time.time() - file_start
            logger.error(f"  Analysis failed after {elapsed:.2f}s: {str(e)}")
            raise
    
    def _analyze_midi(self, file_path: str) -> Dict[str, Any]:
        """
        Analyze a MIDI file.
        
        NOTE: Read-only operation - does not modify the original file.
        """
        midi_start = time.time()
        logger.debug(f"    Loading MIDI file: {file_path}")
        try:
            pm = load_pretty_midi(file_path)
            load_time = time.time() - midi_start
            logger.debug(f"    MIDI file loaded in {load_time:.2f}s")
        except Exception as e:
            logger.error(f"    Failed to load MIDI file: {str(e)}")
            return {
                "file": file_path,
                "error": str(e),
                "success": False
            }
        
        result = self._build_midi_analysis_result(pm, file_path, update_counters=True)
        midi_elapsed = time.time() - midi_start
        
        logger.debug(
            "    MIDI analysis complete: %d instruments, %d notes, tempo=%.2f, duration=%.2fs",
            len(result.get("instruments", [])),
            int(result.get("total_notes", 0)),
            float(result.get("tempo", 120.0)),
            midi_elapsed,
        )
        self.analyzed_files.append(result)
        return result

    def _build_midi_analysis_result(
        self,
        pm: pretty_midi.PrettyMIDI,
        file_path: str,
        update_counters: bool = False
    ) -> Dict[str, Any]:
        """Build an analysis dictionary from an in-memory PrettyMIDI object."""
        instruments_info = []
        all_notes = []

        logger.debug(f"    Processing {len(pm.instruments)} instrument(s)...")
        for idx, instrument in enumerate(pm.instruments):
            instrument_name = instrument.name or f"Instrument {idx}"
            program = instrument.program
            is_drum = instrument.is_drum

            notes = []
            for note in sorted(instrument.notes, key=lambda n: (n.start, n.pitch)):
                note_info = {
                    "pitch": int(note.pitch),
                    "pitch_name": pretty_midi.note_number_to_name(int(note.pitch)),
                    "start": float(note.start),
                    "end": float(note.end),
                    "velocity": int(note.velocity),
                    "duration": float(note.end - note.start)
                }
                notes.append(note_info)
                all_notes.append(note_info)

            if len(notes) > 0:
                pitch_sequence = tuple([int(n["pitch"]) for n in notes[:16]])
                intervals = []
                for i in range(1, min(len(notes), 16)):
                    intervals.append(int(notes[i]["pitch"] - notes[i-1]["pitch"]))

                instruments_info.append({
                    "index": idx,
                    "name": instrument_name,
                    "program": program,
                    "is_drum": is_drum,
                    "note_count": len(notes),
                    "pitch_sequence": pitch_sequence,
                    "intervals": intervals,
                    "notes": notes[:50]
                })

                if update_counters:
                    instrument_key = f"{instrument_name} (Program {program})"
                    if is_drum:
                        instrument_key = "Drums"
                    self.instrument_counter[instrument_key] += 1

        tempo = pm.estimate_tempo() if hasattr(pm, "estimate_tempo") else 120.0
        time_sig = (4, 4)
        if pm.time_signature_changes:
            ts = pm.time_signature_changes[0]
            time_sig = (int(ts.numerator), int(ts.denominator))

        return {
            "file": file_path,
            "success": True,
            "instruments": instruments_info,
            "tempo": float(tempo),
            "time_signature": time_sig,
            "total_notes": len(all_notes),
            "duration": pm.get_end_time()
        }

    def _get_cleanup_settings(self, preset: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Resolve cleanup settings from preset + optional overrides."""
        presets: Dict[str, Dict[str, Any]] = {
            "light": {
                "min_duration_ms": 45,
                "retrigger_window_ms": 35,
                "velocity_low_percentile": 2,
                "velocity_high_percentile": 98,
                "enforce_bass_monophonic": False,
                "trim_out_of_range": True,
            },
            "balanced": {
                "min_duration_ms": 60,
                "retrigger_window_ms": 50,
                "velocity_low_percentile": 5,
                "velocity_high_percentile": 95,
                "enforce_bass_monophonic": True,
                "trim_out_of_range": True,
            },
            "strict": {
                "min_duration_ms": 80,
                "retrigger_window_ms": 70,
                "velocity_low_percentile": 10,
                "velocity_high_percentile": 90,
                "enforce_bass_monophonic": True,
                "trim_out_of_range": True,
            },
        }
        chosen = presets.get(preset, presets["balanced"]).copy()
        if overrides:
            for key, value in overrides.items():
                if key in chosen and value is not None:
                    chosen[key] = value
        return chosen

    def _infer_track_role(self, instrument: pretty_midi.Instrument) -> str:
        """Infer a coarse track role for conservative cleanup rules."""
        name = (instrument.name or "").lower()
        if instrument.is_drum:
            return "drums"
        if 32 <= instrument.program <= 39 or "bass" in name:
            return "bass"
        if any(token in name for token in ["lead", "vocal", "melody"]):
            return "lead"
        if any(token in name for token in ["pad", "chord", "keys", "piano"]):
            return "harmony"
        return "melodic"

    def clean_midi_for_daw(
        self,
        midi_file: str,
        preset: str = "balanced",
        overrides: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Clean a MIDI file and return before/after analyses and diagnostics."""
        pm_original = load_pretty_midi(midi_file)
        pm_cleaned = copy.deepcopy(pm_original)
        settings = self._get_cleanup_settings(preset, overrides)

        min_duration = float(settings["min_duration_ms"]) / 1000.0
        retrigger_window = float(settings["retrigger_window_ms"]) / 1000.0
        low_pct = float(settings["velocity_low_percentile"])
        high_pct = float(settings["velocity_high_percentile"])

        report: Dict[str, Any] = {
            "preset": preset if preset in ("light", "balanced", "strict") else "balanced",
            "settings": settings,
            "notes_removed_short": 0,
            "retrigger_merges": 0,
            "velocity_clamped": 0,
            "range_trimmed": 0,
            "overlap_trims": 0,
            "tracks_processed": 0,
            "tracks_with_changes": 0,
            "track_reports": []
        }

        for idx, instrument in enumerate(pm_cleaned.instruments):
            original_notes = sorted(instrument.notes, key=lambda n: (n.start, n.pitch))
            role = self._infer_track_role(instrument)
            report["tracks_processed"] += 1

            track_removed_short = 0
            track_retrigger_merges = 0
            track_velocity_clamped = 0
            track_range_trimmed = 0
            track_overlap_trims = 0

            notes = [n for n in original_notes if (n.end - n.start) >= min_duration]
            track_removed_short = len(original_notes) - len(notes)

            merged_notes: List[pretty_midi.Note] = []
            for note in notes:
                if (
                    merged_notes
                    and note.pitch == merged_notes[-1].pitch
                    and (note.start - merged_notes[-1].end) <= retrigger_window
                ):
                    merged_notes[-1].end = max(merged_notes[-1].end, note.end)
                    merged_notes[-1].velocity = int(round((merged_notes[-1].velocity + note.velocity) / 2))
                    track_retrigger_merges += 1
                else:
                    merged_notes.append(note)
            notes = merged_notes

            if notes:
                velocities = np.array([n.velocity for n in notes], dtype=float)
                low_bound = int(np.percentile(velocities, low_pct))
                high_bound = int(np.percentile(velocities, high_pct))
                for note in notes:
                    clamped = int(min(max(note.velocity, low_bound), high_bound))
                    if clamped != note.velocity:
                        track_velocity_clamped += 1
                        note.velocity = clamped

            if settings["trim_out_of_range"]:
                if role == "bass":
                    low_pitch, high_pitch = 28, 60
                elif role == "lead":
                    low_pitch, high_pitch = 45, 96
                elif role == "harmony":
                    low_pitch, high_pitch = 36, 96
                elif role == "drums":
                    low_pitch, high_pitch = 0, 127
                else:
                    low_pitch, high_pitch = 30, 108

                trimmed = []
                for note in notes:
                    if low_pitch <= note.pitch <= high_pitch:
                        trimmed.append(note)
                    else:
                        track_range_trimmed += 1
                notes = trimmed

            if settings["enforce_bass_monophonic"] and role == "bass":
                for i in range(1, len(notes)):
                    prev_note = notes[i - 1]
                    note = notes[i]
                    if note.start < prev_note.end:
                        prev_note.end = max(prev_note.start, note.start)
                        track_overlap_trims += 1

            notes = [n for n in notes if n.end > n.start]
            instrument.notes = notes

            changed = any(
                count > 0
                for count in (
                    track_removed_short,
                    track_retrigger_merges,
                    track_velocity_clamped,
                    track_range_trimmed,
                    track_overlap_trims,
                )
            )
            if changed:
                report["tracks_with_changes"] += 1

            report["notes_removed_short"] += track_removed_short
            report["retrigger_merges"] += track_retrigger_merges
            report["velocity_clamped"] += track_velocity_clamped
            report["range_trimmed"] += track_range_trimmed
            report["overlap_trims"] += track_overlap_trims
            report["track_reports"].append({
                "track_index": idx,
                "track_name": instrument.name or f"Instrument {idx}",
                "role": role,
                "notes_before": len(original_notes),
                "notes_after": len(notes),
                "notes_removed_short": track_removed_short,
                "retrigger_merges": track_retrigger_merges,
                "velocity_clamped": track_velocity_clamped,
                "range_trimmed": track_range_trimmed,
                "overlap_trims": track_overlap_trims,
                "changed": changed,
            })

        report["artifact_score"] = (
            report["notes_removed_short"] * 1.0
            + report["retrigger_merges"] * 1.25
            + report["velocity_clamped"] * 0.5
            + report["range_trimmed"] * 1.5
            + report["overlap_trims"] * 1.0
        )
        report["severity"] = (
            "high" if report["artifact_score"] >= 120
            else "medium" if report["artifact_score"] >= 40
            else "low"
        )

        original_analysis = self._build_midi_analysis_result(pm_original, midi_file, update_counters=False)
        cleaned_analysis = self._build_midi_analysis_result(pm_cleaned, midi_file, update_counters=False)
        cleaned_analysis["source"] = "cleaned_midi"
        original_analysis["source"] = "original_midi"

        return {
            "pm_cleaned": pm_cleaned,
            "original_analysis": original_analysis,
            "cleaned_analysis": cleaned_analysis,
            "artifact_report": report
        }
    
    def _analyze_audio(self, file_path: str) -> Dict[str, Any]:
        """
        Analyze an audio file by converting to MIDI first.
        
        NOTE: Read-only operation - does not modify the original file.
        Creates a temporary MIDI file for analysis and cleans it up automatically.
        """
        audio_start = time.time()
        logger.debug(f"    Converting audio to MIDI: {file_path}")
        try:
            # Convert WAV to MIDI (creates temporary file, does not modify original)
            conversion_start = time.time()
            temp_midi = str(Path(file_path).with_suffix('.temp.mid'))
            pm, note_rows = wav_to_midi(file_path, temp_midi)
            conversion_time = time.time() - conversion_start
            logger.debug(f"    Audio-to-MIDI conversion completed in {conversion_time:.2f}s")
            
            # Clean up temp file (temporary file only, original file unchanged)
            if os.path.exists(temp_midi):
                os.remove(temp_midi)
            
            # Analyze the converted MIDI
            instruments_info = []
            all_notes = []
            
            for idx, instrument in enumerate(pm.instruments):
                instrument_name = instrument.name or f"Audio-to-MIDI {idx}"
                
                notes = []
                for note in instrument.notes:
                    note_info = {
                        "pitch": int(note.pitch),
                        "pitch_name": pretty_midi.note_number_to_name(int(note.pitch)),
                        "start": float(note.start),
                        "end": float(note.end),
                        "velocity": int(note.velocity),
                        "duration": float(note.end - note.start)
                    }
                    notes.append(note_info)
                    all_notes.append(note_info)
                
                if len(notes) > 0:
                    pitch_sequence = tuple([int(n["pitch"]) for n in notes[:16]])
                    intervals = []
                    for i in range(1, min(len(notes), 16)):
                        intervals.append(int(notes[i]["pitch"] - notes[i-1]["pitch"]))
                    
                    instruments_info.append({
                        "index": idx,
                        "name": instrument_name,
                        "program": 0,  # Default for audio-to-MIDI
                        "is_drum": False,
                        "note_count": len(notes),
                        "pitch_sequence": pitch_sequence,
                        "intervals": intervals,
                        "notes": notes[:50]
                    })
                    
                    self.instrument_counter["Audio-to-MIDI"] += 1
            
            # Get tempo and time signature from detection
            y, sr = librosa.load(file_path, sr=None)
            tempo = detect_tempo(y, sr)
            time_sig_tuple = detect_time_signature(y, sr, tempo)
            # Ensure time signature is native Python tuple
            time_sig = (int(time_sig_tuple[0]), int(time_sig_tuple[1]))
            
            audio_elapsed = time.time() - audio_start
            result = {
                "file": file_path,
                "success": True,
                "instruments": instruments_info,
                "tempo": float(tempo),
                "time_signature": time_sig,
                "total_notes": len(all_notes),
                "duration": pm.get_end_time(),
                "source": "audio"
            }
            
            logger.debug(f"    Audio analysis complete: {len(instruments_info)} instruments, {len(all_notes)} notes, duration={audio_elapsed:.2f}s")
            self.analyzed_files.append(result)
            return result
            
        except Exception as e:
            audio_elapsed = time.time() - audio_start
            logger.error(f"    Audio analysis failed after {audio_elapsed:.2f}s: {str(e)}")
            return {
                "file": file_path,
                "error": str(e),
                "success": False
            }
    
    def find_common_instruments(self) -> List[Dict[str, Any]]:
        """
        Find instruments that appear in multiple songs.
        
        Returns:
            List of dictionaries with instrument info and occurrence count
        """
        common = []
        for instrument_name, count in self.instrument_counter.most_common():
            if count > 1:  # Appears in more than one file
                common.append({
                    "name": instrument_name,
                    "occurrence_count": count,
                    "percentage": (count / len(self.analyzed_files)) * 100 if self.analyzed_files else 0
                })
        return common
    
    def find_common_patterns(self, min_occurrences: int = 2) -> List[Dict[str, Any]]:
        """
        Find common note patterns across files.
        
        Args:
            min_occurrences: Minimum number of files a pattern must appear in
            
        Returns:
            List of common patterns with metadata
        """
        logger.debug(f"    Searching for patterns in {len(self.analyzed_files)} analyzed files...")
        # Collect all pitch sequences
        pattern_counter: Counter = Counter()
        pattern_files: Dict[Tuple, List[str]] = defaultdict(list)
        
        pattern_collect_start = time.time()
        for file_data in self.analyzed_files:
            if not file_data.get("success"):
                continue
            
            for instrument in file_data.get("instruments", []):
                pitch_seq = instrument.get("pitch_sequence", ())
                if len(pitch_seq) >= 4:  # At least 4 notes
                    # Normalize pattern (relative to first note)
                    if len(pitch_seq) > 0:
                        first_pitch = pitch_seq[0]
                        relative_pattern = tuple([p - first_pitch for p in pitch_seq])
                        pattern_counter[relative_pattern] += 1
                        pattern_files[relative_pattern].append(file_data["file"])
        
        pattern_collect_time = time.time() - pattern_collect_start
        logger.debug(f"    Collected {len(pattern_counter)} unique patterns in {pattern_collect_time:.2f}s")
        
        # Find patterns that appear in multiple files
        common_patterns = []
        for pattern, count in pattern_counter.most_common():
            if count >= min_occurrences:
                # Convert back to absolute pitches (using C as root for display)
                root_note = 60  # Middle C
                absolute_pattern = [int(root_note + interval) for interval in pattern]
                pitch_names = [pretty_midi.note_number_to_name(int(p)) for p in absolute_pattern]
                
                common_patterns.append({
                    "pattern": [int(interval) for interval in pattern],  # Relative intervals - ensure native int
                    "absolute_pattern": absolute_pattern,
                    "pitch_names": pitch_names,
                    "occurrence_count": int(count),  # Ensure native int
                    "files": list(set(pattern_files[pattern])),
                    "length": int(len(pattern))
                })
        
        self.common_patterns = common_patterns
        logger.debug(f"    Found {len(common_patterns)} patterns with {min_occurrences}+ occurrences")
        return common_patterns
    
    def analyze_directory(self, directory: str, file_extensions: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Analyze all MIDI/WAV files in a directory.
        
        Args:
            directory: Path to directory
            file_extensions: Optional list of extensions to filter (e.g., ['.mid', '.wav'])
            
        Returns:
            Summary of analysis
        """
        dir_start = time.time()
        if file_extensions is None:
            file_extensions = ['.mid', '.wav', '.mp3', '.flac', '.ogg']
        
        directory_path = Path(directory)
        if not directory_path.exists():
            raise ValueError(f"Directory does not exist: {directory}")
        
        # Find all matching files
        logger.info(f"Scanning directory for files with extensions: {file_extensions}")
        scan_start = time.time()
        files = []
        for ext in file_extensions:
            files.extend(directory_path.glob(f"*{ext}"))
            files.extend(directory_path.glob(f"**/*{ext}"))
        scan_time = time.time() - scan_start
        
        logger.info(f"Found {len(files)} file(s) in {scan_time:.2f}s")
        if len(files) > 0:
            logger.info(f"First few files: {[str(f.name) for f in files[:5]]}")
        
        # Analyze each file
        results = []
        for idx, file_path in enumerate(files, 1):
            file_start = time.time()
            logger.info(f"  [{idx}/{len(files)}] Processing: {file_path.name}")
            try:
                result = self.analyze_file(str(file_path))
                file_elapsed = time.time() - file_start
                success = "✓" if result.get("success") else "✗"
                logger.info(f"    {success} Completed in {file_elapsed:.2f}s")
                results.append(result)
            except Exception as e:
                file_elapsed = time.time() - file_start
                logger.error(f"    ✗ Failed after {file_elapsed:.2f}s: {str(e)}")
                results.append({
                    "file": str(file_path),
                    "error": str(e),
                    "success": False
                })
        
        logger.info("Finding common instruments...")
        instrument_start = time.time()
        common_instruments = self.find_common_instruments()
        instrument_time = time.time() - instrument_start
        logger.info(f"Found {len(common_instruments)} common instruments in {instrument_time:.2f}s")
        
        logger.info("Finding common patterns...")
        pattern_start = time.time()
        common_patterns = self.find_common_patterns()
        pattern_time = time.time() - pattern_start
        logger.info(f"Found {len(common_patterns)} common patterns in {pattern_time:.2f}s")
        
        total_time = time.time() - dir_start
        logger.info(f"Directory analysis complete in {total_time:.2f}s total")
        
        return {
            "total_files": len(files),
            "successful_analyses": len([r for r in results if r.get("success")]),
            "failed_analyses": len([r for r in results if not r.get("success")]),
            "common_instruments": common_instruments,
            "common_patterns": common_patterns,
            "file_results": results
        }
    
    def generate_inspired_pattern(
        self,
        output_path: str,
        base_pattern: Optional[List[int]] = None,
        tempo: float = 120.0,
        key_root: str = "C",
        measures: int = 4
    ) -> pretty_midi.PrettyMIDI:
        """
        Generate a MIDI file with an inspired pattern based on analysis.
        
        Args:
            output_path: Path to save the generated MIDI
            base_pattern: Optional base pattern (relative intervals). If None, uses most common pattern
            tempo: Tempo in BPM
            key_root: Root note of the key
            measures: Number of measures to generate
            
        Returns:
            Generated PrettyMIDI object
        """
        # Use most common pattern if none provided
        if base_pattern is None:
            if self.common_patterns:
                base_pattern = self.common_patterns[0]["pattern"]
            else:
                # Default pattern: simple scale
                base_pattern = [0, 2, 4, 5, 7, 9, 11, 12]
        
        # Create MIDI file
        pm = pretty_midi.PrettyMIDI()
        pm.time_signature_changes.append(pretty_midi.TimeSignature(4, 4, 0.0))
        
        # Determine most common instrument from analysis
        if self.instrument_counter:
            most_common_instrument = self.instrument_counter.most_common(1)[0][0]
            # Try to extract program number if available
            program = 0  # Default to piano
            if "Program" in most_common_instrument:
                try:
                    program = int(most_common_instrument.split("Program ")[1].split(")")[0])
                except:
                    pass
        else:
            program = 0
        
        instrument = pretty_midi.Instrument(program=program, name="Inspired Pattern")
        
        # Convert key root to MIDI note
        root_note = pretty_midi.note_name_to_number(key_root + "4")  # Use octave 4
        
        # Calculate timing
        beats_per_second = tempo / 60.0
        beats_per_measure = 4
        note_duration_beats = beats_per_measure / len(base_pattern)  # Distribute pattern across measure
        
        # Generate notes
        for measure in range(measures):
            for i, interval in enumerate(base_pattern):
                absolute_beat = (measure * beats_per_measure) + (i * note_duration_beats)
                start_time = absolute_beat / beats_per_second
                end_time = (absolute_beat + note_duration_beats) / beats_per_second
                
                pitch = root_note + interval
                pitch = max(0, min(127, pitch))  # Clamp to valid range
                
                note = pretty_midi.Note(
                    velocity=100,
                    pitch=pitch,
                    start=start_time,
                    end=end_time
                )
                instrument.notes.append(note)
        
        # Sort notes
        instrument.notes.sort(key=lambda n: n.start)
        pm.instruments.append(instrument)
        
        # Save
        pm.write(output_path)
        return pm

