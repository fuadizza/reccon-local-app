from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import polars as pl

from engine.exporter import _export_csv
from engine.matcher import preview, reconcile


class DuckDBParquetPathTests(unittest.TestCase):
    def _write_parquet(self, path: Path, data: dict[str, list[object]]) -> Path:
        pl.DataFrame(data).write_parquet(path)
        return path

    def test_reconcile_accepts_parquet_paths(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            internal = self._write_parquet(root / "internal.parquet", {"KEY": ["a", "b"], "AMOUNT": [10, 20]})
            external = self._write_parquet(root / "external.parquet", {"REF": ["a", "c"], "PAID": [10, 30]})

            stats = reconcile(
                str(internal),
                str(external),
                root / "output",
                ["AMOUNT"],
                ["PAID"],
                [{"internal": "KEY", "external": "REF"}],
                root / "workspace",
            )

            self.assertEqual(stats["total_matched"], 1)
            self.assertEqual(stats["unmatched_internal"], 1)
            self.assertEqual(stats["unmatched_external"], 1)

    def test_exact_join_ignores_only_wrapping_double_quotes(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            internal = self._write_parquet(root / "internal.parquet", {"KEY": ["A-1", 'A"2']})
            external = self._write_parquet(root / "external.parquet", {"REF": ['"a-1"', "A2"]})

            stats = reconcile(
                str(internal),
                str(external),
                root / "output",
                ["KEY"],
                ["REF"],
                [{"internal": "KEY", "external": "REF"}],
                root / "workspace",
            )

            self.assertEqual(stats["total_matched"], 1)

    def test_or_join_matches_when_either_pair_matches(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            internal = self._write_parquet(root / "internal.parquet", {"KEY_A": ["a", "b"], "KEY_B": ["x", "y"]})
            external = self._write_parquet(root / "external.parquet", {"REF_A": ["a", "c"], "REF_B": ["z", "y"]})
            joins = [
                {"internal": "KEY_A", "external": "REF_A"},
                {"internal": "KEY_B", "external": "REF_B"},
            ]

            and_stats = reconcile(
                str(internal), str(external), root / "and_output", ["KEY_A"], ["REF_A"],
                joins, root / "workspace",
            )
            or_stats = reconcile(
                str(internal), str(external), root / "or_output", ["KEY_A"], ["REF_A"],
                joins, root / "workspace", join_operator="OR",
            )

            self.assertEqual(and_stats["total_matched"], 0)
            self.assertEqual(or_stats["total_matched"], 2)

    def test_preview_accepts_parquet_path(self) -> None:
        with TemporaryDirectory() as directory:
            parquet = self._write_parquet(Path(directory) / "data.parquet", {"VALUE": [1, 2]})

            result = preview(parquet, page=1, limit=10)

            self.assertEqual(result["columns"], ["VALUE"])
            self.assertEqual(result["total"], 2)

    def test_csv_export_accepts_parquet_path(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            parquet = self._write_parquet(root / "data.parquet", {"VALUE": [1, 2]})
            destination = root / "export.csv"

            _export_csv(parquet, destination)

            self.assertEqual(destination.read_text(encoding="utf-8").splitlines(), ["VALUE", "1", "2"])


if __name__ == "__main__":
    unittest.main()
