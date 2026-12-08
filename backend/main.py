from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from database import create_job, delete_template, get_job, list_jobs, list_templates, save_template, update_job
from engine.exporter import create_package
from engine.matcher import preview, reconcile
from engine.parser import convert_to_parquet

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "workspace"
UPLOADS = WORKSPACE / "uploads"
TEMP = WORKSPACE / "temp_parquet"
OUTPUTS = WORKSPACE / "outputs"
for folder in (UPLOADS, TEMP, OUTPUTS): folder.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Reccon Local", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


class TemplatePayload(BaseModel):
    name: str
    config: dict[str, Any]


def _run_job(job_id: str, config: dict[str, Any], internal_file: Path, external_file: Path) -> None:
    job_dir = OUTPUTS / job_id
    in_parquet, ex_parquet = TEMP / f"{job_id}_internal.parquet", TEMP / f"{job_id}_external.parquet"
    try:
        update_job(job_id, "processing")
        i_info = convert_to_parquet(internal_file, in_parquet, config["internal_columns"], config.get("internal_delimiter", "auto"))
        e_info = convert_to_parquet(external_file, ex_parquet, config["external_columns"], config.get("external_delimiter", "auto"))
        stats = reconcile(str(in_parquet), str(ex_parquet), job_dir,
                          config["internal_columns"], config["external_columns"], config["joins"], TEMP / job_id,
                          config.get("join_operator", "AND"))
        stats["total_internal"] = i_info["rows"]; stats["total_external"] = e_info["rows"]
        stats["match_rate"] = round(stats["total_matched"] / stats["total_internal"] * 100, 2) if stats["total_internal"] else 0
        update_job(job_id, "completed", stats=stats, output_path=str(job_dir))
    except Exception as exc:
        update_job(job_id, "failed", error=str(exc))
        shutil.rmtree(job_dir, ignore_errors=True)
    finally:
        for path in (internal_file, external_file, in_parquet, ex_parquet):
            try: path.unlink(missing_ok=True)
            except OSError: pass
        shutil.rmtree(TEMP / job_id, ignore_errors=True)
        shutil.rmtree(UPLOADS / job_id, ignore_errors=True)


async def _save_upload(upload: UploadFile, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as target:
        while chunk := await upload.read(8 * 1024 * 1024):
            target.write(chunk)
    await upload.close()


@app.get("/api/health")
def health(): return {"status": "ok"}


@app.get("/api/jobs")
def jobs(): return list_jobs()


@app.post("/api/jobs", status_code=202)
async def start_job(background: BackgroundTasks, internal_file: UploadFile = File(...), external_file: UploadFile = File(...), config: str = Form(...)):
    try: settings = json.loads(config)
    except json.JSONDecodeError as exc: raise HTTPException(400, f"Konfigurasi JSON tidak valid: {exc}")
    for field in ("internal_columns", "external_columns", "joins"):
        if not isinstance(settings.get(field), list): raise HTTPException(400, f"Konfigurasi {field} wajib berupa daftar")
    join_operator = settings.get("join_operator", "AND")
    if not isinstance(join_operator, str) or join_operator not in {"AND", "OR"}: raise HTTPException(400, "Logika JOIN harus AND atau OR")
    settings["join_operator"] = join_operator
    for rule in settings["joins"]:
        if not all(rule.get(k) for k in ("internal", "external")): raise HTTPException(400, "Pasangan JOIN tidak lengkap")
    job_id = uuid.uuid4().hex
    settings["internal_file_name"] = Path(internal_file.filename or "internal.csv").name
    settings["external_file_name"] = Path(external_file.filename or "external.csv").name
    job_upload = UPLOADS / job_id
    job_upload.mkdir(parents=True, exist_ok=True)
    i_path = job_upload / Path(internal_file.filename or "internal.csv").name
    e_path = job_upload / Path(external_file.filename or "external.csv").name
    try:
        await _save_upload(internal_file, i_path); await _save_upload(external_file, e_path)
        create_job(job_id, settings)
        background.add_task(_run_job, job_id, settings, i_path, e_path)
    except Exception:
        shutil.rmtree(job_upload, ignore_errors=True)
        raise
    return {"id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    result = get_job(job_id)
    if not result: raise HTTPException(404, "Job tidak ditemukan")
    return result


@app.get("/api/jobs/{job_id}/preview")
def job_preview(job_id: str, category: str = "unmatched_internal", page: int = 1, limit: int = 50, search: str = ""):
    result = get_job(job_id)
    if not result: raise HTTPException(404, "Job tidak ditemukan")
    if result["status"] != "completed": raise HTTPException(409, "Job belum selesai")
    category_files = {"matched": "matched.parquet", "unmatched_internal": "unmatched_internal.parquet", "unmatched_external": "unmatched_external.parquet"}
    if category not in category_files: raise HTTPException(400, "Kategori preview tidak valid")
    if page < 1 or limit < 1 or limit > 500: raise HTTPException(400, "Pagination tidak valid (limit maksimum 500)")
    path = Path(result["output_path"]) / category_files[category]
    if not path.exists(): raise HTTPException(404, "Hasil belum tersedia")
    try: return preview(path, page, limit, search)
    except Exception as exc: raise HTTPException(500, str(exc))


@app.get("/api/jobs/{job_id}/download")
def download(job_id: str, xlsx: bool = True):
    result = get_job(job_id)
    if not result: raise HTTPException(404, "Job tidak ditemukan")
    if result["status"] != "completed": raise HTTPException(409, "Job belum selesai")
    archive = create_package(result["output_path"], result["stats"], include_xlsx=xlsx)
    return FileResponse(archive, filename=f"rekonsiliasi_{job_id}.zip", media_type="application/zip")


@app.get("/api/templates")
def templates(): return list_templates()


@app.post("/api/templates")
def put_template(payload: TemplatePayload):
    if not payload.name.strip(): raise HTTPException(400, "Nama template wajib diisi")
    return save_template(payload.name.strip(), payload.config)


@app.delete("/api/templates/{name}")
def remove_template(name: str):
    if not delete_template(name): raise HTTPException(404, "Template tidak ditemukan")
    return {"deleted": True}


DIST = ROOT / "frontend" / "dist"
if DIST.exists(): app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
