"""A local preview is returned to its caller, never written into the web root."""

from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from .build import EMBLEM, render_room

router = APIRouter(prefix="/api/listening-room", tags=["Listening room"])
# Keep concurrent requests from stacking multiple sets of decoded stereo buffers.
_render_slot = BoundedSemaphore(1)
Seconds = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]
Label = Annotated[str, Field(min_length=1, max_length=160)]


class Version(BaseModel):
    file: str = Field(min_length=1, max_length=4096)
    key: str = Field(min_length=1, max_length=12)
    name: Label
    offset: Seconds = 0


class Room(BaseModel):
    # Destination paths are only available in the local command-line builder.
    model_config = ConfigDict(extra="forbid")
    title: Label
    tracks: list[Version] = Field(min_length=2, max_length=6)
    subtitle: str | None = Field(None, max_length=500)
    notes: str | None = Field(None, max_length=4000)
    duration: Seconds | None = None
    cues: list[tuple[Seconds, Label]] | None = Field(None, min_length=1, max_length=100)
    start: Seconds = 0
    loop: bool = False
    matchLoops: bool = True


@router.get("/emblem.svg", response_class=FileResponse)
def emblem():
    return FileResponse(EMBLEM, media_type="image/svg+xml")


@router.post("", response_class=HTMLResponse)
def listening_room(room: Room):
    if not _render_slot.acquire(blocking=False):
        raise HTTPException(409, "A listening room is already being prepared. Try again shortly.")
    try:
        spec = room.model_dump(exclude_none=True)
        html = render_room(spec, max_duration=600)
        return HTMLResponse(
            html, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            404, "A recording is missing. Reload the folder and select it again."
        ) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, "Check that HiddenSound can read each recording.") from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(
            503, "Could not prepare audio. Check the local FFmpeg installation."
        ) from exc
    finally:
        _render_slot.release()
