"""Secure File I/O tool for AI Workbench.

This module provides a secure, pathlib-based file creation utility that:
- Restricts operations to a `workspace/` root.
- Allows only a small set of folders.
- Prevents path traversal.
- Supports a few extensions and optional HTML/Markdown templates.

Developer notes on template rules:
- Templates always produce .html output regardless of the filename extension passed.
- For .html: valid templates are 'dashboard', 'report', 'notes'.
- For plain files with no template, the extension must be in ALLOWED_EXTENSIONS.
- To save XML, CSV, or other formats without a template, use .txt as the extension.

Valid folders: sessions, exports, notes, dashboards, prompts, uploads, temp
Valid extensions (no template): .txt, .md, .html, .json
Template output: always .html
"""

from __future__ import annotations

from pathlib import Path
from re import search, DOTALL, IGNORECASE
from typing import Optional, Dict, Any
from datetime import datetime, UTC
from log_config import writelog
from .tools import Tool

WORKSPACE_ROOT = Path("workspace")

ALLOWED_FOLDERS = {
    "sessions",
    "exports",
    "notes",
    "dashboards",
    "prompts",
    "uploads",
    "temp",
}

ALLOWED_EXTENSIONS = {".txt", ".md", ".html", ".json",".xml"}


def _normalize_folder(folder: str) -> str:
    """
    Normalize common LLM mistakes.

    Examples:
        workspace/dashboards -> dashboards
        workspace\\dashboards -> dashboards
        /workspace/dashboards -> dashboards
        dashboards -> dashboards
    """
    if not folder:
        return ""

    folder = str(folder).strip()
    folder = folder.replace("\\", "/")

    while folder.startswith("/"):
        folder = folder[1:]

    if folder.startswith("workspace/"):
        folder = folder[len("workspace/"):]

    return folder


def _ensure_workspace() -> Path:
    """Ensure the workspace root exists and return its resolved Path."""
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
    resolved = WORKSPACE_ROOT.resolve()
    writelog(f"Workspace root resolved to: {resolved.as_posix()}", "info")
    return resolved


def _validate_folder(folder: str) -> None:
    """Raise ValueError if folder is not allowed."""
    if ("/" in folder) or ("\\" in folder):
        raise ValueError(
            "Folder argument must be a single allowed folder name (no slashes). "
            "Did you mean 'workspace/<folder>'? The workspace root is 'workspace'."
        )
    if folder not in ALLOWED_FOLDERS:
        raise ValueError(f"Folder '{folder}' is not allowed. Allowed folders: {sorted(ALLOWED_FOLDERS)}")


def _ensure_extension(filename: str) -> str:
    """Ensure filename has an extension; default to .txt when missing."""
    p = Path(filename)
    if p.suffix == "":
        return filename + ".txt"
    return filename


