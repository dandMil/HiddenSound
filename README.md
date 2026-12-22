# HiddenSound

HiddenSound is a comprehensive application for analyzing MIDI and WAV files to discover common instruments and note patterns across multiple songs. It can generate new MIDI files with inspired patterns based on the analysis.

## Features

1. **File Analysis**: Analyze directories containing MIDI (.mid) or audio files (.wav, .mp3, .flac, .ogg)
2. **Common Instrument Detection**: Identify instruments that appear across multiple songs
3. **Pattern Recognition**: Find common note patterns and sequences shared between files
4. **MIDI Generation**: Create new MIDI files with patterns inspired by the analysis
5. **Web UI**: Modern React/TypeScript frontend for easy interaction

## Project Structure

```
HiddenSound/
├── app.py                 # FastAPI backend server
├── services/
│   ├── audio_detection.py      # Audio analysis utilities (tempo, time signature)
│   ├── midi_file_creator.py    # MIDI creation and WAV-to-MIDI conversion
│   └── pattern_analysis.py     # Core pattern analysis service
├── frontend/              # React/TypeScript frontend
│   ├── src/
│   │   ├── components/         # React components
│   │   ├── api/                # API client
│   │   └── types/              # TypeScript type definitions
│   └── package.json
└── generated/             # Output directory for generated MIDI files
```

## Setup

### Backend Setup

**Option 1: Using Pipenv (Recommended)**

1. **Install Pipenv** (if not already installed):
```bash
pip install pipenv
# Or using pipx: pipx install pipenv
# Or using brew: brew install pipenv
```

2. **Install dependencies**:
```bash
pipenv install --dev
```

3. **Activate the virtual environment**:
```bash
pipenv shell
```

**Option 2: Using pip and requirements.txt**

1. **Create a virtual environment** (if not already created):
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. **Install dependencies**:
```bash
pip install -r requirments.txt
```

3. **Set up environment variables** (optional):
Create a `.envfile` with:
```
MUSIC_DIR=/path/to/your/music/directory
sample_drum_mid=/path/to/sample/drum.mid
sample_synth_mid=/path/to/sample/synth.mid
```

4. **Run the backend server**:

If using Pipenv:
```bash
pipenv run python app.py
# Or with uvicorn directly:
pipenv run uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

If using traditional venv:
```bash
python app.py
# Or with uvicorn directly:
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

### Frontend Setup

1. **Navigate to the frontend directory**:
```bash
cd frontend
```

2. **Install dependencies**:
```bash
npm install
```

3. **Start the development server**:
```bash
npm run dev
```

The frontend will be available at `http://localhost:3000`

## Usage

### Using the Web UI

1. **Start both backend and frontend servers** (see Setup above)

2. **Open the application** in your browser at `http://localhost:3000`

3. **Load files**:
   - Enter a directory path containing MIDI or WAV files
   - Click "Load Files" to see all available files
   - Select individual files or click "Select All"

4. **Analyze files**:
   - Click "Analyze Selected" to analyze only selected files
   - Or click "Analyze All in Directory" to analyze everything

5. **View results**:
   - See common instruments across files
   - View common note patterns
   - Expand file details to see individual analysis results

6. **Generate inspired patterns**:
   - After analysis, use the Pattern Generator section
   - Select a base pattern (optional)
   - Set tempo, key root, and number of measures
   - Click "Generate MIDI Pattern" to create a new MIDI file
   - Download the generated file

### Using the API Directly

#### List files in a directory
```bash
curl "http://localhost:8000/api/files?directory=/path/to/music"
```

#### Analyze selected files
```bash
curl -X POST "http://localhost:8000/api/analyze" \
  -H "Content-Type: application/json" \
  -d '{"files": ["/path/to/file1.mid", "/path/to/file2.mid"]}'
```

#### Analyze entire directory
```bash
curl -X POST "http://localhost:8000/api/analyze-directory?directory=/path/to/music"
```

#### Generate pattern
```bash
curl -X POST "http://localhost:8000/api/generate-pattern" \
  -H "Content-Type: application/json" \
  -d '{
    "pattern": [0, 2, 4, 5, 7],
    "tempo": 120,
    "key_root": "C",
    "measures": 4,
    "output_filename": "my_pattern.mid"
  }'
```

## Listening room

