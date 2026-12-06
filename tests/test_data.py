import tempfile
import unittest
from pathlib import Path

from src.data import build_quality_report, load_rappelconso_csv


class DataPreparationTests(unittest.TestCase):
    def test_loader_normalizes_bom_and_semicolon(self):
        csv_text = (
            "\ufeffnumero_fiche;date_publication;motif_rappel;"
            "risques_encourus;rappel_guid;id\n"
            "TEST-1;2026-01-10T12:00:00+01:00;presence de listeria;"
            "listeria monocytogenes;guid-1;1\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_text(csv_text, encoding="utf-8")
            rows, fields = load_rappelconso_csv(path)

        self.assertEqual(len(rows), 1)
        self.assertIn("numero_fiche", fields)
        self.assertEqual(rows[0]["numero_fiche"], "TEST-1")

    def test_quality_report_detects_empty_motif_and_duplicate_id(self):
        rows = [
            {
                "date_publication": "2026-01-10T12:00:00+01:00",
                "motif_rappel": "",
                "risques_encourus": "blessures",
                "rappel_guid": "guid-1",
                "id": "1",
            },
            {
                "date_publication": "2026-01-11T12:00:00+01:00",
                "motif_rappel": "presence de verre",
                "risques_encourus": "inertes|blessures",
                "rappel_guid": "guid-2",
                "id": "1",
            },
        ]
        report = build_quality_report(rows)

        self.assertEqual(report["missing_required_fields"]["motif_rappel"], 1)
        self.assertEqual(report["duplicate_id_rows"], 1)
        self.assertEqual(report["multiple_risk_rows"], 1)


if __name__ == "__main__":
    unittest.main()
