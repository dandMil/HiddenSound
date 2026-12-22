"""Exercise offline rendering with generated audio and untrusted display names."""

import json
import re

import numpy as np
import pytest
import soundfile as sf

from services.listening_room import build, render_room
from services.listening_room.build import _ffmpeg, loop_gains


@pytest.fixture
def song(tmp_path):
    for i, (name, rate) in enumerate([("First.WAV", 44100), ("Second.flac", 48000)]):
        t = np.arange(round((3.2 if i == 0 else 4) * rate)) / rate
        x = 0.25 * np.sin(2 * np.pi * 440 * t)
        if i:
            x[t >= 1.5] *= 0.5
        sf.write(tmp_path / name, x, rate)
    return {
        "title": "Night <mix>",
        "tracks": [
            {"key": "A", "name": "Reference", "file": "First.WAV", "offset": 0.2},
            {"key": "B", "name": "Candidate", "file": "Second.flac"},
        ],
    }


def test_offline_player_with_relative_paths_and_local_levels(song, tmp_path):
    try:
        _ffmpeg()
    except RuntimeError as exc:
        pytest.skip(str(exc))
    unsafe = "</script><script>alert('unexpected')</script>"
    song["tracks"][0]["name"] = unsafe
    song.update(cues=[[0, "Intro"], [1.5, unsafe]], notes=unsafe, start=1.5, loop=True, matchLoops=True)
    manifest = tmp_path / "room.json"
    manifest.write_text(json.dumps(song))
    original = (tmp_path / "First.WAV").read_bytes()
    output = build(manifest)
    assert output == tmp_path / "Listening room.html"
    assert (tmp_path / "First.WAV").read_bytes() == original
    html = output.read_text()
    assert "Night &lt;mix&gt;" in html and unsafe not in html
    assert str(tmp_path) not in html and "First.WAV" not in html
    assert "<svg " in html and "__EMBLEM__" not in html
    assert html.count('type="application/octet-stream"') == 2
    config = json.loads(re.search(r'=\s*({.*"tracks":.*});', html)[1])
    assert config["length"] == 3
    assert config["start"] == 1.5 and config["loop"] is True
    assert config["tracks"][0]["name"] == config["cues"][1][1] == unsafe
    first, second = config["loops"]
    assert first["gains"][0] == pytest.approx(first["gains"][1], abs=0.2)
    assert second["gains"][1] - second["gains"][0] == pytest.approx(6, abs=0.2)


def test_loop_peak_margin_and_unmeasurable_passage():
    tracks = [{"level": -20}, {"level": -17}]
    result = loop_gains([(-20, -1), (-17, -6)], tracks, -14.4)
    assert result == {"target": -20.1, "gains": [-0.1, -3.1]}
    assert loop_gains([None, (-17, -6)], tracks, -14.4) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"duration": 0.5},
        {"duration": 3.5},
        {"start": 3},
        {"loop": 1},
        {"tracks": []},
        {"cues": [[0.5, "Intro"]]},
        {"cues": [[0, "Intro"], [0, "End"]]},
    ],
)
def test_invalid_review_preserves_previous_output(song, changes, tmp_path):
    previous = tmp_path / "Listening room.html"
    previous.write_text("intact")
    manifest = tmp_path / "room.json"
    manifest.write_text(json.dumps({**song, **changes}))
    with pytest.raises(ValueError):
        build(manifest)
    assert previous.read_text() == "intact"


def test_web_duration_limit_applies_to_derived_duration(song, tmp_path):
    with pytest.raises(ValueError, match="at most 2 seconds"):
        render_room(song, base=tmp_path, max_duration=2)


@pytest.mark.parametrize("filename", ["fake.wav", "directory.wav", "notes.txt", "missing.mp3"])
def test_disallow_non_audio_input(song, tmp_path, filename):
    (tmp_path / "fake.wav").write_text("#EXTM3U\nhttps://invalid.example/song.flac")
    (tmp_path / "directory.wav").mkdir()
    song["tracks"][0]["file"] = filename
    with pytest.raises((FileNotFoundError, ValueError)):
        render_room(song, base=tmp_path)
