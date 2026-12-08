"""Selective ingestion of delimited text and Excel workbooks to Parquet."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import polars as pl


def sanitize_headers(headers: list[Any]) -> list[str]:
    names: list[str] = []
    counts: dict[str, int] = {}
    for index, value in enumerate(headers):
        base = str(value if value is not None else "").replace("\ufeff", "").strip() or f"Column_{index + 1}"
        counts[base] = counts.get(base, 0) + 1
        names.append(base if counts[base] == 1 else f"{base}_{counts[base]}")
    return names


def detect_delimiter(path: Path, encoding: str = "utf8") -> str:
    with path.open("r", encoding=encoding, errors="replace", newline="") as stream:
        sample = stream.read(128 * 1024)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;|\t").delimiter
    except csv.Error:
        return ","


def convert_to_parquet(source: str | Path, target: str | Path, selected_cols: list[str], delimiter: str = "auto", file_type: str | None = None) -> dict[str, Any]:
    source, target = Path(source), Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    suffix = (file_type or source.suffix).lower()
    if suffix in {".csv", ".txt", "csv", "txt"}:
        sep = detect_delimiter(source) if delimiter in {"auto", ""} else ("\t" if delimiter in {"\\t", "tab"} else delimiter)
        lazy = pl.scan_csv(source, separator=sep, has_header=True, infer_schema_length=10000,
                           encoding="utf8-lossy", truncate_ragged_lines=True,
                           with_column_names=sanitize_headers)
        available = lazy.collect_schema().names()
        missing = [c for c in selected_cols if c not in available]
        if missing:
            raise ValueError(f"Kolom tidak ditemukan: {', '.join(missing)}")
        lazy.select(selected_cols).sink_parquet(target, compression="zstd")
    elif suffix in {".xlsx", ".xls", "xlsx", "xls"}:
        frame = pl.read_excel(source, engine="calamine", sheet_id=1, infer_schema_length=10000)
        frame.columns = sanitize_headers(frame.columns)
        missing = [column for column in selected_cols if column not in frame.columns]
        if missing:
            raise ValueError(f"Kolom tidak ditemukan: {', '.join(missing)}")
        frame.select(selected_cols).write_parquet(target, compression="zstd")
    else:
        raise ValueError("Format berkas harus CSV, TXT, XLS, atau XLSX")
    return {"path": str(target), "columns": selected_cols, "rows": pl.scan_parquet(target).select(pl.len()).collect().item()}
