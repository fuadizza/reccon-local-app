"""Create ZIP export packages with streamed CSV and split XLSX workbooks."""
from __future__ import annotations
import csv
from pathlib import Path
import zipfile
import duckdb
import xlsxwriter

MAX_SHEET_ROWS = 1_000_000


def _export_csv(parquet: Path, destination: Path) -> None:
    con = duckdb.connect()
    try:
        output = str(destination.resolve()).replace("'", "''")
        con.execute(f"COPY (SELECT * FROM read_parquet(?)) TO '{output}' (FORMAT CSV, HEADER TRUE, DELIMITER ',')", [str(parquet)])
    finally:
        con.close()


def _export_xlsx(parquets: dict[str, Path], destination: Path, stats: dict) -> None:
    book = xlsxwriter.Workbook(str(destination), {"constant_memory": True})
    sheet = book.add_worksheet("Summary")
    for row, (key, value) in enumerate(stats.items()):
        sheet.write(row, 0, key); sheet.write(row, 1, value)
    con = duckdb.connect()
    try:
        for label, parquet in parquets.items():
            part = 1
            cursor = con.execute("SELECT * FROM read_parquet(?)", [str(parquet)])
            headers = [d[0] for d in cursor.description]
            row_in_sheet = MAX_SHEET_ROWS
            ws = None
            while True:
                batch = cursor.fetchmany(10_000)
                if not batch: break
                for row in batch:
                    if row_in_sheet >= MAX_SHEET_ROWS:
                        ws = book.add_worksheet(f"{label[:20]}_{part}")
                        part += 1
                        for col, name in enumerate(headers): ws.write(0, col, name)
                        row_in_sheet = 0
                    for col, val in enumerate(row):
                        try:
                            ws.write(row_in_sheet + 1, col, val)
                        except TypeError:
                            ws.write(row_in_sheet + 1, col, "" if val is None else str(val))
                    row_in_sheet += 1
    finally:
        con.close(); book.close()


def create_package(job_dir: str | Path, stats: dict, include_xlsx: bool = True) -> Path:
    root = Path(job_dir)
    files = {"Matched": root / "matched.parquet", "Unmatched_Internal": root / "unmatched_internal.parquet", "Unmatched_External": root / "unmatched_external.parquet"}
    zip_path = root / "reconciliation-results.zip"
    stage = root / "exports"; stage.mkdir(exist_ok=True)
    for stale in stage.iterdir():
        if stale.is_file(): stale.unlink()
    for name, path in files.items(): _export_csv(path, stage / f"{name}.csv")
    if include_xlsx: _export_xlsx(files, stage / "Summary_Analisa.xlsx", stats)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        for path in stage.iterdir(): archive.write(path, path.name)
    return zip_path
