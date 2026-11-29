import base64
import io
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from gemini_client import (
    GEMINI_API_URL,
    build_gemini_request,
    extract_gemini_text,
    read_uploaded_image,
    request_gemini_reply,
)


class GeminiClientTests(unittest.TestCase):
    def test_build_request_encodes_image_and_maps_complete_history(self):
        image_data = b"leaf-image"
        request_body = build_gemini_request(
            [
                {"role": "user", "content": "Earlier question"},
                {"role": "assistant", "content": "Earlier answer"},
            ],
            "What is wrong with this leaf?",
            image_data,
            "image/jpeg",
        )

        self.assertEqual(
            request_body["contents"][0],
            {"role": "user", "parts": [{"text": "Earlier question"}]},
        )
        self.assertEqual(
            request_body["contents"][1],
            {"role": "model", "parts": [{"text": "Earlier answer"}]},
        )
        latest_content = request_body["contents"][-1]
        self.assertEqual(latest_content["parts"][0]["text"], "What is wrong with this leaf?")
        self.assertEqual(
            latest_content["parts"][1]["inlineData"],
            {
                "mimeType": "image/jpeg",
                "data": base64.b64encode(image_data).decode("ascii"),
            },
        )
        self.assertIn("systemInstruction", request_body)
        self.assertIn("general-purpose assistant", request_body["systemInstruction"]["parts"][0]["text"])

    def test_build_request_drops_unanswered_history(self):
        request_body = build_gemini_request(
            [
                {"role": "user", "content": "Unanswered prompt"},
            ],
            "Next question",
        )

        self.assertEqual(
            request_body["contents"],
            [{"role": "user", "parts": [{"text": "Next question"}]}],
        )

    def test_rejects_mismatched_image_data_and_mime_type(self):
        with self.assertRaises(ValueError):
            build_gemini_request([], "Describe this", image_data=b"image")

    def test_reads_only_supported_real_image_formats(self):
        output = io.BytesIO()
        Image.new("RGB", (10, 10), "green").save(output, format="PNG")

        data, mime_type = read_uploaded_image(output.getvalue())

        self.assertEqual(data, output.getvalue())
        self.assertEqual(mime_type, "image/png")

    def test_rejects_invalid_image_bytes(self):
        with self.assertRaisesRegex(ValueError, "valid JPEG, PNG, or WebP"):
            read_uploaded_image(b"not an image")

    def test_extracts_candidate_text(self):
        payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": "Check the leaf."},
                            {"text": " Consult a local expert if it spreads."},
                        ]
                    }
                }
            ]
        }

        self.assertEqual(
            extract_gemini_text(payload),
            "Check the leaf.\n Consult a local expert if it spreads.",
        )

    def test_reports_missing_candidate_text(self):
        with self.assertRaisesRegex(ValueError, "no candidate response"):
            extract_gemini_text({"candidates": []})

    def test_reports_malformed_candidate(self):
        with self.assertRaisesRegex(ValueError, "invalid candidate"):
            extract_gemini_text({"candidates": [None]})

    @patch("gemini_client.requests.post")
    def test_sends_request_with_api_key_header(self, post):
        response = Mock()
        response.json.return_value = {
            "candidates": [
                {"content": {"parts": [{"text": "Use a soil test."}]}}
            ]
        }
        post.return_value = response
        request_body = {"contents": [{"role": "user", "parts": [{"text": "Help"}]}]}

        reply = request_gemini_reply("test-key", request_body)

        self.assertEqual(reply, "Use a soil test.")
        response.raise_for_status.assert_called_once_with()
        self.assertEqual(post.call_args.args[0], GEMINI_API_URL)
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "test-key")
        self.assertEqual(post.call_args.kwargs["json"], request_body)


if __name__ == "__main__":
    unittest.main()
