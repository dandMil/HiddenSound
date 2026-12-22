import axios from 'axios';
import type {
  FileInfo,
  AnalysisResult,
  GeneratePatternRequest,
  CleanupPreset,
  MidiCleanupSettings,
  RoomSpec,
} from '../types';

const API_BASE_URL = '/api';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

export function errorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.map(item => item.msg).join('. ') || fallback;
    }
  }
  return error instanceof Error ? error.message : fallback;
}

export const api = {
  listeningRoom: async (spec: RoomSpec): Promise<string> => {
    const response = await apiClient.post<string>('/listening-room', spec);
    return response.data;
  },

  // List files in a directory
  listFiles: async (directory: string, extensions?: string): Promise<{ files: FileInfo[]; total_files: number }> => {
    const params = new URLSearchParams({ directory });
    if (extensions) {
      params.append('extensions', extensions);
    }
    const response = await apiClient.get(`/files?${params.toString()}`);
    return response.data;
  },

  // Analyze selected files
  analyzeFiles: async (files: string[]): Promise<AnalysisResult> => {
    const response = await apiClient.post('/analyze', { files });
    return response.data;
  },

  // Analyze entire directory
  analyzeDirectory: async (directory: string, extensions?: string): Promise<AnalysisResult> => {
    const params = new URLSearchParams({ directory });
    if (extensions) {
      params.append('extensions', extensions);
    }
    const response = await apiClient.post(`/analyze-directory?${params.toString()}`);
    return response.data;
  },

  // Generate inspired pattern
  generatePattern: async (request: GeneratePatternRequest): Promise<{ success: boolean; output_path: string; filename: string }> => {
    const response = await apiClient.post('/generate-pattern', request);
    return response.data;
  },

  // Download generated file
  downloadFile: (filename: string): string => {
    return `${API_BASE_URL}/download/${filename}`;
  },

  // Get analysis summary
  getAnalysisSummary: async () => {
    const response = await apiClient.get('/analysis-summary');
    return response.data;
  },

  // Convert WAV to MIDI
  convertWavToMidi: async (wavFile: string, outputFilename?: string): Promise<{
    success: boolean;
    wav_file: string;
    midi_file: string;
    midi_filename: string;
    conversion_time: number;
    analysis: any;
    note_count: number;
  }> => {
    const params = new URLSearchParams({ wav_file: wavFile });
    if (outputFilename) {
      params.append('output_filename', outputFilename);
    }
    const response = await apiClient.post(`/convert-wav-to-midi?${params.toString()}`);
    return response.data;
  },

  // Clean and analyze MIDI for DAW recreation workflows
  cleanAnalyzeMidi: async (
    files: string[],
    preset: CleanupPreset = 'balanced',
    settings?: MidiCleanupSettings
  ): Promise<AnalysisResult> => {
    const response = await apiClient.post('/clean-analyze-midi', { files, preset, settings });
    return response.data;
  },

  // Organize files (move Stems folders, .mp4, .wav files)
  organizeFiles: async (
    sourceDirectory: string,
    destinationDirectory: string
  ): Promise<{
    success: boolean;
    moved_count: number;
    moved_items: Array<{ name: string; type: string; destination: string }>;
    errors: string[] | null;
  }> => {
    const params = new URLSearchParams({
      source_directory: sourceDirectory,
      destination_directory: destinationDirectory,
    });
    const response = await apiClient.post(`/organize-files?${params.toString()}`);
    return response.data;
  },
};

