"""Render synchronized, loudness-matched previews into a portable HTML player."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache, partial
from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import NamedTemporaryFile

import numpy as np
import soundfile as sf

AUDIO_EXTENSIONS = {".wav", ".flac", ".aiff", ".aif", ".ogg", ".mp3"}
TEMPLATE = Path(__file__).with_name("room.html")
EMBLEM = Path(__file__).with_name("emblem.svg")
RATE = 48000
DELAY = 1105  # LAME encoder and MP3 decoder delay, checked per preview.
RAW = ["-f", "f32le", "-ar", str(RATE), "-ac", "2"]
# Select the demuxer from the actual audio header. No playlist or URL resolution.
DEMUXERS = {
    "WAV": "wav",
    "WAVEX": "wav",
    "RF64": "wav",
    "FLAC": "flac",
    "MP3": "mp3",
    "AIFF": "aiff",
    "OGG": "ogg",
}


@dataclass(frozen=True)
class Version:
    key: str
    name: str
    path: Path
    demuxer: str
    offset: int
    available: int


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Please set {field} to non-empty text.")
    return value.strip()


def _seconds(value, field):
    if type(value) not in (float, int) or not 0 <= value < 2**53 / RATE:
        raise ValueError(f"Please set {field} to seconds, 0 or higher.")
    return value


def _version(entry, base: Path) -> Version:
    if not isinstance(entry, dict):
        raise ValueError("Each track needs a key, name and file.")
    key = _text(entry.get("key"), "key")
    name = _text(entry.get("name"), "name")
    path = (base / Path(_text(entry.get("file"), "file")).expanduser()).resolve()
    if path.suffix.lower() not in AUDIO_EXTENSIONS:
        raise ValueError(f"Select a WAV, FLAC, OGG, MP3 or AIFF file for {name}.")
    if not path.is_file():
        raise FileNotFoundError(f"Missing local audio file for {name}.")
    try:
        info = sf.info(path)
    except sf.SoundFileError as exc:
        raise ValueError(f"Could not read audio for {name}.") from exc
    demuxer = DEMUXERS.get(info.format)
    if not demuxer or info.frames <= 0 or info.samplerate <= 0:
        raise ValueError(f"Unsupported or empty recording for {name}.")
    offset = round(RATE * _seconds(entry.get("offset", 0), "offset"))
    available = round(RATE * info.frames / info.samplerate) - offset
    if available <= 0:
        raise ValueError(f"The offset goes beyond the end of {name}.")
    return Version(key, name, path, demuxer, offset, available)


def _player_config(spec: dict, duration: float):
    cues = spec.get("cues", [[0, "Full song"]])
    if not isinstance(cues, (list, tuple)) or not cues:
        raise ValueError("Provide at least one section or omit cues.")
    sections = []
    for cue in cues:
        if not isinstance(cue, (list, tuple)) or len(cue) != 2:
            raise ValueError("Each section needs [seconds, name].")
        t = _seconds(cue[0], "cue time")
        if (not sections and t != 0) or (sections and t < sections[-1][0] + 0.05 - 1e-9):
            raise ValueError("Start at 0 and use increasing sections of at least 0.05 seconds.")
        if t > duration - 0.05 + 1e-9:
            raise ValueError(
                f"Section {len(sections) + 1} needs to start at least 0.05 seconds "
                f"before the end of the comparison ({duration:.2f} seconds)."
            )
        sections.append([t, _text(cue[1], "cue name")])
    start = _seconds(spec.get("start", 0), "start")
    if start >= duration:
        raise ValueError("Start must be within the song.")
    for field in ("loop", "matchLoops"):
        if type(spec.get(field, False)) is not bool:
            raise ValueError(f"Use true or false for {field}.")
    return dict(length=duration, start=start, loop=spec.get("loop", False), cues=sections, tracks=[])


@lru_cache(maxsize=1)
def _ffmpeg() -> str:
    # Music analysis and MIDI workflows work without the optional room encoder.
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        path = shutil.which("ffmpeg")
        if path:
            return path
        raise RuntimeError("Install imageio-ffmpeg or FFmpeg to build a listening room.") from None


def _run(options, data=None):
    command = [_ffmpeg(), "-hide_banner", "-nostats", "-nostdin", *options]
    result = subprocess.run(command, input=data, capture_output=True)
    if result.returncode:
        raise ValueError(
            "FFmpeg could not process the audio. Check the files and support for libmp3lame and ebur128."
        )
    return result


def meters(data):
    report = (
        _run(
            [*RAW, "-i", "pipe:0", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"], data
        )
        .stderr.decode()
        .rsplit("Summary:", 1)[-1]
    )
    vals = []
    for key in ("I", "Peak", "LRA"):
        reading = re.search(key + r":\s*([-+.\d]+)\s", report)
        if not reading:
            raise ValueError("No usable meter reading. Check the source for silence.")
        vals.append(float(reading[1]))
    if vals[0] <= -70:
        raise ValueError("The audio is too quiet for reliable loudness matching.")
    return vals


def passage_meters(preview, a, b):
    if b - a < RATE:
        return None
    try:
        level, peak, _ = meters(preview[8 * a : 8 * b])
    except ValueError:
        return None
    return (level, peak) if level > -50 else None


def loop_gains(scans, tracks, target):
    # Anchor to the latest version as heard during full-song playback.
    # Lower that shared target if any preview needs more peak margin.
    if any(p is None for p in scans):
        return None
    anchor = scans[-1][0] + target - tracks[-1]["level"]
    safe = min(level - peak - 1.1 for level, peak in scans)
    level = round(min(anchor, safe), 1)
    return dict(target=level, gains=[round(level - x[0], 1) for x in scans])


def _render(track: Version, *, n: int, bounds: list[int]):
    key, name, offset = track.key, track.name, track.offset
    # Downmix and resample once. Measure the same time span that the user will hear.
    decoder = [
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        track.demuxer,
        "-i",
        str(track.path),
        "-map",
        "0:a:0",
        "-vn",
        "-af",
        f"aresample={RATE},atrim=start_sample={offset}:end_sample={offset+n},asetpts=PTS-STARTPTS",
    ]
    pcm = _run([*decoder, *RAW, "pipe:1"]).stdout
    missing = n - len(pcm) // 8
    if missing > RATE // 10:
        raise ValueError(f"{name} falls short by {missing/RATE:.3f} s. Check duration and offset.")
    pcm = pcm[: 8 * n] + bytes(max(0, missing) * 8)
    dry = np.frombuffer(pcm, "<f4").reshape(n, 2)
    if not np.isfinite(dry).all():
        raise ValueError(f"{name} contains invalid samples.")
    # 320 kbps at 48 kHz gives 960 bytes or 1280 base64 characters per frame.
    # No reservoir or tags. This makes random access into the embedded audio safe.
    opts = [
        *RAW,
        "-i",
        "pipe:0",
        "-map_metadata",
        "-1",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "320k",
        "-reservoir",
        "0",
        "-write_xing",
        "0",
        "-id3v2_version",
        "0",
        "-f",
        "mp3",
        "pipe:1",
    ]
    mp3 = _run(opts, pcm).stdout
    if len(mp3) % 960 or any(mp3[i : i + 3] != b"\xff\xfb\xe4" for i in range(0, len(mp3), 960)):
        raise ValueError(f"{name} could not be encoded as untagged 320 kbps MP3.")
    decoded = _run(["-f", "mp3", "-i", "pipe:0", *RAW, "pipe:1"], mp3).stdout
    preview = decoded[8 * DELAY : 8 * (DELAY + n)]
    if len(preview) != len(pcm):
        raise ValueError(f"{name} produced a truncated preview.")
    del decoded
    wet = np.frombuffer(preview, "<f4").reshape(n, 2)
    # Check the standard decoder offset against the strongest passage, including both channels.
    step = RATE // 4
    power = np.mean(dry * dry, axis=1)
    idx = np.arange(0, n, step)
    rms = np.sqrt(np.add.reduceat(power, idx) / np.diff(np.r_[idx, n]))
    start = max(0, min(n - 4 * RATE, int(np.argmax(rms)) * step - 2 * RATE))
    s = slice(start, start + 4 * RATE)
    score = np.corrcoef(dry[s].reshape(-1), wet[s].reshape(-1))[0, 1]
    if not np.isfinite(score) or score < 0.87:
        raise ValueError(f"{name} could not be aligned with its preview.")
    del dry, wet, power
    level, peak, _ = meters(preview)
    original, true_peak, lra = meters(pcm)
    info = dict(
        key=key,
        name=name,
        level=level,
        peak=peak,
        original=original,
        truePeak=true_peak,
        lra=lra,
        bars=np.round(rms, 5).tolist(),
    )
    info["scans"] = [passage_meters(preview, a, b) for a, b in zip(bounds, bounds[1:])]
    return info, b64encode(mp3).decode("ascii")


def render_room(spec: dict, *, max_duration: float | None = None, base: Path = Path(".")) -> str:
    """Build a private player in memory. Only the CLI honors the output path."""
    if not isinstance(spec, dict):
        raise ValueError("Expected an object containing the song title and tracks.")
    labels = {
        "TITLE": _text(spec.get("title"), "title"),
        "SUBTITLE": _text(
            spec.get("subtitle", "Switch versions at the same moment and the same loudness."),
            "subtitle",
        ),
        "NOTES": _text(
            spec.get("notes")
            or "Compare the current section, then use Full song to hear it in context.",
            "notes",
        ),
    }
    entries = spec.get("tracks")
    if not isinstance(entries, list) or not 2 <= len(entries) <= 6:
        raise ValueError("Provide between two and six versions.")
    tracks = [_version(entry, base) for entry in entries]
    shortest = min(t.available for t in tracks)
    n = (
        shortest
        if spec.get("duration") is None
        else round(RATE * _seconds(spec["duration"], "duration"))
    )
    if n < RATE:
        raise ValueError("Use at least one second of audio for loudness matching.")
    if max_duration is not None and n > RATE * max_duration:
        raise ValueError(f"Choose a duration of at most {max_duration:g} seconds for this comparison.")
    if n > shortest + RATE // 10:
        raise ValueError("A recording falls short. Check the duration and offsets.")

    config = _player_config(spec, n / RATE)
    bounds = [round(t * RATE) for t, _ in config["cues"]] + [n] if spec.get("matchLoops") else []
    before, after = TEMPLATE.read_text(encoding="utf-8").split("<!--EMBED-->")
    replacements = {name: escape(value) for name, value in labels.items()}
    replacements["EMBLEM"] = EMBLEM.read_text(encoding="utf-8")
    before = re.sub(r"__(TITLE|SUBTITLE|NOTES|EMBLEM)__", lambda m: replacements[m[1]], before)
    parts = [before]
    target = -14.4
    # Each worker holds stereo float buffers for both the source and decoded preview.
    with ThreadPoolExecutor(max_workers=2 if n <= 180 * RATE else 1) as pool:
        render = partial(_render, n=n, bounds=bounds)
        for i, (track, audio) in enumerate(pool.map(render, tracks)):
            config["tracks"].append(track)
            target = min(target, track["level"] - track["peak"] - 1.1)
            parts.append(f'<script type="application/octet-stream" id="audio{i}">{audio}</script>\n')
    config["target"] = round(target, 1)
    scans = zip(*(t.pop("scans") for t in config["tracks"]))
    config["loops"] = [loop_gains(scan, config["tracks"], config["target"]) for scan in scans]
    data = json.dumps(config, allow_nan=False).replace("<", r"\u003c")
    parts.append(after.replace("__CONFIG__", data))
    return "".join(parts)


def build(path: Path) -> Path:
    """Read a manifest and replace its output atomically after all checks pass."""
    path = path.expanduser().resolve()
    spec = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("Expected an object containing the song title and tracks.")
    output = (path.parent / _text(spec.get("output", "Listening room.html"), "output")).resolve()
    if output.suffix.lower() != ".html" or output in (path, TEMPLATE.resolve()):
        raise ValueError("Use a separate .html file for output.")
    html = render_room(spec, base=path.parent)
    output.parent.mkdir(parents=True, exist_ok=True)
    draft = NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False)
    tmp = Path(draft.name)
    try:
        with draft:
            draft.write(html)
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    return output
