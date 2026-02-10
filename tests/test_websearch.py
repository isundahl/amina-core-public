# tests/test_websearch.py
"""
Tests for WebSearch — mocked DDGS so no network needed.
"""
import pytest
from unittest.mock import MagicMock, patch
from src.tools.web_search import WebSearch


@pytest.mark.asyncio
async def test_search_returns_results():
    """Normal search should return formatted title + body."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.return_value = [
            {"title": "Test Result", "body": "This is a test."}
        ]

        web = WebSearch()
        result = await web.search("Test Query")

        assert "Test Result" in result
        assert "This is a test" in result
        mock_instance.text.assert_called_with("Test Query", max_results=3)


@pytest.mark.asyncio
async def test_search_empty_returns_no_results():
    """Empty result set should return a friendly message."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.return_value = []

        web = WebSearch()
        result = await web.search("Ghost Query")

        assert "No results found" in result


@pytest.mark.asyncio
async def test_search_exception_returns_error():
    """If DDGS throws, we should get a graceful error string, not a crash."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.side_effect = Exception("Connection refused")

        web = WebSearch()
        result = await web.search("Broken Query")

        assert "failed" in result.lower() or "error" in result.lower()
