import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from lookloom.boards import BoardAccessError, Groups, Group, analyze_board, deduplicate, get_image, pinterest_pages
from lookloom.main import app
from lookloom.schemas import ClothingItem, ClothingResult


def garment():
    return ClothingItem(category="shirt", color="white", pattern=None, description="white shirt")


class BoardTests(unittest.TestCase):
    @patch.dict(os.environ, {"PINTEREST_ACCESS_TOKEN": "test"})
    @patch("lookloom.boards.urlopen")
    def test_pagination_and_authorization(self, urlopen):
        first = io.BytesIO(json.dumps({"items": [{"id": "1"}], "bookmark": "next"}).encode())
        second = io.BytesIO(json.dumps({"items": [{"id": "2"}], "bookmark": None}).encode())
        urlopen.side_effect = [first, second]
        self.assertEqual([p["id"] for p in pinterest_pages("boards/1/pins")], ["1", "2"])
        self.assertIn("bookmark=next", urlopen.call_args.args[0].full_url)
        self.assertEqual(urlopen.call_args.args[0].get_header("Authorization"), "Bearer test")

    def test_image_url_rejects_external_hosts(self):
        with self.assertRaises(BoardAccessError):
            get_image("https://evil.example/image.jpg")

    @patch("lookloom.boards.OpenAI")
    def test_dedup_preserves_indices_and_falls_back_on_invalid_grouping(self, client):
        items = [{"clothing": garment()}, {"clothing": garment()}]
        client.return_value.responses.parse.return_value = SimpleNamespace(output_parsed=Groups(groups=[Group(indices=[0, 1])]))
        self.assertEqual(deduplicate(items), ([[0, 1]], False))
        client.return_value.responses.parse.return_value = SimpleNamespace(output_parsed=Groups(groups=[Group(indices=[0, 0])]))
        self.assertEqual(deduplicate(items), ([[0], [1]], True))

    @patch("lookloom.boards.search_products", return_value=[])
    @patch("lookloom.boards.deduplicate", return_value=([[0, 1]], False))
    @patch("lookloom.boards.identify_clothes", return_value=ClothingResult(items=[garment()]))
    @patch("lookloom.boards.get_image", return_value=(b"same", "image/jpeg"))
    @patch("lookloom.boards.pinterest_pages")
    def test_board_groups_before_shopping_and_preserves_sources(self, pages, image, identify, dedup, search):
        media = {"media_type": "image", "images": {"600x": {"url": "https://i.pinimg.com/x", "width": 600, "height": 600}}}
        pages.return_value = [{"id": "1", "media": media}, {"id": "2", "media": media}, {"id": "3", "media": {"media_type": "video"}}]
        result = analyze_board("9")
        self.assertEqual(result["items"][0]["source_pin_ids"], ["1", "2"])
        self.assertEqual(len(result["skipped_pins"]), 1)
        identify.assert_called_once()
        search.assert_called_once()

    @patch("lookloom.boards.search_products")
    @patch("lookloom.boards.deduplicate", return_value=([[0]], True))
    @patch("lookloom.boards.identify_clothes", return_value=ClothingResult(items=[garment()]))
    @patch("lookloom.boards.get_image", return_value=(b"x", "image/jpeg"))
    @patch("lookloom.boards.pinterest_pages")
    def test_dedup_failure_never_searches(self, pages, image, identify, dedup, search):
        pages.return_value = [{"id": "1", "media": {"media_type": "image", "images": {"x": {"url": "https://i.pinimg.com/x"}}}}]
        result = analyze_board("9")
        self.assertTrue(result["deduplication_fallback"])
        self.assertEqual(result["items"][0]["search_status"], "skipped")
        search.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    def test_endpoint_requires_credentials_and_valid_id(self):
        client = TestClient(app)
        self.assertEqual(client.get("/boards").status_code, 503)
        self.assertEqual(client.post("/boards/abc/analyze").status_code, 400)
        self.assertEqual(client.post("/boards/123/analyze").status_code, 503)


if __name__ == "__main__":
    unittest.main()
