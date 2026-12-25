import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from lookloom.boards import BoardLinkAmbiguous, BoardLinkError, resolve_board_link
from lookloom.main import app


class BoardLinkTests(unittest.TestCase):
    @patch('lookloom.boards.pinterest_pages')
    def test_resolves_by_owner_and_name(self, pages):
        pages.return_value = [{'id': '100', 'name': 'Summer Outfits', 'owner': {'username': 'Raj'}}, {'id': '200', 'name': 'Summer Outfits', 'owner': {'username': 'someone'}}]
        board = resolve_board_link('https://www.pinterest.com/raj/summer-outfits/?foo=bar')
        self.assertEqual(board['id'], '100')
        pages.assert_called_once_with('boards')

    @patch('lookloom.boards.pinterest_pages')
    def test_ambiguous_and_missing(self, pages):
        pages.return_value = [{'id': '1', 'name': 'My Looks', 'owner': {'username': 'raj'}}, {'id': '2', 'name': 'My Looks', 'owner': {'username': 'raj'}}]
        with self.assertRaises(BoardLinkAmbiguous): resolve_board_link('https://pinterest.com/raj/my-looks/')
        with self.assertRaises(BoardLinkError): resolve_board_link('https://pinterest.com/raj/other/')

    @patch('lookloom.boards.pinterest_pages')
    def test_rejects_unsupported_links_without_calling_pinterest(self, pages):
        for url in ['https://evil.com/raj/look/', 'https://pinterest.com.evil.com/raj/look/', 'https://pin.it/123', 'https://pinterest.com/pin/123/', 'https://pinterest.com/raj/board/section/', 'http://pinterest.com/raj/board/']:
            with self.subTest(url=url), self.assertRaises(BoardLinkError): resolve_board_link(url)
        pages.assert_not_called()

    @patch.dict(os.environ, {'PINTEREST_ACCESS_TOKEN': 'x', 'OPENAI_API_KEY': 'x', 'SERPAPI_API_KEY': 'x'})
    @patch('lookloom.main.analyze_board')
    @patch('lookloom.main.resolve_board_link')
    def test_link_endpoint_runs_resolved_board(self, resolve, analyze):
        resolve.return_value = {'id': '123', 'name': 'Summer', 'owner': 'raj'}
        analyze.return_value = {'items': [], 'pins_seen': 0, 'failed_pins': [], 'skipped_pins': [], 'deduplication_fallback': False}
        result = TestClient(app).post('/boards/analyze', json={'board_url': 'https://pinterest.com/raj/summer/'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['board']['name'], 'Summer')
        analyze.assert_called_once_with('123')

    @patch.dict(os.environ, {'PINTEREST_ACCESS_TOKEN': 'x', 'OPENAI_API_KEY': 'x', 'SERPAPI_API_KEY': 'x'})
    @patch('lookloom.main.analyze_board')
    @patch('lookloom.main.resolve_board_link', side_effect=BoardLinkAmbiguous('ambiguous'))
    def test_ambiguity_does_not_analyze(self, resolve, analyze):
        result = TestClient(app).post('/boards/analyze', json={'board_url': 'https://pinterest.com/raj/summer/'})
        self.assertEqual(result.status_code, 409)
        analyze.assert_not_called()
