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
  file_results: FileAnalysisResult[];
}

export interface GeneratePatternRequest {
  pattern?: number[];
  tempo: number;
  key_root: string;
  measures: number;
  output_filename: string;
}

