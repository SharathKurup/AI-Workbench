from __future__ import annotations

from pathlib import Path
from typing import List, Union
import json
import tempfile


class FileHandler:
    """Centralized file handling utilities used across the app.

    Methods accept either a `Path` or a path-like string and perform basic
    safe filesystem operations (create parents, use UTF-8 encoding).
    """

    def write(self, path: Union[Path, str], content: str) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        # atomic write: write to a temp file in the same directory then replace
        with tempfile.NamedTemporaryFile("w", delete=False, dir=str(p.parent), encoding="utf-8") as tf:
            tf.write(content)
            tmp_path = Path(tf.name)
        try:
            tmp_path.replace(p)
        except Exception:
            # Attempt to remove the temporary file if replace failed
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except Exception:
                pass
            raise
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

    def write_json(self, path: Union[Path, str], data) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, indent=2)
        # atomic write
        with tempfile.NamedTemporaryFile("w", delete=False, dir=str(p.parent), encoding="utf-8") as tf:
            tf.write(text)
            tmp_path = Path(tf.name)
        try:
            tmp_path.replace(p)
        except Exception:
            # cleanup temporary file on failure
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except Exception:
                pass
            raise
        return p

    def read_json(self, path: Union[Path, str]):
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            # Provide a clearer error including the file path for debugging
            raise ValueError(f"Invalid JSON in {p.as_posix()}: {e}") from e

    def delete(self, path: Union[Path, str]) -> bool:
        p = Path(path)
        if not p.exists():
            return False
        p.unlink()
        return True

    def exists(self, path: Union[Path, str]) -> bool:
        return Path(path).exists()

    def list_files(self, path: Union[Path, str], recursive: bool = False) -> List[Path]:
        p = Path(path)
        if not p.exists() or not p.is_dir():
            return []
        if recursive:
            return [f for f in p.rglob("*") if f.is_file()]
        return [child for child in p.iterdir() if child.is_file()]
