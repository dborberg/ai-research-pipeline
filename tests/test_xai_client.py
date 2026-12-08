import os
import unittest
from unittest.mock import MagicMock, patch

from app.xai_client import (
    DEFAULT_TIMEOUT_SECONDS,
    XAIAuthError,
    XAIClient,
    XAITimeoutError,
    _message_text,
    report_timeout_seconds,
)


class XAIClientTests(unittest.TestCase):
    def test_message_text_reads_responses_api_output(self):
        text = _message_text(
            {
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Analysis: grounded."}],
                    }
                ]
            }
        )
        self.assertEqual(text, "Analysis: grounded.")

    def test_responses_create_posts_to_the_xai_responses_api(self):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"output_text": "Analysis: ready."}
        with patch("app.xai_client.requests.post", return_value=response) as post:
            client = XAIClient("test-key", model="grok-4.7", reasoning_effort=None)
            result = client.responses.create(
                model="grok-4.7",
                instructions="system",
                input="user prompt",
                max_output_tokens=100,
            )
        self.assertEqual(result.output_text, "Analysis: ready.")
        self.assertEqual(post.call_args.args[0], "https://api.x.ai/v1/responses")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "grok-4.7")
        self.assertFalse(post.call_args.kwargs["json"]["store"])
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_fast_client_requests_no_reasoning_effort(self):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
            "output_text": "",
        }
        with patch("app.xai_client.requests.post", return_value=response) as post:
            client = XAIClient("test-key", model="grok-4.3", reasoning_effort="none")
            completion = client.chat.completions.create(
                model="grok-4.3",
                messages=[{"role": "user", "content": "group these"}],
                max_completion_tokens=50,
            )
        self.assertEqual(completion.choices[0].finish_reason, "length")
        self.assertEqual(post.call_args.kwargs["json"]["reasoning"], {"effort": "none"})

    def test_auth_failure_is_not_retried(self):
        response = MagicMock()
        response.status_code = 401
        response.text = "bad key"
        with patch("app.xai_client.requests.post", return_value=response) as post:
            client = XAIClient("bad", model="grok-4.7", max_retries=2)
            with self.assertRaises(XAIAuthError):
                client.generate(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(post.call_count, 1)

    def test_timeout_is_reported_as_a_timeout(self):
        import requests

        with patch("app.xai_client.requests.post", side_effect=requests.Timeout("slow")):
            client = XAIClient("test-key", model="grok-4.7", max_retries=0)
            with self.assertRaises(XAITimeoutError):
                client.generate(messages=[{"role": "user", "content": "hi"}])

    def test_default_client_timeout_stays_short(self):
        client = XAIClient("test-key")
        self.assertEqual(client.timeout, DEFAULT_TIMEOUT_SECONDS)
        self.assertEqual(DEFAULT_TIMEOUT_SECONDS, 90.0)

    def test_report_timeout_defaults_to_300_and_honors_env(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("XAI_TIMEOUT_SECONDS", None)
            self.assertEqual(report_timeout_seconds(), 300.0)
        with patch.dict(os.environ, {"XAI_TIMEOUT_SECONDS": "180"}):
            self.assertEqual(report_timeout_seconds(), 180.0)
        with patch.dict(os.environ, {"XAI_TIMEOUT_SECONDS": "0"}):
            self.assertEqual(report_timeout_seconds(), 300.0)
        with patch.dict(os.environ, {"XAI_TIMEOUT_SECONDS": "not-a-number"}):
            self.assertEqual(report_timeout_seconds(), 300.0)

    def test_sector_report_client_uses_the_report_timeout_and_keeps_retries(self):
        from scripts.generate_sector_report import GENERATION_ATTEMPTS, get_xai_client

        with patch.dict(os.environ, {"XAI_TIMEOUT_SECONDS": "240"}):
            client = get_xai_client("test-key")
        self.assertEqual(client.timeout, 240.0)
        self.assertEqual(client.max_retries, 0)
        self.assertGreaterEqual(GENERATION_ATTEMPTS, 3)


if __name__ == "__main__":
    unittest.main()
