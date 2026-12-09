"""GET and POST /api/ai-database. Other methods return the Vite text 405."""

from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.database import DatabaseError, database_root, write_ai_database
from app.state import workspace

router = APIRouter()


@router.api_route(
    "/api/ai-database",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def ai_database(request: Request):
    if request.method == "GET":
        root = database_root()
        return JSONResponse({"ok": bool(root), "root": root})
    if request.method != "POST":
        return Response(content="Method not allowed", status_code=405, media_type="text/plain")
    raw = (await request.body()).decode("utf-8")
    try:
        snapshot = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
    if not isinstance(snapshot, dict):
        return JSONResponse({"ok": False, "error": "write failed"}, status_code=500)
    try:
        with workspace.lock:
            result = write_ai_database(snapshot)
            workspace.replace_from_snapshot(snapshot)
    except DatabaseError as exc:
        status = 409 if exc.code == "NO_DISK_E" else 500
        return JSONResponse({"ok": False, "error": str(exc) or "write failed"}, status_code=status)
    except Exception as exc:  # noqa: BLE001 — same contract as the Vite middleware
        return JSONResponse({"ok": False, "error": str(exc) or "write failed"}, status_code=500)
    return JSONResponse({"ok": True, "root": result["root"], "chats": result["chats"], "updatedAt": result["updatedAt"]})
