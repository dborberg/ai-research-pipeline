import unittest

from lxml import html as lhtml

from scripts.generate_sector_report import (
    has_malformed_html_artifacts,
    normalize_html_output,
    repair_common_html_artifacts,
    strip_html_for_validation,
)


BROKEN_REPORT = """<html><body>
<ol>
<li style="margin:0"<h2 style<h2 style="color:#111">Reality Check</h2>
<p>Analysis: the shift continues.</p>
<ul><li>one</li>
<h2>Bottom Line</h2>
<p>done</p>
</ul>
</body></html>"""


class HtmlRepairTests(unittest.TestCase):
    def test_glued_style_and_heading_inside_list_are_repaired(self):
        self.assertTrue(has_malformed_html_artifacts(BROKEN_REPORT))
        repaired = repair_common_html_artifacts(BROKEN_REPORT)
        self.assertFalse(has_malformed_html_artifacts(repaired))
        self.assertNotIn("style<", repaired)
        self.assertIn("Reality Check", repaired)
        self.assertIn("Bottom Line", repaired)
        self.assertIn("font-family: Arial", repaired)
        self.assertEqual(repaired, repair_common_html_artifacts(repaired))

        root = lhtml.fromstring(repaired)
        for heading in root.xpath("//h2"):
            self.assertFalse(heading.xpath("ancestor::li"))
            self.assertFalse(heading.xpath("ancestor::ol") or heading.xpath("ancestor::ul"))

    def test_normalize_wraps_plain_text_without_leaving_it_malformed(self):
        normalized = normalize_html_output("Analysis: a complete thought.")
        self.assertIn("<html", normalized.lower())
        self.assertIn("a complete thought.", normalized)
        self.assertFalse(has_malformed_html_artifacts(normalized))

    def test_br_tags_do_not_glue_adjacent_words(self):
        stripped = strip_html_for_validation("<p>Bottom<br />Line</p>")
        self.assertIn("Bottom", stripped)
        self.assertIn("Line", stripped)
        self.assertNotIn("<br", stripped)


if __name__ == "__main__":
    unittest.main()