1. Load a folder and select **two to six** versions of the same performance in listening order. Try the original, a reference, the previous mix and the current revision. Choose **Listening room** under **Audio**. The last version opens selected and paused.
2. Check the labels. **Skip (s)** trims extra lead-in for playback only. Line up the first beat and check a late cue, since the player cannot correct tempo drift. By default, playback ends with the shortest take after trimming. The app accepts up to ten minutes per comparison.
3. Add optional sections, one per line. Use seconds or minutes and seconds, starting at zero. A loop ends at the next cue or the end of the room.

   ```text
   0:00 Intro
   0:12 Verse
   0:32.5 Guitar returns
   0:40 Hook
   ```

4. For a focused review, expand **Start, looping and listening notes**, set the start to `32.5` and enable the opening loop. Choose **Open listening room**. Press **K** to play, **1–6** to switch versions in place, **L** to loop and **M** to check mono. **Full song** returns to zero and clears the loop.

**Save setup** writes a small `room.json` with source paths, labels, offsets, cues and listening settings. **Load setup** reuses it with selected files. If every path matches, the original order is restored. For replacement takes, select the same number of files in the intended order and check the version labels. Loading settings never adds unselected recordings.

**Save offline room** saves the player as a single HTML file with playable 320 kbps stereo previews. Open it directly in a browser. The player needs no server or network connection. Keep both the audio and local paths private. Use the original recordings for critical listening.

### Rebuild from a manifest

Copy the [example setup](services/listening_room/example.json) beside your mixes or use a setup downloaded from the app. From the repository root with the Python environment active, run the following command.

```bash
python -m services.listening_room "/path/to/song/room.json"
```

The builder resolves relative paths beside the manifest. It uses the optional `duration` in seconds or the shared span. A successful build replaces the named `output`, which defaults to `Listening room.html`. Use a new output name to keep an older room. Only build trusted local manifests. In the app, the server returns the HTML in memory and never accepts an output path.

The cards show source loudness (LUFS) and true peak (dBTP) over the compared span. The player matches the decoded previews with a shared target of −14.4 LUFS or lower to leave true-peak headroom. With `matchLoops` enabled, each section uses its own measured gains while looping. Very quiet or sub-second sections fall back to song levels. The sources stay unchanged.

The app and offline exporter use [one player template](services/listening_room/room.html). Edit its CSS color variables to change the waveform and controls together. The [emblem](services/listening_room/emblem.svg) is shared with the app header. Rebuild a saved room to pick up design changes.

## API Endpoints

- `POST /api/listening-room` - Render a local, self-contained HTML comparison from the selected recordings

- `GET /api/files` - List files in a directory
- `POST /api/analyze` - Analyze selected files
- `POST /api/analyze-directory` - Analyze all files in a directory
- `POST /api/generate-pattern` - Generate inspired MIDI pattern
- `GET /api/download/{filename}` - Download generated MIDI file
- `GET /api/analysis-summary` - Get current analysis summary

## How It Works

### Pattern Analysis

1. **MIDI Analysis**: 
   - Extracts instrument information (program, name, drum status)
   - Analyzes note sequences and intervals
   - Identifies pitch patterns

2. **Audio Analysis**:
   - Converts WAV files to MIDI using pitch detection
   - Detects tempo and time signature
   - Extracts note information

3. **Pattern Matching**:
   - Normalizes patterns by relative intervals (not absolute pitches)
   - Finds patterns that appear in multiple files
   - Tracks which files contain each pattern

4. **Instrument Tracking**:
   - Counts instrument occurrences across files
   - Calculates percentage of files using each instrument

### MIDI Generation

- Uses the most common patterns found in analysis
- Applies user-specified parameters (tempo, key, measures)
- Generates MIDI files with proper timing and note placement

## Dependencies

### Backend
- FastAPI - Web framework
- pretty_midi - MIDI file processing
- mido - MIDI file handling
- librosa - Audio analysis
- numpy - Numerical operations

### Frontend
- React - UI framework
- TypeScript - Type safety
- Vite - Build tool
- Axios - HTTP client

## Notes

- Audio-to-MIDI conversion works best with monophonic or single-instrument stems
- Pattern analysis requires at least 2 files to find common patterns
- Large directories may take time to analyze
- Generated MIDI files are saved in the `generated/` directory

## Listening room checks

```bash
python -m pytest -q
node tests/listening_room.cjs
```

## License

MIT
