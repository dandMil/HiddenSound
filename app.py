"""FastAPI application for HiddenSound - MIDI/WAV pattern analysis."""

from fastapi import FastAPI, HTTPException, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from pathlib import Path
import os
import shutil
from dotenv import load_dotenv
import numpy as np
import logging
import time

from services.pattern_analysis import PatternAnalyzer
from services.midi_file_creator import wav_to_midi
from services.listening_room.api import router as listening_room_router

load_dotenv(".envfile")

# Configure logging
# Only configure if not already configured (prevents duplicate handlers on reload)
if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('backend.log'),
            logging.StreamHandler()  # Also log to console
        ]
    )

logger = logging.getLogger(__name__)
# Set level for pattern_analysis module logger
logging.getLogger('services.pattern_analysis').setLevel(logging.INFO)


def convert_numpy_types(obj: Any) -> Any:
    """
    Recursively convert numpy types to native Python types for JSON serialization.
    
    Args:
        obj: The object to convert (can be dict, list, tuple, or scalar)
        
    Returns:
        Object with numpy types converted to native Python types
    """
    if isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {key: convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return type(obj)(convert_numpy_types(item) for item in obj)
    else:
        return obj

app = FastAPI(title="HiddenSound API", version="1.0.0")
app.include_router(listening_room_router)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global analyzer instance
analyzer = PatternAnalyzer()

# Request models
class AnalyzeRequest(BaseModel):
    files: List[str]
    directory: Optional[str] = None

class GeneratePatternRequest(BaseModel):
    pattern: Optional[List[int]] = None
    tempo: float = 120.0
    key_root: str = "C"
    measures: int = 4
    output_filename: str = "inspired_pattern.mid"

class MidiCleanupSettings(BaseModel):
    min_duration_ms: Optional[int] = None
    retrigger_window_ms: Optional[int] = None
    velocity_low_percentile: Optional[int] = None
    velocity_high_percentile: Optional[int] = None
    enforce_bass_monophonic: Optional[bool] = None
    trim_out_of_range: Optional[bool] = None

class CleanAnalyzeMidiRequest(BaseModel):
    files: List[str]
    preset: str = "balanced"  # light | balanced | strict
    settings: Optional[MidiCleanupSettings] = None


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "HiddenSound API", "version": "1.0.0"}


