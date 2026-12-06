import unittest

from src.taxonomy import CATEGORIES, map_official_risk


class TaxonomyTests(unittest.TestCase):
    def test_microbiological_mapping(self):
        self.assertEqual(
            map_official_risk(
                "listeria monocytogenes (agent responsable de la listériose)"
            ),
            ["contamination_microbiologique"],
        )

    def test_multiple_risk_mapping(self):
        result = map_official_risk("blessures|incendie")
        self.assertIn("risque_physique", result)
        self.assertIn("incendie_electrique_brulure", result)

    def test_empty_risk_is_unclassified(self):
        self.assertEqual(map_official_risk(""), [])

    def test_validated_keyword_mappings(self):
        self.assertIn(
            "contaminant_chimique",
            map_official_risk("intoxication"),
        )
        self.assertIn(
            "etouffement_asphyxie",
            map_official_risk("strangulation"),
        )
        self.assertIn(
            "contamination_microbiologique",
            map_official_risk("vibrio vulnificus"),
        )
        self.assertIn(
            "defaut_fabrication",
            map_official_risk("modifications organoleptiques"),
        )

    def test_biological_contaminant_is_not_chimical(self):
        result = map_official_risk("autres contaminants biologiques")
        self.assertIn("contamination_microbiologique", result)
        self.assertNotIn("contaminant_chimique", result)

    def test_taxonomy_has_ten_categories(self):
        self.assertEqual(len(CATEGORIES), 10)


if __name__ == "__main__":
    unittest.main()
