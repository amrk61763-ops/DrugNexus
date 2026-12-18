import unittest

from app.orion_evidence import safe_public_source_url


class SafePublicSourceUrlTests(unittest.TestCase):
    def test_accepts_https_url(self):
        self.assertEqual(
            safe_public_source_url("https://example.org/article"),
            "https://example.org/article",
        )

    def test_rejects_javascript_and_falls_back_to_doi(self):
        self.assertEqual(
            safe_public_source_url("javascript:alert(1)", "10.1000/test"),
            "https://doi.org/10.1000/test",
        )

    def test_rejects_credentials_in_url(self):
        self.assertEqual(
            safe_public_source_url("https://user:pass@example.org/article", pmid="12345"),
            "https://pubmed.ncbi.nlm.nih.gov/12345/",
        )

    def test_pmc_fallback(self):
        self.assertEqual(
            safe_public_source_url(None, pmcid="PMC123456"),
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC123456/",
        )

    def test_no_unsafe_fallback(self):
        self.assertIsNone(safe_public_source_url("file:///etc/passwd"))


if __name__ == "__main__":
    unittest.main()
