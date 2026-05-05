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
            {"title": "Test Result", "body": "This is a test.", "href": "https://example.com"}
        ]

        web = WebSearch()
        result = await web.search("Test Query")

        assert "Test Result" in result
        assert "This is a test" in result
        assert "https://example.com" in result
        mock_instance.text.assert_called_with("Test Query", max_results=5)


@pytest.mark.asyncio
async def test_search_includes_url():
    """Result lines should include URL when present."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.return_value = [
            {"title": "NVDA Stock", "body": "NVIDIA up 3%.", "href": "https://finance.example.com/nvda"}
        ]

        web = WebSearch()
        result = await web.search("NVDA stock price")

        assert "[https://finance.example.com/nvda]" in result


@pytest.mark.asyncio
async def test_search_missing_url_still_works():
    """Results without href should still format correctly."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.return_value = [
            {"title": "No URL Result", "body": "Some body text."}
        ]

        web = WebSearch()
        result = await web.search("query")

        assert "No URL Result" in result
        assert "Some body text" in result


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


@pytest.mark.asyncio
async def test_search_empty_query_returns_error():
    """Empty or whitespace-only query should return an error without hitting DDGS."""
    web = WebSearch()
    for bad_query in ("", "   ", None):
        result = await web.search(bad_query)
        assert "no query" in result.lower() or "failed" in result.lower()


@pytest.mark.asyncio
async def test_search_custom_max_results():
    """custom max_results parameter should be forwarded."""
    with patch("src.tools.web_search.DDGS") as MockDDGS:
        mock_instance = MockDDGS.return_value
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=False)
        mock_instance.text.return_value = []

        web = WebSearch()
        await web.search("query", max_results=10)

        mock_instance.text.assert_called_with("query", max_results=10)


@pytest.mark.asyncio
async def test_search_summary_uses_short_max_tokens():
    """
    Tool summary call (orchestrator) should use max_tokens=256 to keep summaries brief.

    Long summaries inflate recent_history, which can cause context-length loops
    in models like Magidonia after a few turns with search calls.
    """
    from unittest.mock import AsyncMock
    import src.brain.orchestrator as orch

    memory_mock = MagicMock()
    memory_mock.add_turn = AsyncMock()

    brain_mock = MagicMock()
    # Orchestrator makes two chat_text calls:
    # 1st: planner call → must return valid JSON tool plan
    # 2nd: summary call → returns the human-readable summary
    brain_mock.chat_text = AsyncMock(side_effect=[
        '{"tool": "search", "args": {"query": "NVDA stock price"}, "mood": "neutral"}',
        "NVIDIA is trading at $875, up 2.3% today.",
    ])

    web_mock = MagicMock()
    web_mock.search = AsyncMock(
        return_value="- NVDA: $875.42, up 2.3% [https://finance.example.com]"
    )

    router_mock = MagicMock()
    router_mock.dispatch = AsyncMock()

    deps = {
        "brain": brain_mock,
        "web": web_mock,
        "memory": memory_mock,
        "router": router_mock,
    }

    await orch.background_tool_processor(
        user_input="what's the NVDA stock price",
        raw_reply="Let me look that up. [SEARCH]",
        source="text",
        deps=deps,
        tool_hint="search",
        user="Ian",
    )

    # brain.chat_text must have been called at least twice (planner + summary)
    calls = brain_mock.chat_text.call_args_list
    assert len(calls) >= 2, f"Expected planner + summary calls, got {len(calls)}"

    # The summary call is the last one — check its max_tokens kwarg
    summary_call = calls[-1]
    max_tokens_used = summary_call.kwargs.get("max_tokens")
    assert max_tokens_used is not None, \
        "max_tokens should be explicitly set on tool summary calls to prevent context inflation"
    assert max_tokens_used <= 256, \
        f"Tool summary max_tokens={max_tokens_used} is too large — keeps summaries to 1-2 sentences max"

    # add_turn stores the summary in recent_history for subsequent context turns
    assert memory_mock.add_turn.called, "Expected summary stored in memory via add_turn"
