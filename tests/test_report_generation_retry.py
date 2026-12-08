import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.generate_sector_report import _retry_call, generate_with_fallback


class _Responses:
    def __init__(self, action):
        self.action = action
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if isinstance(self.action, Exception):
            raise self.action
        return SimpleNamespace(output_text=self.action)


class _Chat:
    def __init__(self, action):
        self.action = action
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if isinstance(self.action, Exception):
            raise self.action
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.action))])


class _Client:
    def __init__(self, responses_action, chat_action="unused"):
        self.responses = _Responses(responses_action)
        self.chat = SimpleNamespace(completions=_Chat(chat_action))


class ReportGenerationRetryTests(unittest.TestCase):
    def test_transient_errors_are_retried(self):
        calls = {"n": 0}

        def operation():
            calls["n"] += 1
            if calls["n"] < 3:
                raise TimeoutError("request timed out")
            return "ok"

        with patch("scripts.generate_sector_report.time.sleep"):
            self.assertEqual(_retry_call(operation), "ok")
        self.assertEqual(calls["n"], 3)

    def test_authentication_errors_are_not_retried(self):
        calls = {"n": 0}

        def operation():
            calls["n"] += 1
            raise RuntimeError("Incorrect API key provided")

        with self.assertRaisesRegex(RuntimeError, "Incorrect API key"):
            _retry_call(operation)
        self.assertEqual(calls["n"], 1)

    def test_responses_failure_falls_back_to_chat_completions(self):
        primary = _Client(RuntimeError("responses down"))
        fallback = _Client(RuntimeError("unused"), chat_action="Analysis: fallback report")
        with patch("scripts.generate_sector_report.get_openai_client", return_value=fallback):
            report = generate_with_fallback(
                client=primary,
                api_key="test-key",
                model="gpt-test",
                max_output_tokens=100,
                output_format="markdown",
                system_prompt="system",
                sector_adapter="adapter",
                user_prompt="user",
            )
        self.assertIn("fallback report", report)
        self.assertEqual(primary.responses.calls, 1)
        self.assertEqual(fallback.chat.completions.calls, 1)

    def test_both_apis_fail_with_a_combined_error(self):
        primary = _Client(RuntimeError("responses down"))
        fallback = _Client(RuntimeError("unused"), chat_action=RuntimeError("chat down"))
        with patch("scripts.generate_sector_report.get_openai_client", return_value=fallback):
            with self.assertRaisesRegex(RuntimeError, "Responses API failed"):
                generate_with_fallback(
                    client=primary,
                    api_key="test-key",
                    model="gpt-test",
                    max_output_tokens=100,
                    output_format="markdown",
                    system_prompt="system",
                    sector_adapter="adapter",
                    user_prompt="user",
                )


if __name__ == "__main__":
    unittest.main()
