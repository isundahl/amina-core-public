import asyncio
import logging
from duckduckgo_search import DDGS

logger = logging.getLogger("Amina.Search")

class WebSearch:
    def __init__(self):
        pass 

    def _search_sync(self, query: str, max_results: int) -> str:
        """Blocking sync function to be run in a thread."""
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))
                
                if not results:
                    return "No results found."
                
                summary = []
                for r in results:
                    title = r.get('title', 'No Title')
                    body = r.get('body', 'No Description')
                    summary.append(f"- {title}: {body}")
                
                return "\n".join(summary)
        except Exception as e:
            logger.error(f"DDGS Internal Error: {e}")
            return f"Search failed: {str(e)}"

    async def search(self, query: str, max_results: int = 3) -> str:
        """
        Performs a non-blocking web search using a thread executor.
        """
        logger.info(f"🔎 Searching: '{query}'")
        loop = asyncio.get_running_loop()
        
        # Offload the blocking socket operation to a thread
        return await loop.run_in_executor(None, self._search_sync, query, max_results)