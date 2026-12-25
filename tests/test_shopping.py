import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from PIL import Image

from lookloom.main import app
from lookloom.schemas import ClothingItem, ClothingResult
from lookloom.shopping import ShoppingError, search_products


def picture():
    data = io.BytesIO()
    Image.new("RGB", (2, 2)).save(data, "PNG")
    return data.getvalue()


def garment(name="shirt"):
    return ClothingItem(category=name, color="white", pattern=None, description="A white shirt")


class ShoppingTests(unittest.TestCase):
    @patch.dict(os.environ, {"SERPAPI_API_KEY": "test-key"})
    @patch("lookloom.shopping.urlopen")
    def test_request_and_real_sample_response(self, urlopen):
        sample = Path(__file__).parent / "serpapi" / "black-straight-leg-trousers.json"
        urlopen.return_value.__enter__.return_value = io.BytesIO(sample.read_bytes())
        products = search_products("black straight leg trousers")
        self.assertEqual(len(products), 5)
        self.assertEqual(products[1].source, "Myntra")
        self.assertEqual(products[0].price, "₹1,895")
        params = parse_qs(urlsplit(urlopen.call_args.args[0]).query)
        self.assertEqual(params["q"], ["black straight leg trousers"])
        self.assertEqual(params["gl"], ["in"])
        self.assertIn("thumbnail", params["json_restrictor"][0])
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 15)

    @patch.dict(os.environ, {"SERPAPI_API_KEY": "test-key"})
    @patch("lookloom.shopping.urlopen")
    def test_inline_results_and_upstream_error(self, urlopen):
        urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps({"inline_shopping_results": [{"title": "Shirt", "link": "https://example.com"}]}).encode())
        self.assertEqual(search_products("shirt")[0].url, "https://example.com")
        urlopen.return_value.__enter__.return_value = io.BytesIO(b'{"error": "bad key"}')
        with self.assertRaises(ShoppingError):
            search_products("shirt")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test", "SERPAPI_API_KEY": "test"})
    @patch("lookloom.main.search_products")
    @patch("lookloom.main.identify_clothes")
    def test_pipeline_searches_each_item_and_limits_credit_usage(self, identify, search):
        identify.return_value = ClothingResult(items=[garment(str(i)) for i in range(6)])
        search.side_effect = [[], ShoppingError(), [], [], []]
        response = TestClient(app).post("/outfits", files={"image": ("outfit.png", picture(), "image/png")})
        self.assertEqual(response.status_code, 200)
        items = response.json()["items"]
        self.assertEqual([item["search_status"] for item in items], ["ok", "error", "ok", "ok", "ok", "skipped"])
        self.assertEqual(search.call_count, 5)
        self.assertIn("white", items[0]["search_query"])

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test", "SERPAPI_API_KEY": "test"})
    @patch("lookloom.main.search_products")
    @patch("lookloom.main.identify_clothes", return_value=ClothingResult(items=[]))
    def test_no_clothes_makes_no_searches(self, identify, search):
        response = TestClient(app).post("/outfits", files={"image": ("outfit.png", picture(), "image/png")})
        self.assertEqual(response.json(), {"items": []})
        search.assert_not_called()

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test"}, clear=True)
    @patch("lookloom.main.identify_clothes")
    def test_missing_serpapi_key_avoids_openai_request(self, identify):
        response = TestClient(app).post("/outfits", files={"image": ("outfit.png", picture(), "image/png")})
        self.assertEqual(response.status_code, 503)
        identify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