def _validate_extension(filename: str) -> None:
    """Raise ValueError if file extension is not supported."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Extension '{ext}' is not supported. Supported: {sorted(ALLOWED_EXTENSIONS)}")


def _resolve_filename(filename: str, template: Optional[str]) -> str:
    """Resolve the final filename based on whether a template is being used.

    If a template is requested, the output is always .html regardless of what
    extension the model passed. This avoids template/extension mismatch errors
    and removes the need to handle templates per file format.

    If no template, the extension is validated against ALLOWED_EXTENSIONS.
    """
    filename = _ensure_extension(filename)

    if template:
        stem = Path(filename).stem
        original_ext = Path(filename).suffix.lower()
        if original_ext != ".html":
            filename = stem + ".html"
            writelog(
                f"_resolve_filename: template '{template}' requested with '{original_ext}' file, "
                f"auto-corrected to '{filename}'",
                "warning"
            )
    else:
        _validate_extension(filename)

    return filename


def _build_target_path(folder: str, filename: str) -> Path:
    """Construct and validate the final target path inside the workspace.

    Resolves the final path and ensures it is contained within the workspace
    root to prevent path traversal attacks.
    """
    workspace_root = _ensure_workspace()
    folder_path = workspace_root / folder
    folder_path.mkdir(parents=True, exist_ok=True)

    candidate = folder_path / filename
    resolved = candidate.resolve()
    try:
        resolved.relative_to(workspace_root)
    except Exception:
        raise ValueError("Resolved path is outside the workspace root. Path traversal detected.")

    writelog(f"Built target path: {resolved.as_posix()}", "info")
    return resolved


def render_html_template(template: str, body: str, title: Optional[str] = None) -> str:
    """Render a modern HTML layout wrapping `body`.

    `body` is expected to be inner HTML content only (no doctype, html, head, or body tags).
    If the model passes a full HTML document, the body content is extracted automatically.
    """
    # Guard: if the model passed a full HTML document, extract just the body content
    body_stripped = body.strip()
    if body_stripped.lower().startswith("<!doctype") or body_stripped.lower().startswith("<html"):
        match = search(r"<body[^>]*>(.*?)</body>", body_stripped, DOTALL | IGNORECASE)
        if match:
            body = match.group(1).strip()
            writelog("render_html_template: stripped full HTML document from body content", "warning")
        else:
            writelog("render_html_template: could not extract body from full HTML input, using as-is", "warning")

    title_text = title or "Report"
    css = (
        "body{font-family:Inter,Segoe UI,Helvetica,Arial,sans-serif;margin:0;background:#f5f7fb;color:#0f172a;}"
        ".wrap{max-width:960px;margin:32px auto;padding:16px;}"
        ".card{background:#fff;border-radius:12px;box-shadow:0 6px 18px rgba(15,23,42,0.08);padding:24px;}"
        "h1{font-size:1.5rem;margin:0 0 12px;color:#0b1220;}"
        "p{line-height:1.6;color:#334155;}"
        "@media (max-width:600px){.wrap{padding:12px}h1{font-size:1.25rem}}"
    )
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{title_text}</title>
  <style>{css}</style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>{title_text}</h1>
      <div class="content">
        {body}
      </div>
    </div>
  </div>
</body>
</html>
"""
    return html


def render_markdown_template(template: str, body: str, title: Optional[str] = None) -> str:
    """Render a markdown template variant for 'notes' and 'report'.

    The LLM should only provide the body; header and timestamp are added here.
    If the model includes a leading h1, it is stripped to avoid duplication.
    """
    # Guard: strip leading h1 if the model included one
    lines = body.strip().splitlines()
    if lines and lines[0].startswith("# "):
        body = "\n".join(lines[1:]).strip()
        writelog("render_markdown_template: stripped leading h1 from body content", "warning")

    title_text = title or ("Notes" if template == "notes" else "Report")
    ts = datetime.now(UTC).isoformat()
    md = f"# {title_text}\n\n*Generated: {ts}*\n\n{body}\n"
    return md


def file_io(folder: str, filename: str, content: str, *, template: Optional[str] = None) -> Dict[str, Any]:
    """Write content into a file under `workspace/<folder>/` securely.

    If a template is provided, the output is always saved as .html regardless
    of the filename extension passed. For plain files with no template, the
    extension must be in ALLOWED_EXTENSIONS.

    Returns a structured dict describing success or an error.
    """
    try:
        _validate_folder(folder)
        filename = _resolve_filename(filename, template)
        target = _build_target_path(folder, filename)

        body = content

        if template:
            if template not in {"dashboard", "report", "notes"}:
                raise ValueError(
                    f"Unknown template '{template}'. Valid options: dashboard, report, notes."
                )
            body = render_html_template(template, content, title=Path(filename).stem)

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        writelog(f"Wrote file to {target.as_posix()}", "info")

        return {
            "success": True,
            "filename": target.name,
            "folder": folder,
            "path": target.as_posix(),
        }
    except Exception as exc:
        writelog(f"File write failed | folder={folder} | filename={filename} | error={str(exc)}", "error")
        return {"success": False, "error": str(exc)}


