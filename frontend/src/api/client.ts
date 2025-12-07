import axios from 'axios';
import type { FileInfo, AnalysisResult, GeneratePatternRequest } from '../types';

const API_BASE_URL = '/api';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const api = {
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
};

