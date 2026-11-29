import unittest
from unittest.mock import Mock, patch

import requests

import gemini_client as gc


def _response(status, payload=None, text=""):
    r = Mock()
    r.status_code = status
    r.json.return_value = payload if payload is not None else {}
    r.text = text
    if status >= 400:
        r.raise_for_status.side_effect = requests.exceptions.HTTPError(f"{status}")
    return r


OK = {"candidates": [{"content": {"parts": [{"text": "Hello farmer"}]}}]}


class GeminiRobustnessTests(unittest.TestCase):
    def test_context_is_added_to_system_instruction(self):
        body = gc.build_gemini_request([], "Hi", context="Latest leaf scan: Tomato, Early Blight")
        self.assertIn("Early Blight", body["systemInstruction"]["parts"][0]["text"])

    def test_max_tokens_without_text_gives_clear_error(self):
        payload = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"role": "model"}}]}
        with self.assertRaisesRegex(ValueError, "ran out of output space"):
            gc.extract_gemini_text(payload)

    def test_blocked_prompt_is_reported(self):
        with self.assertRaisesRegex(ValueError, "declined this prompt"):
            gc.extract_gemini_text({"promptFeedback": {"blockReason": "SAFETY"}})

    def test_thought_parts_are_not_shown(self):
        payload = {"candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": "Answer"}]}}]}
        self.assertEqual(gc.extract_gemini_text(payload), "Answer")

    @patch("gemini_client.requests.post")
    def test_retries_on_503_then_succeeds(self, post):
        post.side_effect = [_response(503), _response(200, OK)]
        sleeps = []
        self.assertEqual(gc.request_gemini_reply("k", {}, sleep=sleeps.append), "Hello farmer")
        self.assertEqual(post.call_count, 2)
        self.assertEqual(len(sleeps), 1)

    @patch("gemini_client.requests.post")
    def test_bad_key_gives_friendly_error(self, post):
        post.return_value = _response(400, {"error": {"message": "API key not valid. Please pass a valid API key."}})
        with self.assertRaises(gc.GeminiError) as ctx:
            gc.request_gemini_reply("bad", {}, sleep=lambda s: None)
        self.assertIn("API key", str(ctx.exception))
        self.assertEqual(ctx.exception.status, 400)

    @patch("gemini_client.requests.post")
    def test_network_failure_is_a_gemini_error(self, post):
        post.side_effect = requests.exceptions.ConnectionError("down")
        with self.assertRaisesRegex(gc.GeminiError, "internet"):
            gc.request_gemini_reply("k", {}, retries=1, sleep=lambda s: None)

    @patch("gemini_client.requests.post")
    def test_unknown_model_falls_back_to_next_name(self, post):
        post.side_effect = [_response(404, {"error": {"message": "model not found"}}), _response(200, OK)]
        reply, used = gc.ask_gemini("k", [], "Hi", model="made-up-model")
        self.assertEqual(reply, "Hello farmer")
        self.assertEqual(used, gc.GEMINI_MODEL)
        self.assertIn("made-up-model", post.call_args_list[0].args[0])

    @patch("gemini_client.request_gemini_reply")
    def test_overloaded_model_falls_back_to_another_model(self, request):
        request.side_effect = [gc.GeminiError("model overloaded", 503), "Hello farmer"]

        reply, used = gc.ask_gemini("k", [], "Hi")

        self.assertEqual(reply, "Hello farmer")
        self.assertEqual(used, gc.MODEL_FALLBACKS[0])
        self.assertEqual(request.call_args_list[1].kwargs["model"], gc.MODEL_FALLBACKS[0])

    @patch("gemini_client.requests.post")
    def test_non_404_errors_are_not_retried_with_other_models(self, post):
        post.return_value = _response(403, {"error": {"message": "denied"}})
        with self.assertRaises(gc.GeminiError):
            gc.ask_gemini("k", [], "Hi")
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
