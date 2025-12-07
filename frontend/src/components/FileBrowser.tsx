import React, { useState } from 'react';
import type { FileInfo } from '../types';
import { api } from '../api/client';

interface FileBrowserProps {
  onFilesSelected: (files: string[]) => void;
  onDirectoryAnalyze: (directory: string) => void;
  onConversionComplete?: (result: any) => void;
}

export const FileBrowser: React.FC<FileBrowserProps> = ({ onFilesSelected, onDirectoryAnalyze, onConversionComplete }) => {
  const [directory, setDirectory] = useState('/Users/dandmil/Desktop/music_stems');
  const [files, setFiles] = useState<FileInfo[]>([]);
  const [selectedFiles, setSelectedFiles] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [fileTypeFilter, setFileTypeFilter] = useState<'all' | 'wav' | 'mid'>('all');
  const [converting, setConverting] = useState<string | null>(null);

  const loadFiles = async () => {
    if (!directory.trim()) {
      setError('Please enter a directory path');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const result = await api.listFiles(directory);
      setFiles(result.files);
      setSelectedFiles(new Set());
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to load files');
    } finally {
      setLoading(false);
    }
  };

  const toggleFile = (filePath: string) => {
    const newSelected = new Set(selectedFiles);
    if (newSelected.has(filePath)) {
      newSelected.delete(filePath);
    } else {
      newSelected.add(filePath);
    }
    setSelectedFiles(newSelected);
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

  // Get selected WAV files
  const selectedWavFiles = Array.from(selectedFiles).filter(filePath => {
    const file = files.find(f => f.path === filePath);
    return file && file.extension.toLowerCase() === '.wav';
  });

  // Filter files based on search query and file type
  const filteredFiles = files.filter(file => {
    const matchesSearch = file.name.toLowerCase().includes(searchQuery.toLowerCase());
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
          placeholder="Enter directory path (e.g., /path/to/music)"
          className="directory-path-input"
        />
        <button onClick={loadFiles} disabled={loading}>
          {loading ? 'Loading...' : 'Load Files'}
        </button>
      </div>

      {error && <div className="error">{error}</div>}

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
              <label key={file.path} className="file-item">
                <input
                  type="checkbox"
                  checked={selectedFiles.has(file.path)}
                  onChange={() => toggleFile(file.path)}
                />
                <span className="file-name">{file.name}</span>
                <span className="file-size">{(file.size / 1024).toFixed(1)} KB</span>
                <span className="file-extension">{file.extension}</span>
              </label>
            ))}
          </div>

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
          </div>
        </div>
      )}
    </div>
  );
};

