import unittest

from fastapi.testclient import TestClient
from lookloom.main import app


class PreviewPageTests(unittest.TestCase):
    def test_preview_page_served(self):
        response = TestClient(app).get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response.headers['content-type'])
        self.assertIn("fetch('/outfits'", response.text)
        self.assertIn('product.thumbnail', response.text)
