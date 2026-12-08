# Reccon Local

A local-first financial reconciliation app. Files stay on the PC; FastAPI serves the built React interface and performs ingestion and reconciliation locally.

Multiple JOIN pairs can be combined with AND (all pairs must match) or OR (any pair may match). Existing configurations default to AND.

## Run on Windows

1. Install Python 3.11+ and Node.js 20+ (the first run needs package downloads).
2. Double-click `start_app.bat`.
3. Open `http://localhost:8000` if the browser does not open automatically.

The launcher creates `workspace/uploads`, `workspace/temp_parquet`, and `workspace/outputs`. SQLite templates and job history are stored under `workspace/reconciliation.sqlite3`. Completed Parquet results stay in `workspace/outputs/<job-id>` for preview and download; uploaded source files and input Parquet files are removed after processing.

For development, install `backend/requirements.txt`, run `uvicorn main:app --app-dir backend --reload` from this folder, and use `npm install && npm run dev` from `frontend`.
