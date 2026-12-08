import unittest

from app.claim_guard import apply_claim_guard


class ClaimGuardTests(unittest.TestCase):
    def test_strips_uncited_figures_quotes_and_citations(self):
        text = (
            'Analysis: the CEO said "demand doubled this quarter" and revenue grew 12% '
            "(Source: Invented Desk)."
        )
        result = apply_claim_guard(text, "", "markdown")

        self.assertNotIn("12%", result.text)
        self.assertNotIn("demand doubled this quarter", result.text)
        self.assertNotIn("Invented Desk", result.text)
        self.assertIn("[uncited figure removed]", result.text)
        self.assertIn("[uncited quotation removed]", result.text)
        self.assertIn("Analysis:", result.text)
        self.assertEqual(len(result.removed_figures), 1)
        self.assertEqual(len(result.removed_quotations), 1)
        self.assertEqual(len(result.removed_citations), 1)

    def test_keeps_figures_and_quotes_present_in_source_material(self):
        source = 'Reuters reported revenue grew 12% and quoted "demand doubled this quarter".'
        text = 'Reported: revenue grew 12% and the line "demand doubled this quarter" held (Source: Reuters).'
        result = apply_claim_guard(text, source, "markdown")

        self.assertIn("12%", result.text)
        self.assertIn("demand doubled this quarter", result.text)
        self.assertIn("Reuters", result.text)
        self.assertEqual(result.removed_figures, [])
        self.assertEqual(result.removed_quotations, [])
        self.assertEqual(result.removed_citations, [])

    def test_time_horizons_are_not_treated_as_figures(self):
        text = "Analysis: the relevant window is 1-3 years and 3-7 years."
        result = apply_claim_guard(text, "", "markdown")
        self.assertIn("1-3 years", result.text)
        self.assertIn("3-7 years", result.text)
        self.assertEqual(result.removed_figures, [])

    def test_html_cleanup_preserves_structure_and_omits_removed_tokens(self):
        html = "<html><body><h2>Executive Summary</h2><p>Analysis: grew 12%.</p></body></html>"
        result = apply_claim_guard(html, "", "html")
        self.assertIn("<h2>Executive Summary</h2>", result.text)
        self.assertNotIn("12%", result.text)
        self.assertIn('data-evidence-note="true"', result.text)
        self.assertIn("Analysis:", result.text)

    def test_banner_is_not_duplicated(self):
        once = apply_claim_guard("Analysis: grew $4 billion.", "", "markdown")
        twice = apply_claim_guard(once.text, "", "markdown")
        self.assertEqual(twice.text.count("**Evidence note.**"), 1)
        self.assertNotIn("$4 billion", twice.text)


if __name__ == "__main__":
    unittest.main()