@app.get("/api/files")
async def list_files(
    directory: str = Query(..., description="Directory path to scan"),
    extensions: Optional[str] = Query(None, description="Comma-separated file extensions (e.g., '.mid,.wav')")
):
    """
    List all MIDI/WAV files in a directory.
    
    Args:
        directory: Path to the directory to scan
        extensions: Optional comma-separated list of extensions to filter
        
    Returns:
        List of file paths
    """
    try:
        dir_path = Path(directory)
        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"Directory not found: {directory}")
        
        if not dir_path.is_dir():
            raise HTTPException(status_code=400, detail=f"Path is not a directory: {directory}")
        
        # Default extensions
        if extensions is None:
            extensions = ['.mid', '.wav', '.mp3', '.flac', '.ogg', '.aif', '.aiff']
        else:
            extensions = [ext.strip() for ext in extensions.split(',')]
        
        # Find all matching files
        files = []
        for ext in extensions:
            files.extend(dir_path.glob(f"*{ext}"))
            files.extend(dir_path.glob(f"**/*{ext}"))
        # Deduplicate in case top-level files are matched by both patterns.
        unique_files = sorted(set(files))
        
        # Return relative paths and file info
        file_list = []
        for file_path in unique_files:
            file_list.append({
                "path": str(file_path),
                "name": file_path.name,
                "size": file_path.stat().st_size,
                "extension": file_path.suffix.lower()
            })
        
        return {
            "directory": directory,
            "total_files": len(file_list),
            "files": file_list
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/analyze")
async def analyze_files(request: AnalyzeRequest):
    """
    Analyze selected files for common instruments and patterns.
    
    NOTE: This function is READ-ONLY - it does not modify, move, or delete the original files.
    All file operations are read-only.
    
    Args:
        request: Request body with list of file paths
        
    Returns:
        Analysis results including common instruments and patterns
    """
    start_time = time.time()
    logger.info(f"Starting file analysis for {len(request.files)} file(s)")
    
    try:
        # Reset analyzer
        logger.info("Resetting analyzer state...")
        analyzer.analyzed_files = []
        analyzer.instrument_counter.clear()
        analyzer.note_patterns.clear()
        analyzer.common_patterns = []
        
        # Analyze each file
        results = []
        for idx, file_path in enumerate(request.files, 1):
            file_start_time = time.time()
            logger.info(f"[{idx}/{len(request.files)}] Analyzing: {file_path}")
            
            file_path_obj = Path(file_path)
            if not file_path_obj.exists():
                logger.warning(f"  File not found: {file_path}")
                results.append({
                    "file": file_path,
                    "success": False,
                    "error": "File not found"
                })
                continue
            
            try:
                result = analyzer.analyze_file(file_path)
                file_elapsed = time.time() - file_start_time
                success_status = "✓" if result.get("success") else "✗"
                logger.info(f"  {success_status} Completed in {file_elapsed:.2f}s - Notes: {result.get('total_notes', 0)}, Instruments: {len(result.get('instruments', []))}")
                results.append(result)
            except Exception as e:
                file_elapsed = time.time() - file_start_time
                logger.error(f"  ✗ Failed after {file_elapsed:.2f}s: {str(e)}")
                results.append({
                    "file": file_path,
                    "success": False,
                    "error": str(e)
                })
        
        # Find common patterns
        logger.info("Finding common instruments and patterns...")
        pattern_start = time.time()
        common_instruments = analyzer.find_common_instruments()
        common_patterns = analyzer.find_common_patterns()
        pattern_elapsed = time.time() - pattern_start
        logger.info(f"Pattern analysis completed in {pattern_elapsed:.2f}s - Found {len(common_instruments)} common instruments, {len(common_patterns)} patterns")
        
        total_elapsed = time.time() - start_time
        logger.info(f"Total analysis completed in {total_elapsed:.2f} seconds")
        
        response = {
            "total_files": len(request.files),
            "successful_analyses": len([r for r in results if r.get("success")]),
            "failed_analyses": len([r for r in results if not r.get("success")]),
            "common_instruments": common_instruments,
            "common_patterns": common_patterns,
            "file_results": results
        }
        
        # Convert numpy types to native Python types for JSON serialization
        return convert_numpy_types(response)
    except Exception as e:
        elapsed_time = time.time() - start_time
        logger.error(f"Error during file analysis (after {elapsed_time:.2f}s): {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/analyze-directory")
async def analyze_directory(
    directory: str = Query(..., description="Directory path to analyze"),
    extensions: Optional[str] = Query(None, description="Comma-separated file extensions")
):
    """
    Analyze all MIDI/WAV files in a directory.
    
    NOTE: This function is READ-ONLY - it does not modify, move, or delete the original files.
    All file operations are read-only.
    
    Args:
        directory: Path to the directory
        extensions: Optional comma-separated list of extensions
        
    Returns:
        Complete analysis results
    """
    start_time = time.time()
    logger.info(f"Starting directory analysis: {directory}")
    
    try:
        # Reset analyzer
        logger.info("Resetting analyzer state...")
        analyzer.analyzed_files = []
        analyzer.instrument_counter.clear()
        analyzer.note_patterns.clear()
        analyzer.common_patterns = []
        
        # Parse extensions
        file_extensions = None
        if extensions:
            file_extensions = [ext.strip() for ext in extensions.split(',')]
            logger.info(f"File extensions filter: {file_extensions}")
        else:
            logger.info("Using default file extensions: ['.mid', '.wav', '.mp3', '.flac', '.ogg']")
        
        # Analyze directory
        logger.info(f"Calling analyzer.analyze_directory()...")
        result = analyzer.analyze_directory(directory, file_extensions)
        
        elapsed_time = time.time() - start_time
        logger.info(f"Directory analysis completed in {elapsed_time:.2f} seconds")
        logger.info(f"Total files: {result.get('total_files', 0)}, Successful: {result.get('successful_analyses', 0)}, Failed: {result.get('failed_analyses', 0)}")
        
        # Convert numpy types to native Python types for JSON serialization
        return convert_numpy_types(result)
    except Exception as e:
        elapsed_time = time.time() - start_time
        logger.error(f"Error during directory analysis (after {elapsed_time:.2f}s): {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/generate-pattern")
async def generate_pattern(request: GeneratePatternRequest):
    """
    Generate a MIDI file with an inspired pattern based on analysis.
    
    Args:
        request: Generation parameters
        
    Returns:
        Path to generated MIDI file
    """
    try:
        # Create output directory if it doesn't exist
        output_dir = Path("generated")
        output_dir.mkdir(exist_ok=True)
        
        output_path = output_dir / request.output_filename
        
        # Generate pattern
        pm = analyzer.generate_inspired_pattern(
            output_path=str(output_path),
            base_pattern=request.pattern,
            tempo=request.tempo,
            key_root=request.key_root,
            measures=request.measures
        )
        
        return {
            "success": True,
            "output_path": str(output_path),
            "filename": request.output_filename,
            "message": f"Pattern generated successfully: {output_path}"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/download/{filename}")
async def download_file(filename: str):
    """
    Download a generated MIDI file.
    
    Args:
        filename: Name of the file to download
        
    Returns:
        File response
    """
    file_path = Path("generated") / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="audio/midi"
    )


@app.post("/api/clean-analyze-midi")
async def clean_analyze_midi(request: CleanAnalyzeMidiRequest):
    """
    Clean selected MIDI files to reduce common Suno artifacts and return before/after analyses.

    NOTE: This endpoint never modifies the original files. Cleaned MIDI files are written to
    generated/cleaned with collision-safe names.
    """
    start_time = time.time()
    logger.info("Starting clean+analyze MIDI for %d file(s)", len(request.files))

    if request.preset not in {"light", "balanced", "strict"}:
        raise HTTPException(status_code=400, detail="Invalid preset. Use one of: light, balanced, strict")

    cleaned_dir = Path("generated") / "cleaned"
    cleaned_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for idx, midi_file in enumerate(request.files, 1):
        file_start = time.time()
        logger.info("[%d/%d] Clean+analyze: %s", idx, len(request.files), midi_file)
        file_path = Path(midi_file)

        if not file_path.exists():
            results.append({
                "file": midi_file,
                "success": False,
                "error": "File not found",
            })
            continue

        if file_path.suffix.lower() != ".mid":
            results.append({
                "file": midi_file,
                "success": False,
                "error": "Only .mid files are supported in this endpoint",
            })
            continue

        try:
            output_name = f"{file_path.stem}_cleaned.mid"
            output_path = cleaned_dir / output_name
            counter = 1
            while output_path.exists():
                output_path = cleaned_dir / f"{file_path.stem}_cleaned_{counter}.mid"
                counter += 1

            cleaned_result = analyzer.clean_midi_for_daw(
                midi_file=str(file_path),
                preset=request.preset,
                overrides=request.settings.model_dump(exclude_none=True) if request.settings else None,
            )
            cleaned_pm = cleaned_result.pop("pm_cleaned")
            cleaned_pm.write(str(output_path))

            original_analysis = cleaned_result["original_analysis"]
            cleaned_analysis = cleaned_result["cleaned_analysis"]
            artifact_report = cleaned_result["artifact_report"]

            results.append({
                "file": str(file_path),
                "success": True,
                "cleaned_midi_file": str(output_path),
                "cleaned_midi_filename": output_path.name,
                "cleaned_midi_download": f"/api/download/cleaned/{output_path.name}",
                "original_analysis": original_analysis,
                "cleaned_analysis": {
                    **cleaned_analysis,
                    "file": str(output_path),
                },
                "artifact_report": artifact_report,
                "summary": {
                    "notes_before": original_analysis.get("total_notes", 0),
                    "notes_after": cleaned_analysis.get("total_notes", 0),
                    "notes_delta": cleaned_analysis.get("total_notes", 0) - original_analysis.get("total_notes", 0),
                },
                "processing_time": time.time() - file_start,
            })
        except Exception as e:
            logger.error("Error cleaning %s: %s", midi_file, str(e), exc_info=True)
            results.append({
                "file": midi_file,
                "success": False,
                "error": str(e),
            })

    total_success = len([r for r in results if r.get("success")])
    response = {
        "total_files": len(request.files),
        "successful_analyses": total_success,
        "failed_analyses": len(request.files) - total_success,
        "preset": request.preset,
        "file_results": results,
        "common_instruments": [],
        "common_patterns": [],
        "elapsed_seconds": time.time() - start_time,
    }
    return convert_numpy_types(response)


@app.get("/api/download/cleaned/{filename}")
async def download_cleaned_file(filename: str):
    """Download a cleaned MIDI file generated by /api/clean-analyze-midi."""
    file_path = Path("generated") / "cleaned" / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path=str(file_path), filename=filename, media_type="audio/midi")


