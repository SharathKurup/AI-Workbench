from __future__ import annotations

from functools import wraps
from pathlib import Path
from threading import RLock
from typing import List, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timezone

from file_handler import FileHandler
from titles import is_greeting


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _locked(method):
    """Run one session operation at a time.

    Most of them read a file, change it and write it back. A title or a rename can
    arrive while a reply is being saved, and one of the changes would be lost.
    """
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class SessionNotFoundError(FileNotFoundError):
    pass


class SessionManager:
    def __init__(self, base_path: Path | str = "workspace/sessions"):
        self._lock = RLock()
        self.base = Path(base_path)
        self.base.mkdir(parents=True, exist_ok=True)
        self.metadata_path = self.base / "metadata.json"
        self.fh = FileHandler()

        # ensure metadata exists
        if not self.metadata_path.exists():
            self.fh.write_json(self.metadata_path, [])

    def _session_path(self, session_id: str) -> Path:
        """Return the file path for a session. Every file access goes through here.

        The ID comes from the client, so it must be a UUID in the exact form
        create_session() produces. Otherwise an ID such as "../artifacts" would
        point to a file outside the sessions folder.
        """
        try:
            valid = str(UUID(session_id)) == session_id
        except (ValueError, TypeError, AttributeError):
            valid = False
        if not valid:
            raise SessionNotFoundError("Invalid session ID")
        return self.base / f"{session_id}.json"

    def _make_serializable(self, obj):
        # Primitive types
        if obj is None or isinstance(obj, (str, int, float, bool)):
            return obj
        # Containers
        if isinstance(obj, dict):
            return {str(k): self._make_serializable(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self._make_serializable(v) for v in obj]
        # Objects with to_dict or dict
        if hasattr(obj, "to_dict") and callable(getattr(obj, "to_dict")):
            try:
                return self._make_serializable(obj.to_dict())
            except Exception:
                pass
        if hasattr(obj, "dict") and callable(getattr(obj, "dict")):
            try:
                return self._make_serializable(obj.dict())
            except Exception:
                pass
        # Fallback: try vars()
        try:
            return {k: self._make_serializable(v) for k, v in vars(obj).items()}
        except Exception:
            return str(obj)

    def _read_metadata(self) -> List[Dict[str, Any]]:
        if not self.metadata_path.exists():
            return []
        return self.fh.read_json(self.metadata_path)

    def _write_metadata(self, data: List[Dict[str, Any]]):
        self.fh.write_json(self.metadata_path, data)

    def _upsert_metadata(self, session_id: str, title: str, updated_at: str):
        """Add or update metadata entry for a session.

        Centralized metadata mutation helper to avoid duplication.
        """
        meta = self._read_metadata()
        for entry in meta:
            if entry.get("session_id") == session_id:
                entry["title"] = title or entry.get("title", "")
                entry["updated_at"] = updated_at or _now_iso()
                break
        else:
            meta.append({"session_id": session_id, "title": title, "updated_at": updated_at})
        self._write_metadata(meta)

    @_locked
    def create_session(self, system_instruction: str) -> str:
        session_id = str(uuid4())
        # Use a friendly default title for new chats. Later we may auto-rename
        # based on the first user message to provide more descriptive titles.
        title = "New Chat"
        now = _now_iso()
        session = {
            "session_id": session_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
            "messages": [
                {"role": "system", "content": system_instruction}
            ]
        }

        self.fh.write_json(self._session_path(session_id), session)

        # update metadata via helper to reduce duplication
        self._upsert_metadata(session_id, title, now)

        return session_id

    @_locked
    def load_session(self, session_id: str) -> Dict[str, Any]:
        path = self._session_path(session_id)
        if not path.exists():
            raise SessionNotFoundError(f"Session not found: {session_id}")
        return self.fh.read_json(path)

    @_locked
    def append_message(self, session_id: str, role: str, content: str, tts: str | None = None, stats: dict | None = None,
                       routes: list | None = None):
        session = self.load_session(session_id)
        # Accept optional tts-aware content; callers should provide plain display
        # strings for `content`. If a dict or non-string shows up, validate
        # and attempt a safe migration.
        if not isinstance(content, (str, int, float, bool)):
            # If caller passed a message object by mistake, try to extract a
            # string representation for display. Do not store nested dicts in
            # the `content` field.
            try:
                serial_content = self._make_serializable(content)
                # If it is a dict with 'content' key, prefer that value
                if isinstance(serial_content, dict) and 'content' in serial_content:
                    serial_content = serial_content.get('content')
                else:
                    serial_content = str(serial_content)
            except Exception:
                serial_content = str(content)
        else:
            serial_content = content
        # If this is the first user message and the session has the default
        # title, derive a more useful title from the user's message.
        if role == "user":
            current_title = session.get("title", "")
            if current_title in ("New Chat", "New Session", "", None):
                derived = self._derive_title_from_message(content)
                # Avoid trivial titles like 'Hi' or empty results
                if derived and len(derived) > 2 and not is_greeting(str(content)):
                    session["title"] = derived
                    session["title_by"] = "message"  # may be replaced by a better one

        msg = {"role": role, "content": serial_content}
        if tts:
            msg["tts"] = tts
        if stats:
            msg["stats"] = stats
        if routes:
            msg["routes"] = routes  # for the map; never sent to the model
        session.setdefault("messages", []).append(msg)
        session["updated_at"] = _now_iso()
        self.save_session(session)

    @_locked
    def get_llm_messages(self, session_id: str) -> List[Dict[str, Any]]:
        """Return a cleaned list of messages suitable for sending to an LLM.

        Ensures each message is a dict with `role` and string `content` only.
        """
        from response_parser import parse_model_response
        from spoken import without_speech_rules

        session = self.load_session(session_id)
        messages = session.get("messages", [])
        llm_msgs: List[Dict[str, Any]] = []
        migrated = False
        for m in messages:
            role = m.get("role", "assistant")
            content = m.get("content")
            # Reject nested content objects as invalid session data
            if isinstance(content, dict):
                raise ValueError(f"Nested message content object detected for role={role}: {content}")
            # Migration: if assistant content is a legacy string containing TTS tags
            if role == "assistant" and isinstance(content, str):
                if "tts" not in m and "<tts>" in content and "</tts>" in content:
                    parsed = parse_model_response(content)
                    # Only migrate if parsing actually yielded a tts piece
                    if parsed.tts:
                        m["content"] = parsed.display
                        m["tts"] = parsed.tts
                        migrated = True
                        content = m["content"]
            if content is None:
                raise ValueError(f"Message content must be a string. Got None for role={role}")
            if not isinstance(content, str):
                # coerce to string but log upstream callers should fix this
                content = str(content)
            if role == "system":
                content = without_speech_rules(content)
            llm_msgs.append({"role": role, "content": content})
        # Persist migration changes back to session file
        if migrated:
            session["updated_at"] = _now_iso()
            self.save_session(session)

        return llm_msgs

    def _derive_title_from_message(self, message: str) -> str:
        """Create a concise title from the first user message.

        Strategy:
        - Take the first non-empty line
        - Trim and truncate to 60 characters
        - Strip trailing punctuation
        """
        if not message:
            return "New Chat"
        first_line = str(message).strip().split("\n", 1)[0].strip()
        if not first_line:
            return "New Chat"
        # strip common trailing punctuation
        stripped = first_line.strip(" \t\n\r\f\v-:;,.!?")
        title = stripped[:60]
        return title or "New Chat"

    @_locked
    def save_session(self, session: Dict[str, Any]):
        session_id = session.get("session_id")
        if not session_id:
            raise ValueError("Session must have a session_id")
        serial = self._make_serializable(session)
        self.fh.write_json(self._session_path(session_id), serial)
        # update metadata via single helper
        self._upsert_metadata(session_id, session.get("title", ""), session.get("updated_at", _now_iso()))

    @_locked
    def list_sessions(self) -> List[Dict[str, Any]]:
        # Return sessions sorted by most recently updated first
        metadata = self._read_metadata()
        return sorted(metadata, key=lambda x: x.get("updated_at", ""), reverse=True)

    @_locked
    def rename_session(self, session_id: str, title: str):
        """Set the title the user chose. It is never replaced automatically."""
        self._set_title(session_id, title, "user")

    @_locked
    def question_for_title(self, session_id: str) -> str | None:
        """Return the message to make a title from, or None if none is needed."""
        session = self.load_session(session_id)
        if session.get("title_by") != "message":
            return None
        return next(
            (m["content"] for m in session["messages"]
             if m.get("role") == "user" and not is_greeting(str(m["content"]))),
            None,
        )

    @_locked
    def set_written_title(self, session_id: str, title: str | None) -> bool:
        """Save the small model's title, unless the user renamed the chat meanwhile.

        None means it wrote nothing usable: keep the title and do not ask again.
        """
        session = self.load_session(session_id)
        if session.get("title_by") != "message":
            return False
        self._set_title(session_id, title or session["title"], "model")
        return title is not None

    def _set_title(self, session_id: str, title: str, title_by: str):
        # updated_at stays the same, so the chat keeps its place in the sidebar.
        session = self.load_session(session_id)
        session["title"] = title
        session["title_by"] = title_by
        self.save_session(session)

    def session_exists(self, session_id: str) -> bool:
        """Return True if the session file exists on disk."""
        return self._session_path(session_id).exists()

    @_locked
    def delete_session(self, session_id: str) -> bool:
        # delete file
        deleted = self.fh.delete(self._session_path(session_id))
        # remove metadata entry
        meta = self._read_metadata()
        new_meta = [m for m in meta if m.get("session_id") != session_id]
        listed = len(new_meta) != len(meta)
        if listed:
            self._write_metadata(new_meta)
        # A leftover list entry without a file still counts as deleted.
        return deleted or listed

    def get_or_create_session(self, session_id: str, system_instruction: str) -> Dict[str, Any]:
        # Prefer explicit operations: callers should call `load_session()` or `create_session()`.
        # Do not silently create a session under a different id — this avoids confusion.
        try:
            return self.load_session(session_id)
        except SessionNotFoundError:
            raise SessionNotFoundError(
                f"Session not found: {session_id}. Call create_session() to create a new session."
            )

    # TODO: Session size management (e.g. MAX_MESSAGES trimming) to avoid
    # extremely large session files in the future.
