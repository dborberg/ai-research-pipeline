import unittest

from scripts.render_prompt import build_cross_sector_prompt_components, build_prompt_components
from scripts.validate_prompt_package import EVIDENCE_RULE_MARKER, collect_validation_errors


class PromptEvidenceRuleTests(unittest.TestCase):
    def test_sector_packages_keep_the_evidence_rule_and_validate(self):
        for report_mode in ("investment_implications", "frontier_possibilities"):
            components = build_prompt_components(
                sector="healthcare",
                audience="financial advisors and investment professionals",
                time_horizon="1-3 years and 3-7 years",
                style_notes="Write in crisp institutional prose",
                special_instructions="Ensure all four healthcare analytical pillars receive real attention.",
                report_mode=report_mode,
                industry_focus="balanced",
            )
            self.assertIn(EVIDENCE_RULE_MARKER, components["system_prompt"])
            self.assertIn(EVIDENCE_RULE_MARKER, components["prompt_package"])
            self.assertEqual(collect_validation_errors(components["prompt_package"], "healthcare"), [])

    def test_cross_sector_package_includes_the_evidence_rule_without_a_gics_adapter(self):
        components = build_cross_sector_prompt_components(
            broad_theme="Space Economy",
            optional_subtheme="Low-earth-orbit satellite networks",
            ai_lens="Gen AI as Important Accelerator",
            report_mode="Combined",
            time_horizon="Full stack",
            audience="Financial advisors",
            small_cap_lens="Include small-cap relevance where appropriate.",
            source_material="Theme notes",
        )
        self.assertIn(EVIDENCE_RULE_MARKER, components["system_prompt"])
        self.assertIn("## Report Scope\n\nAll Sectors / Cross-Sector Theme", components["prompt_package"])
        self.assertNotIn("## Sector Adapter", components["prompt_package"])


if __name__ == "__main__":
    unittest.main()
