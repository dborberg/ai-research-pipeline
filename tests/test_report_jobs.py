import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from app.command_center.history import list_saved_reports
from app.command_center.jobs import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_QUEUED,
    STATUS_RUNNING,
    STALE_JOB_ERROR,
    JobStore,
    enqueue_job,
    enqueue_sector_report,
    pid_alive,
    spawn_worker,
)
from app.command_center.job_worker import run_job
from app.command_center.notifications import notify


REPO_ROOT = Path(__file__).resolve().parents[1]
FAKE_REPORT = (
    'Analysis: revenue grew 12% (Source: Invented Desk) after the CEO said '
    '"demand doubled this quarter".'
)


def _sector_parameters(**overrides):
    parameters = {
        "sector_key": "healthcare",
        "industry_focus_key": "balanced",
        "report_mode": "investment_implications",
        "audience": "financial advisors and investment professionals",
        "time_horizon": "1-3 years and 3-7 years",
        "style_notes": "",
        "theme": "",
        "user_special_instructions": "",
        "model": "grok-test",
        "output_format": "markdown",
        "send_email": False,
    }
    parameters.update(overrides)
    return parameters


class JobStoreTests(unittest.TestCase):
    def test_job_parameters_persist_across_store_instances(self):
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "jobs.sqlite"
            store = JobStore(db_path)
            created = store.create(
                kind="sector",
                label="Healthcare · investment implications",
                parameters=_sector_parameters(),
            )
            reloaded = JobStore(db_path).get(created.id)

        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.status, STATUS_QUEUED)
        self.assertEqual(reloaded.label, "Healthcare · investment implications")
        self.assertEqual(reloaded.parameters["sector_key"], "healthcare")
        self.assertEqual(reloaded.parameters["send_email"], False)
        self.assertIsNotNone(reloaded.created_at)
        self.assertIsNone(reloaded.started_at)
        self.assertIsNone(reloaded.result_path)

    def test_stale_running_job_is_marked_failed_when_the_worker_is_gone(self):
        with TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp) / "jobs.sqlite")
            dead = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(0)"])
            dead_pid = dead.pid
            dead.wait(timeout=10)
            self.assertFalse(pid_alive(dead_pid))
            running = store.create(kind="sector", label="Stale run", parameters={"sector_key": "healthcare"})
            store.mark_running(running.id, dead_pid)
            queued = store.create(kind="sector", label="Still queued", parameters={"sector_key": "healthcare"})
            live = store.create(kind="sector", label="Live", parameters={"sector_key": "healthcare"})
            store.mark_running(live.id, os.getpid())
            done = store.create(kind="sector", label="Already done", parameters={"sector_key": "healthcare"})
            store.mark_running(done.id, dead_pid)
            store.mark_done(done.id, result_path="/tmp/report.md", prompt_path=None, email_error=None, result_detail=None)
            orphan = store.create(kind="weekly_replay", label="Spawn died", parameters={"week_ending": "2026-06-26"})
            store.set_worker_pid(orphan.id, dead_pid)

            failed_ids = store.recover_stale()

            self.assertIn(running.id, failed_ids)
            self.assertIn(orphan.id, failed_ids)
            self.assertEqual(store.get(running.id).status, STATUS_FAILED)
            self.assertEqual(store.get(running.id).error, STALE_JOB_ERROR)
            self.assertIsNotNone(store.get(running.id).finished_at)
            self.assertEqual(store.get(queued.id).status, STATUS_QUEUED)
            self.assertEqual(store.get(live.id).status, STATUS_RUNNING)
            self.assertEqual(store.get(done.id).status, STATUS_DONE)
            self.assertEqual(store.get(done.id).result_path, "/tmp/report.md")

    def test_running_job_without_a_pid_is_marked_failed(self):
        with TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp) / "jobs.sqlite")
            job = store.create(kind="sector", label="No pid", parameters={"sector_key": "healthcare"})
            store.mark_running(job.id, os.getpid())
            with store._connect() as conn:
                conn.execute("UPDATE jobs SET worker_pid = NULL WHERE id = ?", (job.id,))
            store.recover_stale()
            self.assertEqual(store.get(job.id).status, STATUS_FAILED)
            self.assertEqual(store.get(job.id).error, STALE_JOB_ERROR)


