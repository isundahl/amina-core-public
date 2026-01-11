import pytest
from unittest.mock import MagicMock, patch
from src.tools.web_search import WebSearch

@pytest.mark.asyncio
async def test_search_execution():
    # Mock the synchronous DDGS class
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        # Setup the mock instance
        mock_instance = MockDDGS.return_value
        
        # Mock context manager (__enter__ / __exit__)
        mock_instance.__enter__.return_value = mock_instance
        mock_instance.__exit__.return_value = None
        
        # Mock the .text() method to return a list
        mock_instance.text.return_value = [
            {"title": "Test Result", "body": "This is a test."}
        ]
        
        web = WebSearch()
        result = await web.search("Test Query")
        
        # Assertions
        assert "Test Result" in result
        assert "This is a test" in result
        # Verify it was called
        mock_instance.text.assert_called_with("Test Query", max_results=3)

@pytest.mark.asyncio
async def test_search_empty():
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__.return_value = mock_instance
        mock_instance.text.return_value = []
        
        web = WebSearch()
        result = await web.search("Ghost Query")
        
        assert "No results found" in result