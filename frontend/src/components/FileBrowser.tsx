import React, { useRef, useState } from 'react';
import type { CleanupPreset, FileInfo } from '../types';
import { api } from '../api/client';

const audioTypes = new Set(['.wav', '.flac', '.mp3', '.ogg', '.aiff', '.aif']);

interface FileBrowserProps {
  onListen?: (files: string[]) => void;
  busy?: boolean;
  onFilesSelected: (files: string[]) => void;
  onDirectoryAnalyze: (directory: string) => void;
  onConversionComplete?: (result: any) => void;
  onCleanAnalyzeComplete?: (result: any) => void;
}

export const FileBrowser: React.FC<FileBrowserProps> = ({
  onListen,
  busy = false,
  onFilesSelected,
  onDirectoryAnalyze,
  onConversionComplete,
  onCleanAnalyzeComplete
}) => {
  const [directory, setDirectory] = useState('/Users/dandmil/Desktop/music_stems');
  const [files, setFiles] = useState<FileInfo[]>([]);
  const [selectedFiles, setSelectedFiles] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [fileTypeFilter, setFileTypeFilter] = useState<'all' | 'wav' | 'mid'>('all');
  const [converting, setConverting] = useState<string | null>(null);
  const [sourceDirectory, setSourceDirectory] = useState('/Users/dandmil/Downloads');
  const [organizing, setOrganizing] = useState(false);
  const [cleanPreset, setCleanPreset] = useState<CleanupPreset>('balanced');
  const [cleaningMidi, setCleaningMidi] = useState(false);
  const loadRequestRef = useRef(0);

  const loadFiles = async (targetDirectory?: string) => {
    const directoryToLoad = (targetDirectory ?? directory).trim();
    if (!directoryToLoad) {
      setError('Please enter a directory path');
      setFiles([]);
      setSelectedFiles(new Set());
      return;
    }

    const requestId = ++loadRequestRef.current;
    setLoading(true);
    setError(null);
    try {
      const result = await api.listFiles(directoryToLoad);
      // Ignore stale responses if a newer request was fired.
      if (requestId !== loadRequestRef.current) {
        return;
      }
      setFiles(result.files ?? []);
      setSelectedFiles(prev => {
        const valid = new Set(result.files.map(f => f.path));
        return new Set(Array.from(prev).filter(path => valid.has(path)));
      });
    } catch (err: any) {
      if (requestId === loadRequestRef.current) {
        setError(err.response?.data?.detail || err.message || 'Failed to load files');
      }
    } finally {
      if (requestId === loadRequestRef.current) {
        setLoading(false);
      }
    }
  };

  const toggleFile = (filePath: string) => {
    setSelectedFiles(prevSelected => {
      const newSelected = new Set(prevSelected);
      if (newSelected.has(filePath)) {
        newSelected.delete(filePath);
      } else {
        newSelected.add(filePath);
      }
      return newSelected;
    });
  };

  const selectAll = () => {
    // Select all filtered files, not all files
    setSelectedFiles(new Set(filteredFiles.map(f => f.path)));
  };

  const deselectAll = () => {
    setSelectedFiles(new Set());
  };

  const handleAnalyzeSelected = () => {
    if (selectedFiles.size === 0) {
      setError('Please select at least one file');
      return;
    }
    onFilesSelected(Array.from(selectedFiles));
  };

  const handleAnalyzeDirectory = () => {
    if (!directory.trim()) {
      setError('Please enter a directory path');
      return;
    }
    onDirectoryAnalyze(directory);
  };

  const handleConvertWavToMidi = async (wavFilePath: string) => {
    setConverting(wavFilePath);
    setError(null);
    try {
      const result = await api.convertWavToMidi(wavFilePath);
      
      // Reload files to show the new MIDI file
      if (directory.trim()) {
        const fileList = await api.listFiles(directory);
        setFiles(fileList.files);
      }
      
      // Pass conversion result to parent for display
      if (onConversionComplete) {
        onConversionComplete(result);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to convert WAV to MIDI');
    } finally {
      setConverting(null);
    }
  };

  const handleOrganizeFiles = async () => {
    if (!sourceDirectory.trim()) {
      setError('Please enter a source directory path');
      return;
    }
    if (!directory.trim()) {
      setError('Please enter a destination directory path');
      return;
    }

    setOrganizing(true);
    setError(null);
    try {
      const result = await api.organizeFiles(sourceDirectory, directory);
      
      if (result.success) {
        // Reload files to show newly moved items
        await loadFiles();
        alert(`Successfully moved ${result.moved_count} item(s) to ${directory}`);
      } else {
        const errorMsg = result.errors ? result.errors.join('\n') : 'Some errors occurred while organizing files';
        setError(errorMsg);
        if (result.moved_count > 0) {
          await loadFiles();
        }
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to organize files');
    } finally {
      setOrganizing(false);
    }
  };

  const handleCleanAnalyzeMidi = async () => {
    if (selectedMidiFiles.length === 0) {
      setError('Select at least one MIDI file to clean and analyze');
      return;
    }
    setCleaningMidi(true);
    setError(null);
    try {
      const result = await api.cleanAnalyzeMidi(selectedMidiFiles, cleanPreset);
      if (onCleanAnalyzeComplete) {
        onCleanAnalyzeComplete(result);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to clean and analyze MIDI files');
    } finally {
      setCleaningMidi(false);
    }
  };

  // Keep the order in which the user selected the recordings.
  const audio = Array.from(selectedFiles).filter(path =>
    audioTypes.has(path.slice(path.lastIndexOf('.')).toLowerCase())
  );

  // Get selected WAV files
  const selectedWavFiles = Array.from(selectedFiles).filter(filePath => {
    const file = files.find(f => f.path === filePath);
    return file && file.extension.toLowerCase() === '.wav';
  });
  const selectedMidiFiles = Array.from(selectedFiles).filter(filePath => {
    const file = files.find(f => f.path === filePath);
    return file && file.extension.toLowerCase() === '.mid';
  });

  // Filter files based on search query and file type
  const filteredFiles = files.filter(file => {
    const normalizedQuery = searchQuery.trim().toLowerCase();
    const matchesSearch =
      normalizedQuery.length === 0 ||
      file.name.toLowerCase().includes(normalizedQuery) ||
      file.path.toLowerCase().includes(normalizedQuery) ||
      file.extension.toLowerCase().includes(normalizedQuery);
    const matchesType = fileTypeFilter === 'all' || 
                       file.extension.toLowerCase() === `.${fileTypeFilter.toLowerCase()}`;
    return matchesSearch && matchesType;
  });

  return (
    <div className="file-browser">
      <h2>File Browser</h2>
      
      <div className="directory-input">
        <input
          type="text"
          value={directory}
          onChange={(e) => setDirectory(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              void loadFiles();
            }
          }}
          placeholder="Enter directory path (e.g., /path/to/music)"
          className="directory-path-input"
        />
        <button onClick={() => void loadFiles()} disabled={loading}>
          {loading ? 'Loading...' : 'Load Files'}
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="organize-section">
        <h3>Organize Files</h3>
        <p className="organize-description">
          Move Stems folders, .mp4, .wav, .zip, and .mid files from source to destination directory
        </p>
        <div className="organize-grid">
          <div className="organize-field">
            <label>Source Directory:</label>
            <input
              type="text"
              value={sourceDirectory}
              onChange={(e) => setSourceDirectory(e.target.value)}
              placeholder="/Users/dandmil/Downloads"
              className="directory-path-input"
            />
          </div>
          <div className="organize-field">
            <label>Destination Directory:</label>
            <input
              type="text"
              value={directory}
              onChange={(e) => setDirectory(e.target.value)}
              placeholder="/Users/dandmil/Desktop/music_stems"
              className="directory-path-input"
            />
          </div>
          <button
            onClick={handleOrganizeFiles}
            disabled={organizing}
            className="primary-button organize-files-btn"
          >
            {organizing ? 'Organizing...' : 'Organize Files'}
          </button>
        </div>
      </div>

      {files.length > 0 && (
        <div className="files-section">
          <div className="file-controls">
            <button onClick={selectAll}>Select All</button>
            <button onClick={deselectAll}>Deselect All</button>
            <span className="selection-count">
              {selectedFiles.size} of {files.length} selected
              {(searchQuery || fileTypeFilter !== 'all') && ` (${filteredFiles.length} filtered)`}
            </span>
          </div>

          <div className="search-container">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search files..."
              className="search-input"
            />
          </div>

          <div className="file-type-filter">
            <label className="filter-label">Filter by type:</label>
            <div className="filter-buttons">
              <button
                className={`filter-button ${fileTypeFilter === 'all' ? 'active' : ''}`}
                onClick={() => setFileTypeFilter('all')}
              >
                All
              </button>
              <button
                className={`filter-button ${fileTypeFilter === 'wav' ? 'active' : ''}`}
                onClick={() => setFileTypeFilter('wav')}
              >
                .wav
              </button>
              <button
                className={`filter-button ${fileTypeFilter === 'mid' ? 'active' : ''}`}
                onClick={() => setFileTypeFilter('mid')}
              >
                .mid
              </button>
            </div>
          </div>

          <div className="file-list">
            {filteredFiles.map((file) => (
              <div key={file.path} className="file-item">
                <input
                  type="checkbox"
                  id={`file-checkbox-${file.path}`}
                  checked={selectedFiles.has(file.path)}
                  onChange={() => toggleFile(file.path)}
                />
                <label htmlFor={`file-checkbox-${file.path}`} style={{ flex: 1, display: 'flex', alignItems: 'center', gap: '1rem', cursor: 'pointer' }}>
                  <span className="file-name">{file.name}</span>
                  <span className="file-size">{(file.size / 1024).toFixed(1)} KB</span>
                  <span className="file-extension">{file.extension}</span>
                </label>
              </div>
            ))}
          </div>

          {onListen && (
            <section>
              <h3>Audio</h3>
              <p>Select 2–6 versions in listening order for the room.</p>
              <button onClick={() => onListen(audio)}
                disabled={busy || loading || organizing || converting !== null || cleaningMidi || audio.length < 2 || audio.length > 6}>
                Listening room ({audio.length})
              </button>
            </section>
          )}

          <div className="action-buttons">
            <button
              onClick={handleAnalyzeSelected}
              disabled={selectedFiles.size === 0}
              className="primary-button"
            >
              Analyze Selected ({selectedFiles.size})
            </button>
            <button
              onClick={handleAnalyzeDirectory}
              className="secondary-button"
            >
              Analyze All in Directory
            </button>
            {selectedWavFiles.length > 0 && (
              <button
                onClick={async () => {
                  // Convert all selected WAV files sequentially
                  for (const wavFile of selectedWavFiles) {
                    await handleConvertWavToMidi(wavFile);
                  }
                }}
                disabled={converting !== null}
                className="convert-button"
              >
                {converting ? `Converting ${converting.split('/').pop()}...` : `Convert to MIDI (${selectedWavFiles.length})`}
              </button>
            )}
            {selectedMidiFiles.length > 0 && (
              <>
                <select
                  value={cleanPreset}
                  onChange={(e) => setCleanPreset(e.target.value as CleanupPreset)}
                  className="cleanup-preset-select"
                >
                  <option value="light">Cleanup: Light</option>
                  <option value="balanced">Cleanup: Balanced</option>
                  <option value="strict">Cleanup: Strict</option>
                </select>
                <button
                  onClick={handleCleanAnalyzeMidi}
                  disabled={cleaningMidi}
                  className="convert-button"
                >
                  {cleaningMidi ? 'Cleaning MIDI...' : `Clean + Analyze MIDI (${selectedMidiFiles.length})`}
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

