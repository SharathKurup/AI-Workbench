from uuid import uuid4

_sessions: dict[str, list] = {}

def create_session(system_instruction: str) -> str:
    session_id = str(uuid4())
    _sessions[session_id] = [{"role": "system", "content": system_instruction}]
    return session_id

def get_session(session_id: str) -> list | None:
    return _sessions.get(session_id)

def get_or_create_session(session_id: str, system_instruction: str) -> list:
    if session_id not in _sessions:
        _sessions[session_id] = [{"role": "system", "content": system_instruction}]
    return _sessions[session_id]

def delete_session(session_id: str):
    _sessions.pop(session_id, None)

def list_sessions() -> list[str]:
    return list(_sessions.keys())