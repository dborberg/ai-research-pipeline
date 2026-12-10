import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.claim_guard import apply_claim_guard
from app.command_center.constants import DEFAULT_TIME_HORIZON, FRONTIER_DEFAULT_TIME_HORIZON
from app.command_center.generation import generate_sector_report_package
from app.command_center.history import list_saved_reports, saved_report_metadata_line, write_report_metadata
from app.command_center.jobs import JobStore, enqueue_sector_report
from app.command_center.job_worker import run_job
from scripts.frontier_mode import (
    default_time_horizon_for_mode,
    normalize_frontier_ambition,
    rewrite_frontier_sector_adapter,
)
from scripts.render_prompt import SECTORS_DIR, build_prompt_components
from scripts.validate_prompt_package import EVIDENCE_RULE_MARKER, collect_validation_errors


_BRAKE_PREFIXES = (
    "Do not overstate",
    "Do not treat",
    "Do not assume",
    "Do not present",
    "Do not frame",
    "Do not ignore",
)

_FRONTIER_REPORT = """# Generative AI and What May Become Possible in Healthcare

## Executive Summary
The 10+ year end state is a care system where agentic tools prepare the work and clinicians approve it.

## The Big Shift
Work moves from episodic visits to a continuous care layer.

## End State: What the Sector Could Look Like
Seed signal (extrapolated from first principles): no supplied source states a current deployment. A 10+ year end state could have agentic home-care systems preparing visits for clinician approval.

## Near-Term Possibilities: From Assistance to New Workflows
Near-term bridge: documentation support that frees the visit for the patient.

## Medium-Term Possibilities: New Capabilities That Do Not Exist at Scale Today
Medium-term bridge: diagnostic simulation before a visit.

## Frontier Scenario: A Day in the Life
A clinician starts the day with a prepared plan and approves the parts that need judgment.

## Risks and Gating Factors
The sections above are scenarios, not reported facts. Liability remains a gating factor. Uncited savings of 40% are not a fact.

## Bottom Line
Watch for reimbursement of ambient home monitoring.
"""


def _components(report_mode: str, ambition: str = "", time_horizon: str | None = None, sector: str = "healthcare"):
    if time_horizon is None:
        time_horizon = default_time_horizon_for_mode(report_mode)
    return build_prompt_components(
        sector=sector,
        audience="financial advisors and investment professionals",
        time_horizon=time_horizon,
        style_notes="",
        special_instructions="",
        report_mode=report_mode,
        industry_focus="balanced",
        ambition=ambition,
    )


class FrontierLauncherTests(unittest.TestCase):
    def test_frontier_mode_shows_ambition_and_the_end_state_horizon(self):
        import subprocess
        import sys

        repo = Path(__file__).resolve().parents[1]
        script = """
import os
from pathlib import Path
os.environ["XAI_API_KEY"] = ""
os.environ["AI_SIGNAL_DISABLE_GCP_SECRETS"] = "1"
os.environ["AI_SIGNAL_DISABLE_AUTOREFRESH"] = "1"
os.environ["DB_URL"] = "sqlite:////tmp/frontier_launcher_ui.db"
repo = Path(%r)
state_path = repo / "data" / "streamlit_ui_state.json"
previous = state_path.read_text(encoding="utf-8") if state_path.exists() else None
try:
    if state_path.exists():
        state_path.unlink()
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file(str(repo / "streamlit_app.py"), default_timeout=60)
    app.run()
    if app.exception:
        raise SystemExit("startup: " + " | ".join(str(item.value) for item in app.exception))
    app.radio[0].set_value("Sector Report Launcher").run()
    if app.exception:
        raise SystemExit("sector: " + " | ".join(str(item.value) for item in app.exception))

    def widget(items, label):
        for item in items:
            if item.label == label:
                return item
        raise SystemExit("missing widget " + label)

    def find(items, label):
        for item in items:
            if item.label == label:
                return item
        return None

    if widget(app.selectbox, "Select report type").value != "investment_implications":
        raise SystemExit("expected investable mode")
    if widget(app.text_input, "Time Horizon").value != %r:
        raise SystemExit("investable horizon changed: " + widget(app.text_input, "Time Horizon").value)
    if find(app.selectbox, "Ambition") is not None:
        raise SystemExit("ambition shown on investable mode")

    widget(app.selectbox, "Select report type").set_value("frontier_possibilities").run()
    if app.exception:
        raise SystemExit("frontier: " + " | ".join(str(item.value) for item in app.exception))
    if widget(app.selectbox, "Ambition").value != "Bold":
        raise SystemExit("ambition default was " + str(widget(app.selectbox, "Ambition").value))
    if widget(app.text_input, "Time Horizon").value != %r:
        raise SystemExit("frontier horizon was " + widget(app.text_input, "Time Horizon").value)

    widget(app.selectbox, "Select report type").set_value("investment_implications").run()
    if find(app.selectbox, "Ambition") is not None:
        raise SystemExit("ambition remained after switching back")
    if widget(app.text_input, "Time Horizon").value != %r:
        raise SystemExit("horizon did not return to the investable default")
    print("FRONTIER_UI_OK")
finally:
    if previous is None:
        state_path.unlink(missing_ok=True)
    else:
        state_path.write_text(previous, encoding="utf-8")
""" % (str(repo), DEFAULT_TIME_HORIZON, FRONTIER_DEFAULT_TIME_HORIZON, DEFAULT_TIME_HORIZON)
        completed = subprocess.run(
            [sys.executable, "-c", script],
            cwd=repo,
            text=True,
            capture_output=True,
            timeout=90,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + "\n" + completed.stderr)
        self.assertIn("FRONTIER_UI_OK", completed.stdout)


