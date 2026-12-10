"""Tests use a temp database. They never read or write drive E:."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_DATABASE_ROOT", str(tmp_path))
    from app.main import app
    from app.state import workspace

    workspace.notice = ""
    workspace.background_jobs = {"questions": None, "hallucinations": None}
    workspace.focus_message_id = None
    with TestClient(app) as test_client:
        workspace.startup()
        workspace.notice = ""
        workspace.background_jobs = {"questions": None, "hallucinations": None}
        workspace.focus_message_id = None
        yield test_client
        thread = workspace._export_thread
        if thread is not None:
            thread.join(timeout=15)
