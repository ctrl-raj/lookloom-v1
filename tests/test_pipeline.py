import base64
import io
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from lookloom.main import MAX_IMAGE_BYTES, app
from lookloom.schemas import ClothingItem, ClothingResult
from lookloom.vision import NoModelOutputError, identify_clothes


def image_bytes(format="PNG"):
    data = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(data, format=format)
    return data.getvalue()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("lookloom.main.identify_clothes")
    def test_upload_returns_clothing(self, identify):
        identify.return_value = ClothingResult(items=[ClothingItem(category="shirt", color="white", pattern=None, description="A white shirt.")])
        image = image_bytes()
        response = self.client.post("/clothes", files={"image": ("outfit.png", image, "image/png")})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["category"], "shirt")
        identify.assert_called_once_with(image, "image/png")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("lookloom.main.identify_clothes")
    def test_empty_clothing_result(self, identify):
        identify.return_value = ClothingResult(items=[])
        response = self.client.post("/clothes", files={"image": ("outfit.png", image_bytes(), "image/png")})
        self.assertEqual(response.json(), {"items": []})

    def test_rejects_invalid_empty_and_oversized_files(self):
        for data, status in [(b"not an image", 400), (b"", 400), (b"x" * (MAX_IMAGE_BYTES + 1), 413)]:
            with self.subTest(status=status):
                response = self.client.post("/clothes", files={"image": ("outfit.png", data, "image/png")})
                self.assertEqual(response.status_code, status)

    def test_rejects_unsupported_format(self):
        response = self.client.post("/clothes", files={"image": ("image.gif", image_bytes("GIF"), "image/gif")})
        self.assertEqual(response.status_code, 415)

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_api_key(self):
        response = self.client.post("/clothes", files={"image": ("outfit.png", image_bytes(), "image/png")})
        self.assertEqual(response.status_code, 503)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"})
    @patch("lookloom.main.identify_clothes", side_effect=NoModelOutputError())
    def test_model_failure_is_reported(self, _identify):
        response = self.client.post("/clothes", files={"image": ("outfit.png", image_bytes(), "image/png")})
        self.assertEqual(response.status_code, 502)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=True)
    @patch("lookloom.vision.OpenAI")
    def test_model_request_contains_image_and_schema(self, client_class):
        expected = ClothingResult(items=[])
        client_class.return_value.responses.parse.return_value = SimpleNamespace(output_parsed=expected)
        data = image_bytes()
        self.assertEqual(identify_clothes(data, "image/png"), expected)
        params = client_class.return_value.responses.parse.call_args.kwargs
        self.assertEqual(params["model"], "gpt-6-luna")
        self.assertFalse(params["store"])
        self.assertIs(params["text_format"], ClothingResult)
        self.assertEqual(params["input"][0]["content"][1]["image_url"], "data:image/png;base64," + base64.b64encode(data).decode())


if __name__ == "__main__":
    unittest.main()
