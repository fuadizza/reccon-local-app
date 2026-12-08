"""DuckDB based reconciliation, aggregate metrics, and paginated previews."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import duckdb


def connect(workspace: Path) -> duckdb.DuckDBPyConnection:
    spill = workspace / "temp_parquet" / "spill"
    spill.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(config={"memory_limit": "4GB", "temp_directory": str(spill.resolve())})
    con.execute("SET preserve_insertion_order=false")
    return con


def _ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _literal(value: str | Path) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _key(expr: str, mode: str) -> str:
    if mode == "numeric":
        return f"TRY_CAST({expr} AS DECIMAL(18,2))"
    value = f"TRIM(UPPER(CAST({expr} AS VARCHAR)))"
    return f"""CASE WHEN LEFT({value}, 1) = '"' AND RIGHT({value}, 1) = '"' THEN TRIM(SUBSTRING({value}, 2, LENGTH({value}) - 2)) ELSE {value} END"""


def reconcile(internal_path: str, external_path: str, output_dir: str | Path,
              internal_cols: list[str], external_cols: list[str], joins: list[dict[str, str]],
              workspace: Path, join_operator: str = "AND") -> dict[str, Any]:
    if not joins:
        raise ValueError("Tambahkan setidaknya satu pasangan kolom JOIN")
    if join_operator not in {"AND", "OR"}:
        raise ValueError("Logika JOIN harus AND atau OR")
    out = Path(output_dir); out.mkdir(parents=True, exist_ok=True)
    con = connect(workspace)
    try:
        con.execute(f"CREATE VIEW i AS SELECT * FROM read_parquet({_literal(internal_path)})")
        con.execute(f"CREATE VIEW e AS SELECT * FROM read_parquet({_literal(external_path)})")
        conds = []
        for rule in joins:
            left, right = _ident(rule["internal"]), _ident(rule["external"])
            mode = rule.get("mode", "exact")
            conds.append(f"{_key('i.' + left, mode)} = {_key('e.' + right, mode)}")
        condition = f" {join_operator} ".join(conds)
        iout = [f"i.{_ident(c)} AS {_ident('Internal_' + c)}" for c in internal_cols]
        eout = [f"e.{_ident(c)} AS {_ident('External_' + c)}" for c in external_cols]
        selection = ", ".join(iout + eout) or "1 AS _empty"
        # Match membership is based on join keys; duplicate rows remain visible in matched output.
        con.execute(f"COPY (SELECT {selection} FROM i INNER JOIN e ON {condition}) TO {_literal(out / 'matched.parquet')} (FORMAT PARQUET, COMPRESSION ZSTD)")
        con.execute(f"COPY (SELECT {', '.join('i.' + _ident(c) for c in internal_cols) or '1 AS _empty'} FROM i ANTI JOIN e ON {condition}) TO {_literal(out / 'unmatched_internal.parquet')} (FORMAT PARQUET, COMPRESSION ZSTD)")
        con.execute(f"COPY (SELECT {', '.join('e.' + _ident(c) for c in external_cols) or '1 AS _empty'} FROM e ANTI JOIN i ON {condition}) TO {_literal(out / 'unmatched_external.parquet')} (FORMAT PARQUET, COMPRESSION ZSTD)")
        n_i = con.execute("SELECT count(*) FROM i").fetchone()[0]
        n_e = con.execute("SELECT count(*) FROM e").fetchone()[0]
        n_m = con.execute(f"SELECT count(*) FROM i SEMI JOIN e ON {condition}").fetchone()[0]
        n_ui = con.execute("SELECT count(*) FROM read_parquet(?)", [str(out / "unmatched_internal.parquet")]).fetchone()[0]
        n_ue = con.execute("SELECT count(*) FROM read_parquet(?)", [str(out / "unmatched_external.parquet")]).fetchone()[0]
        key_group_i = ",".join(_key("i." + _ident(j["internal"]), j.get("mode", "exact")) for j in joins)
        key_group_e = ",".join(_key("e." + _ident(j["external"]), j.get("mode", "exact")) for j in joins)
        duplicates = con.execute(f"SELECT (SELECT count(*) FROM (SELECT 1 FROM i GROUP BY {key_group_i} HAVING count(*)>1)) + (SELECT count(*) FROM (SELECT 1 FROM e GROUP BY {key_group_e} HAVING count(*)>1))").fetchone()[0]
        return {"total_internal": n_i, "total_external": n_e, "total_matched": n_m,
                "match_rate": round((n_m / n_i * 100) if n_i else 0, 2),
                "unmatched_internal": n_ui, "unmatched_external": n_ue,
                "duplicate_key_groups": duplicates}
    finally:
        con.close()


def preview(parquet_path: str | Path, page: int, limit: int, search: str = "") -> dict[str, Any]:
    path = str(Path(parquet_path).resolve())
    con = duckdb.connect()
    try:
        con.execute(f"CREATE VIEW data AS SELECT * FROM read_parquet({_literal(path)})")
        columns = [r[0] for r in con.execute("DESCRIBE data").fetchall()]
        where = ""
        params: list[Any] = []
        if search:
            where = " WHERE " + " OR ".join(f"CAST({_ident(c)} AS VARCHAR) ILIKE ?" for c in columns)
            params = [f"%{search}%"] * len(columns)
        total = con.execute(f"SELECT count(*) FROM data{where}", params).fetchone()[0]
        rows = con.execute(f"SELECT * FROM data{where} LIMIT ? OFFSET ?", [*params, limit, (page - 1) * limit]).fetchdf().to_dict(orient="records")
        return {"columns": columns, "rows": rows, "page": page, "limit": limit, "total": total}
    finally:
        con.close()
