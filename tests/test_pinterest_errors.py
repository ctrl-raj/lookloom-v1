import io
import os
import unittest
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from fastapi.testclient import TestClient
from lookloom.main import app


class PinterestErrorTests(unittest.TestCase):
    @patch.dict(os.environ, {'PINTEREST_ACCESS_TOKEN': 'secret-token'}, clear=True)
    @patch('lookloom.boards.urlopen')
    def test_pinterest_http_statuses_are_useful_and_do_not_leak_tokens(self, urlopen):
        client = TestClient(app)
        for code in (401, 403, 404, 429, 500):
            with self.subTest(code=code):
                urlopen.side_effect = HTTPError('https://api.pinterest.com/v5/boards', code, 'error', {}, io.BytesIO(b'{"token":"secret-token"}'))
                response = client.get('/boards')
                self.assertEqual(response.status_code, 502)
                self.assertIn(f'HTTP {code}', response.json()['detail'])
                self.assertNotIn('secret-token', response.text)

    @patch.dict(os.environ, {'PINTEREST_ACCESS_TOKEN': 'secret-token'}, clear=True)
    @patch('lookloom.boards.urlopen', side_effect=URLError('network unavailable'))
    def test_network_failure_is_distinct(self, urlopen):
        response = TestClient(app).get('/boards')
        self.assertEqual(response.status_code, 502)
        self.assertIn('network connection', response.json()['detail'])

    @patch.dict(os.environ, {'PINTEREST_ACCESS_TOKEN': 'secret-token'}, clear=True)
    @patch('lookloom.boards.urlopen')
    def test_pinterest_unsupported_app_type_is_not_misreported_as_expired_token(self, urlopen):
        body = b'{"code":3,"message":"Your application consumer type is not supported, please contact support."}'
        urlopen.side_effect = HTTPError('https://api.pinterest.com/v5/boards', 401, 'error', {}, io.BytesIO(body))
        response = TestClient(app).get('/boards')
        self.assertEqual(response.status_code, 502)
        self.assertIn("consumer type", response.json()['detail'])
        self.assertNotIn("expired", response.json()['detail'])
        self.assertNotIn('secret-token', response.text)
