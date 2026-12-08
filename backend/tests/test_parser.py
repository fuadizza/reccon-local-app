from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import polars as pl
import xlsxwriter

from engine.parser import convert_to_parquet


class ConvertToParquetTests(unittest.TestCase):
    def test_excel_headers_are_trimmed_before_selecting_columns(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.xlsx"
            target = Path(directory) / "output.parquet"

            workbook = xlsxwriter.Workbook(str(source))
            worksheet = workbook.add_worksheet()
            worksheet.write_row(0, 0, ["EVENT DATE ", "MSISDN A "])
            worksheet.write_row(1, 0, ["2026-01-01", "123"])
            workbook.close()

            result = convert_to_parquet(source, target, ["EVENT DATE", "MSISDN A"])
            frame = pl.read_parquet(target)

            self.assertEqual(result["columns"], ["EVENT DATE", "MSISDN A"])
            self.assertEqual(frame.columns, ["EVENT DATE", "MSISDN A"])
            self.assertEqual(frame.height, 1)


if __name__ == "__main__":
    unittest.main()
