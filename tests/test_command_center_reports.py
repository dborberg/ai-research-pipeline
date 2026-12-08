import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.command_center.generation import generate_sector_report_package
from app.command_center.history import list_saved_reports


REPO_ROOT = Path(__file__).resolve().parents[1]


class SavedReportHistoryTests(unittest.TestCase):
    def test_pairs_reports_with_prompts_and_repaired_copies(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            report = directory / "report_healthcare_frontier_possibilities_20260102_153045.html"
            prompt = directory / "prompt_healthcare_frontier_possibilities_20260102_153045.md"
            repaired = directory / "report_healthcare_frontier_possibilities_20260102_153045_repaired.html"
            report.write_text("<html><body><p>Analysis: stored report</p></body></html>", encoding="utf-8")
            prompt.write_text("# Prompt Package\n", encoding="utf-8")
            repaired.write_text("<html><body><p>Analysis: repaired</p></body></html>", encoding="utf-8")

            saved = list_saved_reports(directory)

        self.assertEqual(len(saved), 2)
        self.assertTrue(all(item.prompt_path == prompt for item in saved))
        self.assertTrue(any(item.repaired for item in saved))
        self.assertTrue(all(item.report_mode == "frontier possibilities" for item in saved))
        self.assertTrue(all(item.subject == "healthcare" for item in saved))


class SectorReportPackageTests(unittest.TestCase):
    def test_generation_saves_a_report_with_uncited_figures_removed(self):
        def fake_fallback(**kwargs):
            return (
                'Analysis: revenue grew 12% (Source: Invented Desk) after the CEO said '
                '"demand doubled this quarter".'
            )

        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch("app.command_center.generation.generate_with_fallback", side_effect=fake_fallback), patch(
                "app.command_center.generation.get_openai_client",
                return_value=object(),
            ), patch("app.command_center.generation.STREAMLIT_OUTPUT_DIR", directory):
                result = generate_sector_report_package(
                    api_key="test-key",
                    sector_key="healthcare",
                    industry_focus_key="balanced",
                    report_mode="investment_implications",
                    audience="financial advisors and investment professionals",
                    time_horizon="1-3 years and 3-7 years",
                    style_notes="",
                    theme="",
                    user_special_instructions="",
                    model="gpt-test",
                    output_format="markdown",
                )

            report_text = Path(result["report_path"]).read_text(encoding="utf-8")
            meta = json.loads(Path(result["report_path"]).with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertTrue(Path(result["prompt_path"]).exists())

        self.assertNotIn("12%", report_text)
        self.assertNotIn("Invented Desk", report_text)
        self.assertNotIn("demand doubled this quarter", report_text)
        self.assertIn("Evidence note.", report_text)
        self.assertIn("Analysis:", report_text)
        self.assertEqual(meta["kind"], "sector")
        self.assertEqual(len(meta["validation"]["removed_figures"]), 1)
        self.assertIn("12%", meta["validation"]["removed_figures"][0])


class LaunchScriptTests(unittest.TestCase):
    def test_start_and_stop_scripts_keep_the_mac_entrypoints(self):
        launch = (REPO_ROOT / "launch_ai_signal_center.command").read_text(encoding="utf-8")
        stop = (REPO_ROOT / "stop_ai_signal_center.command").read_text(encoding="utf-8")
        self.assertIn('APP_PORT="8510"', launch)
        self.assertIn("/_stcore/health", launch)
        self.assertIn('PID_FILE="$LOG_DIR/streamlit_app.pid"', launch)
        self.assertIn("venv/bin/python", launch)
        self.assertIn("streamlit_app.py", launch)
        self.assertIn('APP_PORT="8510"', stop)
        self.assertIn("streamlit_app.pid", stop)
        self.assertIn("kill -9", stop)
        self.assertNotIn("OPENAI_API_KEY=", launch)


if __name__ == "__main__":
    unittest.main()
