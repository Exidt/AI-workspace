"""Runtime settings. The listen port is the uvicorn --port flag; PORT is the default."""

import os

HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "5173"))
FOLDER_NAME = "AI DATA BASE"
TRASH_TTL_MS = 30 * 24 * 60 * 60 * 1000