@app.post("/api/convert-wav-to-midi")
async def convert_wav_to_midi(
    wav_file: str = Query(..., description="Path to WAV file to convert"),
    output_filename: Optional[str] = Query(None, description="Output MIDI filename (optional)")
):
    """
    Convert a WAV file to MIDI format.
    
    NOTE: This function does NOT modify or delete the original WAV file.
    It reads the WAV file and creates a NEW MIDI file. The original file remains unchanged.
    
    Args:
        wav_file: Path to the WAV file to convert
        output_filename: Optional output filename. If not provided, uses WAV filename with .mid extension
        
    Returns:
        Path to created MIDI file and analysis results
    """
    start_time = time.time()
    logger.info(f"Converting WAV to MIDI: {wav_file}")
    
    try:
        wav_path = Path(wav_file)
        if not wav_path.exists():
            raise HTTPException(status_code=404, detail=f"WAV file not found: {wav_file}")
        
        if wav_path.suffix.lower() != '.wav':
            raise HTTPException(status_code=400, detail=f"File is not a WAV file: {wav_file}")
        
        # Determine output path (same directory as WAV file)
        if output_filename:
            output_path = wav_path.parent / output_filename
        else:
            # Use same name as WAV but with .mid extension
            output_path = wav_path.with_suffix('.mid')
        
        # Check if output file already exists
        if output_path.exists():
            # Add a number suffix to avoid overwriting
            base_name = output_path.stem
            counter = 1
            while output_path.exists():
                output_path = wav_path.parent / f"{base_name}_{counter}.mid"
                counter += 1
        
        logger.info(f"Converting {wav_file} to {output_path}")
        conversion_start = time.time()
        
        # Convert WAV to MIDI
        pm, note_rows = wav_to_midi(str(wav_path), str(output_path))
        
        conversion_time = time.time() - conversion_start
        logger.info(f"Conversion completed in {conversion_time:.2f}s - Created {len(note_rows)} notes")
        
        # Analyze the newly created MIDI file
        logger.info(f"Analyzing converted MIDI file: {output_path}")
        analysis_start = time.time()
        
        # Reset analyzer for single file analysis
        analyzer.analyzed_files = []
        analyzer.instrument_counter.clear()
        analyzer.note_patterns.clear()
        analyzer.common_patterns = []
        
        result = analyzer.analyze_file(str(output_path))
        analysis_time = time.time() - analysis_start
        
        total_time = time.time() - start_time
        logger.info(f"Analysis completed in {analysis_time:.2f}s - Total time: {total_time:.2f}s")
        
        response = {
            "success": True,
            "wav_file": str(wav_path),
            "midi_file": str(output_path),
            "midi_filename": output_path.name,
            "conversion_time": conversion_time,
            "analysis": result,
            "note_count": len(note_rows)
        }
        
        return convert_numpy_types(response)
    except Exception as e:
        elapsed_time = time.time() - start_time
        logger.error(f"Error during WAV to MIDI conversion (after {elapsed_time:.2f}s): {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/analysis-summary")