class WorkerLifecycleTests(unittest.TestCase):
    def test_worker_saves_a_validated_report_and_records_done(self):
        def fake_fallback(**kwargs):
            return FAKE_REPORT

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            output_dir = root / "streamlit"
            pid_dir = root / "workers"
            store = JobStore(root / "jobs.sqlite")
            with patch("app.command_center.jobs.spawn_worker", return_value=os.getpid()):
                queued = enqueue_sector_report(_sector_parameters(), store=store, pid_dir=pid_dir)
            self.assertEqual(queued.status, STATUS_QUEUED)
            self.assertEqual(queued.worker_pid, os.getpid())
            self.assertEqual(JobStore(store.db_path).get(queued.id).parameters["output_format"], "markdown")

            with patch("app.command_center.job_worker.resolve_api_key", return_value="test-key"), patch(
                "app.command_center.generation.generate_with_fallback",
                side_effect=fake_fallback,
            ), patch("app.command_center.generation.get_xai_client", return_value=object()), patch(
                "app.command_center.generation.STREAMLIT_OUTPUT_DIR",
                output_dir,
            ):
                finished = run_job(store, queued.id, pid_dir=pid_dir)
                again = run_job(store, queued.id, pid_dir=pid_dir)

            report_text = Path(finished.result_path).read_text(encoding="utf-8")
            meta = json.loads(Path(finished.result_path).with_suffix(".meta.json").read_text(encoding="utf-8"))
            saved = list_saved_reports(output_dir)
            self.assertTrue(Path(finished.prompt_path).exists())
            self.assertFalse((pid_dir / f"{finished.id}.pid").exists())
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0].report_path, Path(finished.result_path))

        self.assertEqual(finished.status, STATUS_DONE)
        self.assertEqual(again.status, STATUS_DONE)
        self.assertEqual(again.finished_at, finished.finished_at)
        self.assertIsNotNone(finished.started_at)
        self.assertNotIn("12%", report_text)
        self.assertNotIn("Invented Desk", report_text)
        self.assertNotIn("demand doubled this quarter", report_text)
        self.assertIn("Evidence note.", report_text)
        self.assertEqual(meta["kind"], "sector")
        self.assertEqual(len(meta["validation"]["removed_figures"]), 1)

    def test_email_failure_keeps_the_saved_report(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = JobStore(root / "jobs.sqlite")
            job = store.create(
                kind="sector",
                label="Healthcare · investment implications",
                parameters=_sector_parameters(output_format="html", send_email=True),
            )
            with patch("app.command_center.job_worker.resolve_api_key", return_value="test-key"), patch(
                "app.command_center.generation.generate_with_fallback",
                return_value=FAKE_REPORT,
            ), patch("app.command_center.generation.get_xai_client", return_value=object()), patch(
                "app.command_center.generation.STREAMLIT_OUTPUT_DIR",
                root / "streamlit",
            ), patch(
                "app.command_center.generation.email_sector_report",
                side_effect=RuntimeError("smtp down"),
            ):
                finished = run_job(store, job.id, pid_dir=root / "workers")
            self.assertTrue(Path(finished.result_path).exists())

        self.assertEqual(finished.status, STATUS_DONE)
        self.assertIn("smtp down", finished.email_error or "")

    def test_worker_failure_is_persisted(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = JobStore(root / "jobs.sqlite")
            job = store.create(kind="sector", label="Bad job", parameters={"sector_key": "healthcare"})
            finished = run_job(store, job.id, pid_dir=root / "workers")
        self.assertEqual(finished.status, STATUS_FAILED)
        self.assertIn("missing parameters", (finished.error or "").lower())
        self.assertIsNotNone(finished.finished_at)

    def test_weekly_replay_job_records_the_replay_root(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            replay_root = root / "replay"
            store = JobStore(root / "jobs.sqlite")
            job = store.create(
                kind="weekly_replay",
                label="Weekly replay 2026-06-26",
                parameters={"week_ending": "2026-06-26", "debug_weekly_scoring": False},
            )

            def fake_replay(week_ending, debug_weekly_scoring=False):
                self.assertEqual(week_ending.isoformat(), "2026-06-26")
                self.assertFalse(debug_weekly_scoring)
                return {
                    "replay_root": replay_root,
                    "daily_output_dir": replay_root / "daily",
                    "weekly_output_dir": replay_root / "weekly",
                    "wholesaler_path": replay_root / "weekly" / "wholesaler.txt",
                    "thematic_path": replay_root / "weekly" / "thematic.txt",
                    "source_context_path": replay_root / "source.txt",
                    "curated_event_context_path": replay_root / "events.txt",
                }

            import sys
            import types

            fake_module = types.ModuleType("scripts.replay_weekly_reports")
            fake_module.replay_weekly_reports = fake_replay
            previous = sys.modules.get("scripts.replay_weekly_reports")
            sys.modules["scripts.replay_weekly_reports"] = fake_module
            try:
                finished = run_job(store, job.id, pid_dir=root / "workers")
            finally:
                if previous is None:
                    sys.modules.pop("scripts.replay_weekly_reports", None)
                else:
                    sys.modules["scripts.replay_weekly_reports"] = previous

        self.assertEqual(finished.status, STATUS_DONE)
        self.assertEqual(finished.result_path, str(replay_root))
        self.assertEqual(finished.result_detail["weekly_output_dir"], str(replay_root / "weekly"))

    def test_spawn_starts_a_detached_worker_and_records_its_pid(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            process = MagicMock()
            process.pid = 43210
            with patch("app.command_center.jobs.subprocess.Popen", return_value=process) as popen:
                pid = spawn_worker("job-1", db_path=root / "jobs.sqlite", pid_dir=root / "workers")
            command = popen.call_args.args[0]
            self.assertEqual(pid, 43210)
            self.assertTrue(popen.call_args.kwargs["start_new_session"])
            self.assertEqual(popen.call_args.kwargs["cwd"], str(REPO_ROOT))
            self.assertIn("app.command_center.job_worker", command)
            self.assertIn("job-1", command)
            self.assertEqual((root / "workers" / "job-1.pid").read_text(encoding="utf-8"), "43210")

    def test_enqueue_marks_the_job_failed_when_the_worker_cannot_start(self):
        with TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp) / "jobs.sqlite")
            with patch("app.command_center.jobs.spawn_worker", side_effect=OSError("spawn failed")):
                job = enqueue_job("sector", "Healthcare", {"sector_key": "healthcare"}, store=store)
        self.assertEqual(job.status, STATUS_FAILED)
        self.assertIn("spawn failed", job.error or "")

    def test_worker_process_marks_a_broken_job_failed(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = JobStore(root / "jobs.sqlite")
            job = store.create(kind="sector", label="Broken", parameters={"sector_key": "healthcare"})
            env = os.environ.copy()
            env["XAI_API_KEY"] = ""
            env["AI_SIGNAL_DISABLE_GCP_SECRETS"] = "1"
            env["AI_SIGNAL_DISABLE_NOTIFICATIONS"] = "1"
            env.pop("PYTEST_CURRENT_TEST", None)
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "app.command_center.job_worker",
                    job.id,
                    "--db",
                    str(store.db_path),
                    "--pid-dir",
                    str(root / "workers"),
                ],
                cwd=REPO_ROOT,
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
            )
            finished = store.get(job.id)
            self.assertFalse((root / "workers" / f"{job.id}.pid").exists())

        self.assertEqual(completed.returncode, 1, completed.stdout + "\n" + completed.stderr)
        self.assertEqual(finished.status, STATUS_FAILED)
        self.assertIn("missing parameters", (finished.error or "").lower())


class NotificationTests(unittest.TestCase):
    def test_notify_noops_off_macos_and_during_tests(self):
        with patch("app.command_center.notifications.subprocess.run") as run:
            self.assertFalse(notify("AI Signal Command Center", "Healthcare report is ready"))
            run.assert_not_called()

        with patch.dict(os.environ, {"PYTEST_CURRENT_TEST": "tests/test_report_jobs.py::test"}), patch(
            "app.command_center.notifications.sys.platform",
            "darwin",
        ), patch("app.command_center.notifications.subprocess.run") as run:
            self.assertFalse(notify("AI Signal Command Center", "Healthcare report is ready"))
            run.assert_not_called()

        with patch.dict(os.environ, {"AI_SIGNAL_DISABLE_NOTIFICATIONS": "1"}), patch(
            "app.command_center.notifications.sys.platform",
            "darwin",
        ), patch(
            "app.command_center.notifications.sys.argv",
            ["streamlit", "run", "streamlit_app.py"],
        ), patch("app.command_center.notifications.subprocess.run") as run:
            os.environ.pop("PYTEST_CURRENT_TEST", None)
            self.assertFalse(notify("AI Signal Command Center", "Healthcare report is ready"))
            run.assert_not_called()

    def test_notify_sends_display_notification_on_macos(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PYTEST_CURRENT_TEST", None)
            os.environ.pop("AI_SIGNAL_DISABLE_NOTIFICATIONS", None)
            with patch("app.command_center.notifications.sys.platform", "darwin"), patch(
                "app.command_center.notifications.sys.argv",
                ["streamlit", "run", "streamlit_app.py"],
            ), patch("app.command_center.notifications.subprocess.run", return_value=MagicMock()) as run:
                sent = notify("AI Signal Command Center", 'Healthcare report is ready')
        self.assertTrue(sent)
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ["osascript", "-e"])
        self.assertIn("display notification", command[2])
        self.assertIn("Healthcare report is ready", command[2])
        self.assertIn("AI Signal Command Center", command[2])


class OpenReportNavigationTests(unittest.TestCase):
    def test_open_report_switches_to_the_saved_report_without_crashing(self):
        report_dir = REPO_ROOT / "out" / "streamlit"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / "report_open_report_fix_investment_implications_20260101_010203.md"
        state_path = REPO_ROOT / "data" / "streamlit_ui_state.json"
        backup = state_path.read_text(encoding="utf-8") if state_path.exists() else None
        try:
            report_path.write_text("Analysis: open this saved report.\n", encoding="utf-8")
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                script = """
import json
import os
from pathlib import Path
os.environ["XAI_API_KEY"] = ""
os.environ["AI_SIGNAL_DISABLE_GCP_SECRETS"] = "1"
os.environ["AI_SIGNAL_DISABLE_AUTOREFRESH"] = "1"
os.environ["AI_SIGNAL_DISABLE_NOTIFICATIONS"] = "1"
os.environ["DB_URL"] = "sqlite:///%s"
os.environ["AI_SIGNAL_JOBS_DB"] = %r
from app.command_center.history import list_saved_reports
from app.command_center.jobs import JobStore
report_path = Path(%r)
state_path = Path(%r)
state_path.parent.mkdir(parents=True, exist_ok=True)
state_path.write_text(json.dumps({"workspace_view": "Signal Dashboard"}), encoding="utf-8")
store = JobStore(Path(os.environ["AI_SIGNAL_JOBS_DB"]))
job = store.create(kind="sector", label="Open report fix", parameters={"sector_key": "healthcare"})
store.mark_running(job.id, os.getpid())
store.mark_done(
    job.id,
    result_path=str(report_path),
    prompt_path=None,
    email_error=None,
    result_detail=None,
)
expected = next(item.label for item in list_saved_reports(report_path.parent) if item.report_path.name == report_path.name)
from streamlit.testing.v1 import AppTest
app = AppTest.from_file(%r, default_timeout=60)
app.run()
def _fail(message):
    details = []
    if app.exception:
        details.append("exception=" + " | ".join(str(item.value) for item in app.exception))
    details.append("buttons=" + ", ".join(str(getattr(item, "key", "")) for item in app.button))
    raise SystemExit(message + " :: " + " ; ".join(details))
if app.exception:
    _fail("App failed before Open report")
button = next((item for item in app.button if item.key == "open_job_" + job.id), None)
if button is None:
    _fail("Open report button was not rendered")
button.click().run()
if app.exception:
    _fail("Open report crashed")
workspace = next((item for item in app.radio if item.key == "workspace_view"), None)
if workspace is None or workspace.value != "Saved Reports":
    _fail("Workspace did not switch: " + repr(None if workspace is None else workspace.value))
choice = next((item for item in app.selectbox if item.key == "saved_report_choice"), None)
if choice is None or choice.value != expected:
    _fail("Saved report was not selected: " + repr(None if choice is None else choice.value) + " expected " + expected)
caption_text = " ".join(getattr(item, "value", "") for item in app.caption)
if report_path.name not in caption_text:
    _fail("Selected report file was not shown: " + caption_text)
print("OPEN_REPORT_OK")
""" % (
                    str(root / "app.db"),
                    str(root / "jobs.sqlite"),
                    str(report_path),
                    str(state_path),
                    str(REPO_ROOT / "streamlit_app.py"),
                )
                completed = subprocess.run(
                    [sys.executable, "-c", script],
                    cwd=REPO_ROOT,
                    text=True,
                    capture_output=True,
                    timeout=120,
                )
            self.assertEqual(completed.returncode, 0, completed.stdout + "\n" + completed.stderr)
            self.assertIn("OPEN_REPORT_OK", completed.stdout)
        finally:
            report_path.unlink(missing_ok=True)
            if backup is None:
                if state_path.exists():
                    state_path.unlink()
            else:
                state_path.write_text(backup, encoding="utf-8")


class StopScriptTests(unittest.TestCase):
    def test_stop_script_stops_worker_pids_without_changing_the_launcher(self):
        launch = (REPO_ROOT / "launch_ai_signal_center.command").read_text(encoding="utf-8")
        stop = (REPO_ROOT / "stop_ai_signal_center.command").read_text(encoding="utf-8")
        self.assertIn('APP_PORT="8510"', launch)
        self.assertIn('PID_FILE="$LOG_DIR/streamlit_app.pid"', launch)
        self.assertIn("venv/bin/python", launch)
        self.assertIn('WORKER_PID_DIR="$LOG_DIR/workers"', stop)
        self.assertIn('for pid_file in "$WORKER_PID_DIR"/*.pid', stop)
        self.assertIn("stop_pid", stop)
        self.assertIn("kill -9", stop)
        self.assertIn('APP_PORT="8510"', stop)


if __name__ == "__main__":
    unittest.main()