async def file_io_execute(args: Dict[str, Any]) -> Dict[str, Any]:
    """Async-compatible wrapper used by the tool registry.

    Expected args: {folder, filename, content, template?}
    """
    folder = _normalize_folder(args.get("folder", ""))
    filename = args.get("filename")
    content = args.get("content", "")
    template = args.get("template")

    if not folder or not filename:
        return {"success": False, "error": "Missing required parameters 'folder' or 'filename'."}

    return file_io(folder, filename, content, template=template)


file_io_tool = Tool(
    name="file_io",
    description=(
        "Create and save files in the AI Workbench workspace. "
        "Folders: sessions, exports, notes, dashboards, prompts, uploads, temp. "
        "File types without template: .txt, .md, .html, .json. "
        "Templates (dashboard, report, notes) always produce .html output regardless of the filename extension. "
        "For any other format such as XML or CSV, save as .txt with no template."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "folder": {
                "type": "string",
                "description": "Allowed folder under workspace/. Do not include 'workspace/' prefix.",
            },
            "filename": {
                "type": "string",
                "description": (
                    "Name of the file to create. Extension optional, defaults to .txt. "
                    "When a template is used, the file is always saved as .html regardless of the extension provided."
                ),
            },
            "content": {
                "type": "string",
                "description": (
                    "Content to write. When using a template, provide only the inner body HTML "
                    "with no doctype, html, head, or body tags. "
                    "For plain files, provide the full content."
                ),
            },
            "template": {
                "type": ["string", "null"],
                "description": (
                    "Optional template: dashboard, report, or notes. "
                    "Always produces .html output. Omit for plain .txt, .md, or .json files."
                ),
            },
        },
        "required": ["folder", "filename"],
    },
    execute=file_io_execute,
    instruction=(
        "Report the file creation result to the user. "
        "If the call failed, check the error and retry with a corrected folder or filename."
    ),
    example=(
        'User: "Save an HTML dashboard for my tasks" '
        '-> <call:file_io folder="dashboards" filename="tasks.html" template="dashboard" '
        'content="<h2>Tasks</h2><ul><li>File Tool</li><li>Weather Tool</li></ul>"/>'
    ),
    format_output=lambda r: (
        f"File '{r['filename']}' created successfully in folder '{r['folder']}'. Path: {r['path']}"
        if isinstance(r, dict) and r.get("success")
        else (r if isinstance(r, str) else f"Error: {r.get('error')}")
    ),
)

# Developer reference: example requests and expected responses for documentation and tests.
EXAMPLES = {
    "create_html_dashboard": {
        "request": {"folder": "dashboards", "filename": "todo.html", "content": "<ul><li>Buy milk</li></ul>", "template": "dashboard"},
        "response": {"success": True, "filename": "todo.html", "folder": "dashboards", "path": "workspace/dashboards/todo.html"},
    },
    "create_md_notes": {
        "request": {"folder": "notes", "filename": "meeting_notes.md", "content": "## Action Items\n- Follow up with team", "template": "notes"},
        "response": {"success": True, "filename": "meeting_notes.md", "folder": "notes", "path": "workspace/notes/meeting_notes.md"},
    },
    "create_txt_no_template": {
        "request": {"folder": "exports", "filename": "data_export", "content": "col1,col2\nval1,val2"},
        "response": {"success": True, "filename": "data_export.txt", "folder": "exports", "path": "workspace/exports/data_export.txt"},
    },
    "reject_template_on_txt": {
        "request": {"folder": "exports", "filename": "report.txt", "content": "some content", "template": "report"},
        "response": {"success": False, "error": "Templates are not supported for '.txt' files. Use .html or .md, or omit the template parameter."},
    },
    "reject_traversal": {
        "request": {"folder": "notes", "filename": "../../.env", "content": "x"},
        "response": {"success": False, "error": "Resolved path is outside the workspace root. Path traversal detected."},
    },
}