async def get_analysis_summary():
    """
    Get summary of current analysis results.
    
    Returns:
        Summary of analyzed files, common instruments, and patterns
    """
    response = {
        "analyzed_files_count": len(analyzer.analyzed_files),
        "common_instruments": analyzer.find_common_instruments(),
        "common_patterns": analyzer.find_common_patterns()
    }
    # Convert numpy types to native Python types for JSON serialization
    return convert_numpy_types(response)


@app.post("/api/organize-files")
async def organize_files(
    source_directory: str = Query(..., description="Source directory to search for files"),
    destination_directory: str = Query(..., description="Destination directory to move files to")
):
    """
    Move Stems folders, .mp4, .wav, .zip, and .mid files from source to destination directory.
    Handles duplicate names by appending _1, _2, etc.
    
    WARNING: This is the ONLY function in the codebase that MOVES files (removes them from source).
    All other functions (analyze, convert, copy) are read-only or create new files only.
    
    Args:
        source_directory: Path to source directory (e.g., /Users/dandmil/Downloads)
        destination_directory: Path to destination directory (e.g., /Users/dandmil/Desktop/music_stems)
        
    Returns:
        Summary of moved files
    """
    try:
        source_path = Path(source_directory)
        dest_path = Path(destination_directory)
        
        if not source_path.exists():
            raise HTTPException(status_code=404, detail=f"Source directory not found: {source_directory}")
        
        if not source_path.is_dir():
            raise HTTPException(status_code=400, detail=f"Source path is not a directory: {source_directory}")
        
        # Create destination directory if it doesn't exist
        dest_path.mkdir(parents=True, exist_ok=True)
        
        if not dest_path.is_dir():
            raise HTTPException(status_code=400, detail=f"Destination path is not a directory: {destination_directory}")
        
        moved_items = []
        errors = []
        
        def get_unique_path(base_path: Path, is_dir: bool = False) -> Path:
            """Generate a unique path by appending _1, _2, etc. if needed."""
            if not base_path.exists():
                return base_path
            
            parent = base_path.parent
            stem = base_path.stem if not is_dir else base_path.name
            suffix = base_path.suffix if not is_dir else ""
            
            counter = 1
            while True:
                if is_dir:
                    new_name = f"{stem}_{counter}"
                    new_path = parent / new_name
                else:
                    new_name = f"{stem}_{counter}{suffix}"
                    new_path = parent / new_name
                
                if not new_path.exists():
                    return new_path
                counter += 1
        
        # Find and move folders containing "Stems" in the name
        # NOTE: shutil.move() removes files from the source location - this is intentional for this function only
        for item in source_path.iterdir():
            try:
                if item.is_dir() and "Stems" in item.name:
                    dest_item_path = dest_path / item.name
                    unique_dest_path = get_unique_path(dest_item_path, is_dir=True)
                    shutil.move(str(item), str(unique_dest_path))  # Moves file, removes from source
                    moved_items.append({
                        "name": item.name,
                        "type": "folder",
                        "destination": str(unique_dest_path)
                    })
                    logger.info(f"Moved folder: {item.name} -> {unique_dest_path.name}")
                
                # Move .mp4, .wav, .zip, and .mid files
                # NOTE: shutil.move() removes files from the source location - this is intentional for this function only
                elif item.is_file() and item.suffix.lower() in ['.mp4', '.wav', '.zip', '.mid']:
                    dest_item_path = dest_path / item.name
                    unique_dest_path = get_unique_path(dest_item_path, is_dir=False)
                    shutil.move(str(item), str(unique_dest_path))  # Moves file, removes from source
                    moved_items.append({
                        "name": item.name,
                        "type": "file",
                        "destination": str(unique_dest_path)
                    })
                    logger.info(f"Moved file: {item.name} -> {unique_dest_path.name}")
            except Exception as e:
                error_msg = f"Error moving {item.name}: {str(e)}"
                errors.append(error_msg)
                logger.error(error_msg)
        
        return {
            "success": len(errors) == 0,
            "moved_count": len(moved_items),
            "moved_items": moved_items,
            "errors": errors if errors else None
        }
    except Exception as e:
        logger.error(f"Error organizing files: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
