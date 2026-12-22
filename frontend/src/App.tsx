import { useState } from 'react';
import { FileBrowser } from './components/FileBrowser';
import { ListeningRoom } from './components/ListeningRoom';
import { AnalysisResults } from './components/AnalysisResults';
import { PatternGenerator } from './components/PatternGenerator';
import type { AnalysisResult } from './types';
import { api } from './api/client';
import './App.css';

function App() {
  const [analysisResults, setAnalysisResults] = useState<AnalysisResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [roomFiles, setRoomFiles] = useState<string[] | null>(null);
  const [roomBusy, setRoomBusy] = useState(false);

  const handleFilesSelected = async (files: string[]) => {
    setRoomFiles(null);
    setLoading(true);
    try {
      const results = await api.analyzeFiles(files);
      setAnalysisResults(results);
    } catch (error: any) {
      console.error('Analysis failed:', error);
      alert(error.response?.data?.detail || error.message || 'Analysis failed');
    } finally {
      setLoading(false);
    }
  };

  const handleDirectoryAnalyze = async (directory: string) => {
    setRoomFiles(null);
    setLoading(true);
    try {
      const results = await api.analyzeDirectory(directory);
      setAnalysisResults(results);
    } catch (error: any) {
      console.error('Analysis failed:', error);
      alert(error.response?.data?.detail || error.message || 'Analysis failed');
    } finally {
      setLoading(false);
    }
  };

  const handleConversionComplete = (conversionResult: any) => {
    // Display the analysis results from the converted MIDI file
    if (conversionResult.analysis) {
      // Create an AnalysisResult structure from the conversion result
      const analysisResult: AnalysisResult = {
        total_files: 1,
        successful_analyses: conversionResult.analysis.success ? 1 : 0,
        failed_analyses: conversionResult.analysis.success ? 0 : 1,
        common_instruments: [],
        common_patterns: [],
        file_results: [conversionResult.analysis]
      };
      setRoomFiles(null);
      setAnalysisResults(analysisResult);
      
      // Show success message
      alert(`Successfully converted ${conversionResult.wav_file.split('/').pop()} to ${conversionResult.midi_filename}\n\nFound ${conversionResult.note_count} notes.`);
    }
  };

  const handleCleanAnalyzeComplete = (cleanResult: AnalysisResult) => {
    setRoomFiles(null);
    setAnalysisResults(cleanResult);
  };

  return (
    <div className="app">
      <header className="app-header">
        <h1>
          <img src="/api/listening-room/emblem.svg" width="42" height="40" alt="" /> HiddenSound
        </h1>
        <p>Analyze MIDI/WAV files to find common instruments and patterns</p>
      </header>

      <main className="app-main">
        <fieldset className="left-panel" disabled={roomBusy}>
          <FileBrowser
            onListen={setRoomFiles}
            busy={loading}
            onFilesSelected={handleFilesSelected}
            onDirectoryAnalyze={handleDirectoryAnalyze}
            onConversionComplete={handleConversionComplete}
            onCleanAnalyzeComplete={handleCleanAnalyzeComplete}
          />
        </fieldset>

        <div className="right-panel">
          {roomFiles ? (
            <ListeningRoom key={JSON.stringify(roomFiles)} files={roomFiles} busy={roomBusy} onBusyChange={setRoomBusy} />
          ) : (
            <>
              <AnalysisResults results={analysisResults} loading={loading} />
              {analysisResults && analysisResults.common_patterns.length > 0 && (
                <PatternGenerator patterns={analysisResults.common_patterns} />
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}

export default App;

