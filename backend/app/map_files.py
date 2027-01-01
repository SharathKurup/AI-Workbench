"""Serves the offline map to the browser.

The map is one large file. The browser asks for small parts of it (HTTP range
requests), so no separate map server is needed.
"""
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

from constants import config

router = APIRouter(prefix="/map")

MAP_FILE = Path(config.MAP_FILE)
FONTS = MAP_FILE.parent / "fonts"


@router.get("/tiles")
def map_tiles():
    if not MAP_FILE.is_file():
        raise HTTPException(status_code=404, detail="There is no map file yet. See docs/map-view.md.")
    return FileResponse(MAP_FILE, media_type="application/octet-stream")


@router.get("/fonts/{font}/{characters}.pbf")
def map_font(font: str, characters: str):
    """Return the letters in a range such as "0-255"."""
    if font not in ("regular", "medium") or not re.fullmatch(r"\d{1,5}-\d{1,5}", characters):
        raise HTTPException(status_code=404, detail="Font not found")
    path = FONTS / font / f"{characters}.pbf"
    if not path.is_file():
        # Without an answer the map would leave out the other names in that area too.
        return Response(content=b"", media_type="application/x-protobuf")
    return FileResponse(path, media_type="application/x-protobuf")
