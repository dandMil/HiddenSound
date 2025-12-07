import React from 'react';
import type { AnalysisResult, CommonPattern, CommonInstrument } from '../types';

interface AnalysisResultsProps {
  results: AnalysisResult | null;
  loading: boolean;
}

export const AnalysisResults: React.FC<AnalysisResultsProps> = ({ results, loading }) => {
  if (loading) {
    return (
      <div className="analysis-results loading">
        <p>Analyzing files... This may take a while.</p>
      </div>
    );
  }

  if (!results) {
    return null;
  }

  return (
    <div className="analysis-results">
      <h2>Analysis Results</h2>
      
      <div className="summary">
        <div className="summary-item">
          <span className="label">Total Files:</span>
          <span className="value">{results.total_files}</span>
        </div>
        <div className="summary-item">
          <span className="label">Successful:</span>
          <span className="value success">{results.successful_analyses}</span>
        </div>
        <div className="summary-item">
          <span className="label">Failed:</span>
          <span className="value error">{results.failed_analyses}</span>
        </div>
      </div>

      <CommonInstruments instruments={results.common_instruments} />
      <CommonPatterns patterns={results.common_patterns} />
      
      <FileDetails files={results.file_results} />
    </div>
  );
};

const CommonInstruments: React.FC<{ instruments: CommonInstrument[] }> = ({ instruments }) => {
  if (instruments.length === 0) {
    return (
      <div className="section">
        <h3>Common Instruments</h3>
        <p>No common instruments found across multiple files.</p>
      </div>
    );
  }

  return (
    <div className="section">
      <h3>Common Instruments</h3>
      <div className="instruments-list">
        {instruments.map((inst, idx) => (
          <div key={idx} className="instrument-item">
            <span className="instrument-name">{inst.name}</span>
            <span className="instrument-count">
              Appears in {inst.occurrence_count} file{inst.occurrence_count !== 1 ? 's' : ''}
            </span>
            <div className="progress-bar">
              <div
                className="progress-fill"
                style={{ width: `${inst.percentage}%` }}
              />
            </div>
            <span className="percentage">{inst.percentage.toFixed(1)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
};

const CommonPatterns: React.FC<{ patterns: CommonPattern[] }> = ({ patterns }) => {
  if (patterns.length === 0) {
    return (
      <div className="section">
        <h3>Common Note Patterns</h3>
        <p>No common patterns found across multiple files.</p>
      </div>
    );
  }

  return (
    <div className="section">
      <h3>Common Note Patterns</h3>
      <div className="patterns-list">
        {patterns.map((pattern, idx) => (
          <div key={idx} className="pattern-item">
            <div className="pattern-header">
              <span className="pattern-index">Pattern #{idx + 1}</span>
              <span className="pattern-occurrence">
                Found in {pattern.occurrence_count} file{pattern.occurrence_count !== 1 ? 's' : ''}
              </span>
            </div>
            <div className="pattern-notes">
              <span className="pattern-label">Notes:</span>
              <div className="note-sequence">
                {pattern.pitch_names.map((note, noteIdx) => (
                  <span key={noteIdx} className="note-badge">
                    {note}
                  </span>
                ))}
              </div>
            </div>
            <div className="pattern-intervals">
              <span className="pattern-label">Intervals:</span>
              <span className="interval-sequence">
                [{pattern.pattern.join(', ')}]
              </span>
            </div>
            <div className="pattern-files">
              <span className="pattern-label">Files:</span>
              <ul>
                {pattern.files.map((file, fileIdx) => (
                  <li key={fileIdx}>{file.split('/').pop()}</li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

const FileDetails: React.FC<{ files: any[] }> = ({ files }) => {
  const [expanded, setExpanded] = React.useState<Set<number>>(new Set());

  const toggleExpand = (idx: number) => {
    const newExpanded = new Set(expanded);
    if (newExpanded.has(idx)) {
      newExpanded.delete(idx);
    } else {
      newExpanded.add(idx);
    }
    setExpanded(newExpanded);
  };

  return (
    <div className="section">
      <h3>File Details</h3>
      <div className="files-details">
        {files.map((file, idx) => (
          <div key={idx} className="file-detail-item">
            <div
              className="file-detail-header"
              onClick={() => toggleExpand(idx)}
            >
              <span className={`expand-icon ${expanded.has(idx) ? 'expanded' : ''}`}>▶</span>
              <span className="file-name">{file.file.split('/').pop()}</span>
              <span className={`status-badge ${file.success ? 'success' : 'error'}`}>
                {file.success ? '✓' : '✗'}
              </span>
            </div>
            {expanded.has(idx) && (
              <div className="file-detail-content">
                {file.success ? (
                  <>
                    <p><strong>Instruments:</strong> {file.instruments?.length || 0}</p>
                    <p><strong>Tempo:</strong> {file.tempo?.toFixed(1)} BPM</p>
                    <p><strong>Time Signature:</strong> {file.time_signature?.join('/')}</p>
                    <p><strong>Total Notes:</strong> {file.total_notes}</p>
                    <p><strong>Duration:</strong> {file.duration?.toFixed(2)}s</p>
                    
                    {file.instruments && file.instruments.length > 0 && (
                      <div className="file-instruments">
                        <h4>Instruments & Notes</h4>
                        {file.instruments.map((instrument: any, instIdx: number) => (
                          <div key={instIdx} className="instrument-detail">
                            <div className="instrument-detail-header">
                              <strong>{instrument.name}</strong>
                              <span className="instrument-meta">
                                {instrument.note_count} note{instrument.note_count !== 1 ? 's' : ''}
                                {instrument.is_drum && ' • Drums'}
                              </span>
                            </div>
                            {instrument.notes && instrument.notes.length > 0 && (
                              <div className="notes-display">
                                <div className="notes-header">
                                  <span>Notes:</span>
                                </div>
                                <div className="notes-grid">
                                  {instrument.notes.map((note: any, noteIdx: number) => (
                                    <div key={noteIdx} className="note-detail-item">
                                      <span className="note-pitch">{note.pitch_name}</span>
                                      <span className="note-info">
                                        Pitch: {note.pitch} • 
                                        Vel: {note.velocity} • 
                                        Dur: {note.duration.toFixed(2)}s
                                      </span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  <p className="error-message">Error: {file.error}</p>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

