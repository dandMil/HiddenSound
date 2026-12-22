"""Local-only listening room requests, source safety and error handling."""

from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import app
from services.listening_room import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as session:
        yield session


def request_body():
    return {
        "title": "Two takes",
        "tracks": [{"key": name, "name": name, "file": name + ".wav"} for name in "AB"],
        "cues": [[0, "Intro"], [1.25, "Verse"]],
        "loop": True,
        "start": 1.25,
    }


def test_embedded_player_only(client):
    response = client.get("/api/listening-room/emblem.svg").raise_for_status()
    assert response.headers["content-type"].startswith("image/svg+xml")
    for k, name in enumerate("AB"):
        sf.write(name + ".wav", 0.2 * np.sin(np.arange(48000) * (k + 1) * 0.1), 16000)
    initial = {p: p.read_bytes() for p in Path().glob("*.wav")}
    response = client.post("/api/listening-room", json=request_body()).raise_for_status()
    assert response.headers["content-type"].startswith("text/html")
    assert "no-store" in response.headers["cache-control"]
    assert response.text.count('type="application/octet-stream"') == 2
    assert "Two takes" in response.text and "Verse" in response.text
    assert "__EMBLEM__" not in response.text and "<svg" in response.text
    assert "A.wav" not in response.text and str(Path.cwd()) not in response.text
    assert not list(Path().glob("*.html"))
    assert all(p.read_bytes() == data for p, data in initial.items())


def test_local_only(client):
    body = request_body()
    for data in [{"output": "unsafe.html"}, {"tracks": []}, {"cues": []}, {"start": -1}]:
        assert client.post("/api/listening-room", json={**body, **data}).status_code == 422
    assert client.post("/api/listening-room", json=body).status_code == 404
    assert not Path("unsafe.html").exists()


def test_render_bounds_and_recovery(client, monkeypatch):
    def fail(spec, max_duration):
        assert max_duration == 600 and spec["matchLoops"]
        raise ValueError("Check the cue order.")

    monkeypatch.setattr(api, "render_room", fail)
    for _ in range(2):
        response = client.post("/api/listening-room", json=request_body())
        assert response.status_code == 400
        assert response.json()["detail"] == "Check the cue order."
