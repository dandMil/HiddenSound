export interface FileInfo {
  path: string;
  name: string;
  size: number;
  extension: string;
}

export interface InstrumentInfo {
  index: number;
  name: string;
  program: number;
  is_drum: boolean;
  note_count: number;
  pitch_sequence: number[];
  intervals: number[];
  notes: NoteInfo[];
}

export interface NoteInfo {
  pitch: number;
  pitch_name: string;
  start: number;
  end: number;
  velocity: number;
  duration: number;
}

export interface FileAnalysisResult {
  file: string;
  success: boolean;
  error?: string;
  instruments?: InstrumentInfo[];
  tempo?: number;
  time_signature?: [number, number];
  total_notes?: number;
  duration?: number;
  source?: string;
}

export interface CommonInstrument {
  name: string;
  occurrence_count: number;
  percentage: number;
}

export interface CommonPattern {
  pattern: number[];
  absolute_pattern: number[];
  pitch_names: string[];
  occurrence_count: number;
  files: string[];
  length: number;
}

export interface AnalysisResult {
  total_files: number;
  successful_analyses: number;
  failed_analyses: number;
  common_instruments: CommonInstrument[];
  common_patterns: CommonPattern[];
  file_results: Array<FileAnalysisResult | CleanAnalyzeFileResult>;
  preset?: CleanupPreset;
  elapsed_seconds?: number;
}

export interface GeneratePatternRequest {
  pattern?: number[];
  tempo: number;
  key_root: string;
  measures: number;
  output_filename: string;
}

export type CleanupPreset = 'light' | 'balanced' | 'strict';

export interface MidiCleanupSettings {
  min_duration_ms?: number;
  retrigger_window_ms?: number;
  velocity_low_percentile?: number;
  velocity_high_percentile?: number;
  enforce_bass_monophonic?: boolean;
  trim_out_of_range?: boolean;
}

export interface ArtifactTrackReport {
  track_index: number;
  track_name: string;
  role: string;
  notes_before: number;
  notes_after: number;
  notes_removed_short: number;
  retrigger_merges: number;
  velocity_clamped: number;
  range_trimmed: number;
  overlap_trims: number;
  changed: boolean;
}

export interface ArtifactReport {
  preset: CleanupPreset;
  settings: Required<MidiCleanupSettings>;
  notes_removed_short: number;
  retrigger_merges: number;
  velocity_clamped: number;
  range_trimmed: number;
  overlap_trims: number;
  tracks_processed: number;
  tracks_with_changes: number;
  track_reports: ArtifactTrackReport[];
  artifact_score: number;
  severity: 'low' | 'medium' | 'high';
}

export interface CleanAnalyzeFileResult {
  file: string;
  success: boolean;
  error?: string;
  cleaned_midi_file?: string;
  cleaned_midi_filename?: string;
  cleaned_midi_download?: string;
  original_analysis?: FileAnalysisResult;
  cleaned_analysis?: FileAnalysisResult;
  artifact_report?: ArtifactReport;
  summary?: {
    notes_before: number;
    notes_after: number;
    notes_delta: number;
  };
  processing_time?: number;
}

export interface RoomSpec {
  title: string;
  subtitle?: string;
  notes?: string;
  duration?: number;
  tracks: { file: string; key: string; name: string; offset: number }[];
  cues?: [number, string][];
  start: number;
  loop: boolean;
  matchLoops: boolean;
}
