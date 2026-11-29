import base64
import unittest
from unittest.mock import Mock, patch

import requests

import groq_client as gc


class GroqClientTests(unittest.TestCase):
    def test_build_request_maps_history_context_and_image(self):
        body = gc.build_groq_request(
            [{"role": "user", "content": "Earlier"}, {"role": "assistant", "content": "Answer"}],
            "Describe this leaf",
            b"leaf-bytes",
            "image/png",
            "Tomato scan",
        )

        self.assertEqual(body["messages"][1], {"role": "user", "content": "Earlier"})
        self.assertEqual(body["messages"][2], {"role": "assistant", "content": "Answer"})
        self.assertIn("general-purpose AI assistant", body["messages"][0]["content"])
        self.assertIn("Tomato scan", body["messages"][0]["content"])
        image_item = body["messages"][-1]["content"][1]["image_url"]["url"]
        self.assertEqual(image_item, "data:image/png;base64," + base64.b64encode(b"leaf-bytes").decode("ascii"))

    def test_rejects_mismatched_image_parts(self):
        with self.assertRaisesRegex(ValueError, "provided together"):
            gc.build_groq_request([], "Describe", image_data=b"image")

    def test_extracts_chat_completion_text(self):
        self.assertEqual(gc.extract_groq_text({
            "choices": [{"message": {"content": "  Check soil moisture.  "}}],
        }), "Check soil moisture.")

    @patch("groq_client.requests.post")
    def test_sends_bearer_key_and_model(self, post):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "Hello"}}]}
        post.return_value = response

        reply = gc.request_groq_reply("test-key", {"messages": []})

        self.assertEqual(reply, "Hello")
        self.assertEqual(post.call_args.args[0], gc.GROQ_API_URL)
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(post.call_args.kwargs["json"]["model"], gc.GROQ_MODEL)

    @patch("groq_client.requests.post")
    def test_reports_invalid_api_key(self, post):
        response = Mock()
        response.status_code = 401
        response.json.return_value = {"error": {"message": "invalid key"}}
        response.raise_for_status.side_effect = requests.exceptions.HTTPError("401")
        post.return_value = response

        with self.assertRaises(gc.GroqError) as error:
            gc.request_groq_reply("bad-key", {}, retries=0)

        self.assertEqual(error.exception.status, 401)
        self.assertIn("rejected the API key", str(error.exception))

    @patch("groq_client.requests.post")
    def test_uses_vision_model_for_default_image_requests(self, post):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "Looks healthy"}}]}
        post.return_value = response

        _, model = gc.ask_groq("key", [], "Describe", b"image", "image/jpeg", model=gc.GROQ_MODEL)

        self.assertEqual(model, gc.GROQ_VISION_MODEL)
        self.assertEqual(post.call_args.kwargs["json"]["model"], gc.GROQ_VISION_MODEL)


if __name__ == "__main__":
    unittest.main()