class FrontierHorizonTests(unittest.TestCase):
    def test_horizon_defaults_add_the_end_state_only_for_frontier_mode(self):
        self.assertEqual(default_time_horizon_for_mode("frontier_possibilities"), FRONTIER_DEFAULT_TIME_HORIZON)
        self.assertEqual(default_time_horizon_for_mode("Frontier Possibilities"), FRONTIER_DEFAULT_TIME_HORIZON)
        self.assertIn("10+ year end state", FRONTIER_DEFAULT_TIME_HORIZON)
        self.assertEqual(default_time_horizon_for_mode("investment_implications"), DEFAULT_TIME_HORIZON)
        self.assertEqual(DEFAULT_TIME_HORIZON, "1-3 years and 3-7 years")
        self.assertNotIn("10+", DEFAULT_TIME_HORIZON)

    def test_rendered_frontier_prompt_uses_the_end_state_horizon(self):
        components = _components("frontier_possibilities")
        self.assertIn(FRONTIER_DEFAULT_TIME_HORIZON, components["user_prompt"])
        self.assertIn("End State: What the Sector Could Look Like", components["user_prompt"])
        self.assertIn("10+ year", components["system_prompt"])


class FrontierAmbitionPromptTests(unittest.TestCase):
    def test_each_ambition_level_changes_posture_and_bold_is_the_default(self):
        expected = {
            "Grounded": "comparable space",
            "Bold": "is the centerpiece",
            "Moonshot": "dominate the report",
        }
        for level, needle in expected.items():
            components = _components("frontier_possibilities", ambition=level)
            self.assertIn(f"Ambition posture: {level}", components["user_prompt"])
            self.assertIn(needle, components["user_prompt"])
            self.assertIn(f"Ambition: {level}", components["prompt_package"])
            self.assertEqual(components["ambition"], level)

        defaulted = _components("frontier_possibilities")
        self.assertIn("Ambition posture: Bold", defaulted["user_prompt"])
        self.assertEqual(normalize_frontier_ambition("  moonshot "), "Moonshot")
        with self.assertRaises(ValueError):
            _components("frontier_possibilities", ambition="YOLO")

    def test_frontier_prompt_requires_seed_signals_and_drops_per_idea_hedging(self):
        components = _components("frontier_possibilities", ambition="Bold")
        user_prompt = components["user_prompt"]
        self.assertIn("Seed signal (Reported):", user_prompt)
        self.assertIn("extrapolated from first principles", user_prompt)
        self.assertIn("What has to be true", user_prompt)
        self.assertIn("Signposts to watch", user_prompt)
        self.assertIn("Risks and Gating Factors", user_prompt)
        self.assertNotIn("What could limit it", user_prompt)
        self.assertNotIn("What could go wrong", user_prompt)
        self.assertNotIn("Why it may not happen", user_prompt)
        self.assertNotIn('Begin each analytical section with "Analysis:"', components["system_prompt"])
        self.assertIn("Do not prefix sections or paragraphs with `Analysis:`.", user_prompt)
        self.assertNotIn("Label scenario and interpretive prose", user_prompt)
        self.assertIn(EVIDENCE_RULE_MARKER, components["system_prompt"])
        self.assertEqual(collect_validation_errors(components["prompt_package"], "healthcare"), [])

    def test_investable_mode_keeps_its_prompt_and_ignores_ambition(self):
        components = _components("investment_implications", ambition="Moonshot")
        raw_adapter = (SECTORS_DIR / "healthcare.md").read_text(encoding="utf-8").strip()
        self.assertEqual(components["sector_adapter"].strip(), raw_adapter)
        self.assertEqual(components["ambition"], "")
        self.assertNotIn("Ambition posture:", components["prompt_package"])
        self.assertNotIn("Frontier-mode reading of this adapter", components["prompt_package"])
        self.assertIn('Begin each analytical section with "Analysis:"', components["system_prompt"])
        self.assertIn("Do not treat in-home robotics and physical AI as imminent", components["sector_adapter"])
        self.assertIn(DEFAULT_TIME_HORIZON, components["user_prompt"])


