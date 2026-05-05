"""
Live search tests — require internet access.
Run with: AMINA_LIVE_TESTS=1 pytest tests/test_search_live.py -v -s

Verifies:
- DDGS returns usable data for different query categories
- Output is formatted correctly for Amina's context
- Search result structure matches what the orchestrator's summary call sees
"""
import os
import asyncio
import pytest
from src.tools.web_search import WebSearch

pytestmark = pytest.mark.live


# Helper: run async in tests
def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


QUERIES = {
    "stock":   "NVIDIA NVDA stock price today",
    "news":    "latest AI news 2025",
    "weather": "weather in Chicago today",
    "sports":  "NBA scores last night",
    "product": "best budget mechanical keyboards 2025",
}


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_stock_query():
    """Stock query should return at least one result with price or percentage info."""
    web = WebSearch()
    result = await web.search(QUERIES["stock"])

    print(f"\n[STOCK RESULT]\n{result}\n")

    assert result, "Expected non-empty result"
    assert "No results found" not in result, "Expected actual results, got none"
    # Stock results should mention price, %, or NVDA/NVIDIA
    lower = result.lower()
    assert any(kw in lower for kw in ("nvidia", "nvda", "$", "%", "stock", "share")), \
        f"Stock query didn't return stock-relevant data:\n{result}"


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_news_query():
    """News query should return multiple results with titles and bodies."""
    web = WebSearch()
    result = await web.search(QUERIES["news"])

    print(f"\n[NEWS RESULT]\n{result}\n")

    assert result, "Expected non-empty result"
    lines = [l for l in result.strip().split("\n") if l.strip()]
    assert len(lines) >= 2, f"Expected multiple news results, got:\n{result}"
    # Each line should be a titled entry
    for line in lines:
        assert line.startswith("- "), f"Line not in expected format: {line!r}"


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_weather_query():
    """Weather query should include temperature or conditions."""
    web = WebSearch()
    result = await web.search(QUERIES["weather"])

    print(f"\n[WEATHER RESULT]\n{result}\n")

    assert result, "Expected non-empty result"
    lower = result.lower()
    assert any(kw in lower for kw in ("weather", "temperature", "°", "chicago", "rain", "sun", "cloud")), \
        f"Weather query didn't return weather-relevant data:\n{result}"


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_result_format():
    """All results should follow the '- Title: Body [URL]' format."""
    web = WebSearch()
    result = await web.search(QUERIES["product"])

    print(f"\n[FORMAT CHECK]\n{result}\n")

    lines = [l for l in result.strip().split("\n") if l.strip()]
    assert len(lines) >= 1, "Expected at least one result line"

    for line in lines:
        # Each result line should start with "- "
        assert line.startswith("- "), f"Result line doesn't start with '- ': {line!r}"
        # Each should have a colon separating title from body
        assert ": " in line, f"Result line missing title: body separator: {line!r}"
        # URLs (when present) should be in square brackets
        if "[http" in line:
            assert line.rstrip().endswith("]"), \
                f"URL not properly bracketed at end: {line!r}"


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_url_present():
    """Results should include URLs so users can verify sources."""
    web = WebSearch()
    result = await web.search(QUERIES["stock"])

    print(f"\n[URL CHECK]\n{result}\n")

    assert "[http" in result, \
        f"Expected at least one URL in results but found none:\n{result}"


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_returns_five_results():
    """Default call should return up to 5 results (post search-audit change)."""
    web = WebSearch()
    result = await web.search(QUERIES["news"])

    lines = [l for l in result.strip().split("\n") if l.strip().startswith("- ")]
    print(f"\n[RESULT COUNT: {len(lines)}]\n{result}\n")

    # We request max_results=5; DDGS may return fewer but should try for 5
    assert len(lines) >= 1, "Got zero results"
    # Log a warning-style message if fewer than 5 came back (DDGS may cap)
    if len(lines) < 5:
        print(f"  ⚠ Warning: only {len(lines)} results returned (expected up to 5)")


@pytest.mark.skipif(not os.environ.get("AMINA_LIVE_TESTS"), reason="live test")
@pytest.mark.asyncio
async def test_search_context_pipeline():
    """
    Simulates the full context pipeline:
    - Raw DDGS result is what the orchestrator's summary call receives as 'Data: ...'
    - Verifies that the data block is coherent and contains enough info to summarize
    - Checks what a one-sentence summary of the data would look like
    """
    web = WebSearch()
    result = await web.search(QUERIES["stock"])

    # This is what the orchestrator's summary_messages looks like:
    data_block = f"Data: {result}"

    print(f"\n[CONTEXT PIPELINE — what the brain sees for summarization]\n")
    print(f"  System: 'You are Amina. Summarize this data for the user in 1 sentence.'\n")
    print(f"  User content:\n{data_block[:500]}{'...' if len(data_block) > 500 else ''}\n")

    # The data_block should be short enough to fit in context (< 3000 chars typically)
    assert len(data_block) < 5000, \
        f"Search result is unusually long ({len(data_block)} chars) — may inflate recent history"

    # Should contain distinct data items (multiple titles)
    dash_lines = [l for l in result.split("\n") if l.strip().startswith("- ")]
    print(f"  Result contains {len(dash_lines)} distinct item(s).")
    assert len(dash_lines) >= 1


