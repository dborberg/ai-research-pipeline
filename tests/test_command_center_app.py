import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class CommandCenterAppTests(unittest.TestCase):
    def test_app_shows_missing_key_state_without_calling_openai(self):
        db_path = REPO_ROOT / "data" / "command_center_test.db"
        script = """
import os
from pathlib import Path
os.environ["OPENAI_API_KEY"] = ""
os.environ["AI_SIGNAL_DISABLE_GCP_SECRETS"] = "1"
os.environ["AI_SIGNAL_DISABLE_AUTOREFRESH"] = "1"
os.environ["DB_URL"] = "sqlite:///%s"
from streamlit.testing.v1 import AppTest
app = AppTest.from_file(%r, default_timeout=60)
app.run()
if app.exception:
    raise SystemExit("App exception: " + " | ".join(str(item.value) for item in app.exception))
error_text = " ".join(getattr(item, "value", "") for item in app.error)
title_text = " ".join(getattr(item, "value", "") for item in app.title)
if "OPENAI_API_KEY is not set" not in error_text:
    raise SystemExit("Missing key state was not shown: " + error_text)
if "AI Signal Command Center" not in title_text:
    raise SystemExit("Title was not shown: " + title_text)
print("APPTEST_OK")
""" % (db_path, str(REPO_ROOT / "streamlit_app.py"))
        completed = subprocess.run(
            [sys.executable, "-c", script],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            timeout=90,
        )
        if db_path.exists():
            db_path.unlink()
        self.assertEqual(completed.returncode, 0, completed.stdout + "\n" + completed.stderr)
        self.assertIn("APPTEST_OK", completed.stdout)

    def test_headless_server_passes_health_check_without_an_api_key(self):
        port = _free_port()
        env = os.environ.copy()
        env["OPENAI_API_KEY"] = ""
        env["AI_SIGNAL_DISABLE_GCP_SECRETS"] = "1"
        env["AI_SIGNAL_DISABLE_AUTOREFRESH"] = "1"
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        env["DB_URL"] = f"sqlite:///{REPO_ROOT / 'data' / 'command_center_health.db'}"
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(REPO_ROOT / "streamlit_app.py"),
                "--server.headless",
                "true",
                "--server.address",
                "127.0.0.1",
                "--server.port",
                str(port),
            ],
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        health_url = f"http://127.0.0.1:{port}/_stcore/health"
        try:
            deadline = time.time() + 45
            status = None
            while time.time() < deadline:
                if process.poll() is not None:
                    output = process.stdout.read() if process.stdout else ""
                    self.fail(f"Streamlit exited early with code {process.returncode}: {output}")
                try:
                    with urllib.request.urlopen(health_url, timeout=1) as response:
                        status = response.status
                        if status == 200:
                            break
                except (urllib.error.URLError, TimeoutError):
                    time.sleep(0.5)
            self.assertEqual(status, 200)
        finally:
            if process.stdout is not None:
                process.stdout.close()
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
            health_db = REPO_ROOT / "data" / "command_center_health.db"
            if health_db.exists():
                health_db.unlink()


if __name__ == "__main__":
    unittest.main()
