from __future__ import annotations

from pathlib import Path
from typing import List, Union


class FileHandler:
    """Centralized file handling utilities used across the app.

    Methods accept either a `Path` or a path-like string and perform basic
    safe filesystem operations (create parents, use UTF-8 encoding).
    """

    def write(self, path: Union[Path, str], content: str) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def read(self, path: Union[Path, str]) -> str:
        p = Path(path)
        return p.read_text(encoding="utf-8")

    def append(self, path: Union[Path, str], content: str) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(content)
        return p

    def exists(self, path: Union[Path, str]) -> bool:
        return Path(path).exists()

    def list_files(self, path: Union[Path, str]) -> List[Path]:
        p = Path(path)
        if not p.exists() or not p.is_dir():
            return []
        return [child for child in p.iterdir() if child.is_file()]