class FrontierAdapterBrakeTests(unittest.TestCase):
    def test_healthcare_brakes_become_factual_boundaries_without_suppressing_the_end_state(self):
        original = (SECTORS_DIR / "healthcare.md").read_text(encoding="utf-8")
        rewritten = rewrite_frontier_sector_adapter(original)
        self.assertIn("Do not let the report become mostly about documentation and administrative automation.", rewritten)
        self.assertIn("Frontier-mode reading of this adapter", rewritten)
        self.assertIn("## Risks and Gating Factors for the Frontier Report", rewritten)
        self.assertNotIn("Do not overstate AI's ability to compress drug-development timelines", rewritten)
        self.assertNotIn("Do not treat in-home robotics and physical AI as imminent", rewritten)
        self.assertNotIn("foreseeable horizon", rewritten)
        self.assertNotIn("not a near-term certainty", rewritten)
        self.assertIn("10+ year end state may still explore", rewritten)
        self.assertIn("drug-development timelines", rewritten)
        self.assertIn("biology, trial execution, and regulatory bottlenecks", rewritten)
        self.assertNotIn("that that", rewritten)
        self.assertNotIn("aI's", rewritten)
        self.assertIn(original, (SECTORS_DIR / "healthcare.md").read_text(encoding="utf-8"))

    def test_every_sector_adapter_loses_ambition_brakes_only_in_the_frontier_rewrite(self):
        sector_files = sorted(SECTORS_DIR.glob("*.md"))
        self.assertGreaterEqual(len(sector_files), 10)
        for path in sector_files:
            original = path.read_text(encoding="utf-8")
            rewritten = rewrite_frontier_sector_adapter(original)
            for prefix in _BRAKE_PREFIXES:
                self.assertNotIn(prefix, rewritten, path.name)
            self.assertIn("10+ year end state may still explore", rewritten, path.name)
            self.assertIn("Risks and Gating Factors for the Frontier Report", rewritten, path.name)
            if path.name == "healthcare.md":
                continue
            investable = _components("investment_implications", sector=path.stem, time_horizon=DEFAULT_TIME_HORIZON)
            self.assertEqual(investable["sector_adapter"].strip(), original.strip(), path.name)
            self.assertNotIn("Frontier-mode reading of this adapter", investable["sector_adapter"])


class FrontierClaimGuardTests(unittest.TestCase):
    def test_closing_note_keeps_scenario_prose_and_strips_uncited_figures(self):
        text = (
            "End State: What the Sector Could Look Like\n\n"
            "Seed signal (Reported): a hospital launched a documentation pilot (Source: Invented Desk). "
            "From that seed, a 10+ year end state could have agentic home-care systems preparing visits "
            "for clinician approval. What has to be true: liability rules allow bounded delegation. "
            "Signposts to watch: reimbursement for ambient home monitoring. "
            'Uncited savings of 40% and a quote that "demand doubled this quarter" do not belong here.'
        )
        result = apply_claim_guard(text, "", "markdown", evidence_note="closing")

        self.assertIn("agentic home-care systems preparing visits", result.text)
        self.assertIn("10+ year end state", result.text)
        self.assertIn("What has to be true", result.text)
        self.assertIn("Signposts to watch", result.text)
        self.assertIn("Seed signal (Reported):", result.text)
        self.assertNotIn("40%", result.text)
        self.assertNotIn("Invented Desk", result.text)
        self.assertNotIn("demand doubled this quarter", result.text)
        self.assertIn("[uncited figure removed]", result.text)
        self.assertIn("[uncited quotation removed]", result.text)
        self.assertGreater(result.text.find("**Evidence note.**"), result.text.find("agentic home-care"))
        self.assertFalse(result.text.startswith("> **Evidence note.**"))
        self.assertNotIn("Analysis:", result.text.split("**Evidence note.**", 1)[0])
        self.assertEqual(result.removed_figures, ["40%"])

        kept = apply_claim_guard(
            "Seed signal (Reported): revenue grew 12% (Source: Reuters).",
            'Reuters reported revenue grew 12%.',
            "markdown",
            evidence_note="closing",
        )
        self.assertIn("12%", kept.text)
        self.assertIn("Reuters", kept.text)
        self.assertEqual(kept.removed_figures, [])

    def test_investable_note_still_leads_the_report(self):
        result = apply_claim_guard("Analysis: grew 12%.", "", "markdown")
        self.assertTrue(result.text.startswith("> **Evidence note.**"))
        self.assertIn("Analysis:", result.text)
        self.assertNotIn("12%", result.text)


