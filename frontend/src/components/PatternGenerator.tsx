import React, { useState } from 'react';
import type { CommonPattern } from '../types';
import { api } from '../api/client';

interface PatternGeneratorProps {
  patterns: CommonPattern[];
}

export const PatternGenerator: React.FC<PatternGeneratorProps> = ({ patterns }) => {
  const [selectedPattern, setSelectedPattern] = useState<number | null>(null);
  const [tempo, setTempo] = useState(120);
  const [keyRoot, setKeyRoot] = useState('C');
  const [measures, setMeasures] = useState(4);
  const [outputFilename, setOutputFilename] = useState('inspired_pattern.mid');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ success: boolean; filename: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const keyRoots = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];

  const handleGenerate = async () => {
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const pattern = selectedPattern !== null && patterns[selectedPattern]
        ? patterns[selectedPattern].pattern
        : undefined;

      const response = await api.generatePattern({
        pattern,
        tempo,
        key_root: keyRoot,
        measures,
        output_filename: outputFilename,
      });

      setResult(response);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to generate pattern');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="pattern-generator">
      <h2>Generate Inspired Pattern</h2>

      {patterns.length > 0 && (
        <div className="pattern-selector">
          <label>
            <span>Base Pattern (optional):</span>
            <select
              value={selectedPattern === null ? '' : selectedPattern}
              onChange={(e) => setSelectedPattern(e.target.value === '' ? null : parseInt(e.target.value))}
            >
              <option value="">None (use most common)</option>
              {patterns.map((pattern, idx) => (
                <option key={idx} value={idx}>
                  Pattern #{idx + 1} - {pattern.pitch_names.join(', ')} ({pattern.occurrence_count} occurrences)
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      <div className="generator-controls">
        <label>
          <span>Tempo (BPM):</span>
          <input
            type="number"
            value={tempo}
            onChange={(e) => setTempo(parseInt(e.target.value) || 120)}
            min="60"
            max="200"
          />
        </label>

        <label>
          <span>Key Root:</span>
          <select
            value={keyRoot}
            onChange={(e) => setKeyRoot(e.target.value)}
          >
            {keyRoots.map(key => (
              <option key={key} value={key}>{key}</option>
            ))}
          </select>
        </label>

        <label>
          <span>Measures:</span>
          <input
            type="number"
            value={measures}
            onChange={(e) => setMeasures(parseInt(e.target.value) || 4)}
            min="1"
            max="16"
          />
        </label>

        <label>
          <span>Output Filename:</span>
          <input
            type="text"
            value={outputFilename}
            onChange={(e) => setOutputFilename(e.target.value)}
            placeholder="inspired_pattern.mid"
          />
        </label>
      </div>

      <button
        onClick={handleGenerate}
        disabled={loading}
        className="generate-button"
      >
        {loading ? 'Generating...' : 'Generate MIDI Pattern'}
      </button>

      {error && <div className="error">{error}</div>}

      {result && (
        <div className="generation-result">
          <p className="success-message">Pattern generated successfully!</p>
          <a
            href={api.downloadFile(result.filename)}
            download
            className="download-link"
          >
            Download {result.filename}
          </a>
        </div>
      )}
    </div>
  );
};