class FrontierMetadataTests(unittest.TestCase):
    def test_generation_saves_ambition_and_preserves_scenario_prose(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch(
                "app.command_center.generation.generate_with_fallback",
                return_value=_FRONTIER_REPORT,
            ), patch(
                "app.command_center.generation.get_xai_client",
                return_value=object(),
            ), patch("app.command_center.generation.STREAMLIT_OUTPUT_DIR", directory):
                result = generate_sector_report_package(
                    api_key="test-key",
                    sector_key="healthcare",
                    industry_focus_key="balanced",
                    report_mode="frontier_possibilities",
                    audience="financial advisors and investment professionals",
                    time_horizon=FRONTIER_DEFAULT_TIME_HORIZON,
                    style_notes="",
                    theme="",
                    user_special_instructions="",
                    model="grok-test",
                    output_format="markdown",
                    ambition="Moonshot",
                )
            report_text = Path(result["report_path"]).read_text(encoding="utf-8")
            meta = json.loads(Path(result["report_path"]).with_suffix(".meta.json").read_text(encoding="utf-8"))
            saved = list_saved_reports(directory)

        self.assertIn("agentic home-care systems", report_text)
        self.assertNotIn("40%", report_text)
        self.assertGreater(report_text.find("**Evidence note.**"), report_text.find("agentic home-care"))
        self.assertFalse(report_text.lstrip().startswith("> **Evidence note.**"))
        self.assertEqual(meta["ambition"], "Moonshot")
        self.assertEqual(meta["time_horizon"], FRONTIER_DEFAULT_TIME_HORIZON)
        self.assertEqual(saved[0].ambition, "Moonshot")
        self.assertIn("Moonshot", saved[0].label)
        self.assertEqual(
            saved_report_metadata_line(saved[0]),
            f"Ambition: Moonshot · Time horizon: {FRONTIER_DEFAULT_TIME_HORIZON}",
        )
        self.assertIn("Ambition: Moonshot", result["prompt_package"])
        self.assertNotIn("Do not overstate", result["prompt_package"])

    def test_job_parameters_keep_ambition_and_the_worker_passes_it_through(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = JobStore(root / "jobs.sqlite")
            queued = enqueue_sector_report(
                {
                    "sector_key": "healthcare",
                    "industry_focus_key": "balanced",
                    "report_mode": "frontier_possibilities",
                    "audience": "financial advisors and investment professionals",
                    "time_horizon": FRONTIER_DEFAULT_TIME_HORIZON,
                    "style_notes": "",
                    "theme": "",
                    "user_special_instructions": "",
                    "model": "grok-test",
                    "output_format": "markdown",
                    "send_email": False,
                    "ambition": "Grounded",
                },
                store=store,
                start_worker=False,
            )
            self.assertEqual(queued.parameters["ambition"], "Grounded")

            with patch(
                "app.command_center.generation.generate_sector_report_package",
                return_value={
                    "report_path": root / "report.md",
                    "prompt_path": root / "prompt.md",
                    "report": "scenario",
                },
            ) as generate:
                finished = run_job(store, queued.id, pid_dir=root / "workers")

        self.assertEqual(finished.status, "done")
        self.assertEqual(generate.call_args.kwargs["ambition"], "Grounded")
        self.assertEqual(generate.call_args.kwargs["time_horizon"], FRONTIER_DEFAULT_TIME_HORIZON)

    def test_saved_report_metadata_omits_ambition_for_investable_reports(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            report = directory / "report_healthcare_investment_implications_20260102_153045.md"
            report.write_text("Analysis: stored report\n", encoding="utf-8")
            write_report_metadata(
                report,
                prompt_path=directory / "prompt_healthcare_investment_implications_20260102_153045.md",
                kind="sector",
                subject="healthcare",
                report_mode="investment_implications",
                output_format="markdown",
                model="grok-test",
                validation={},
            )
            meta = json.loads(report.with_suffix(".meta.json").read_text(encoding="utf-8"))
            saved = list_saved_reports(directory)

        self.assertNotIn("ambition", meta)
        self.assertNotIn("time_horizon", meta)
        self.assertEqual(saved[0].ambition, "")
        self.assertEqual(saved_report_metadata_line(saved[0]), "")


if __name__ == "__main__":
    unittest.main()
