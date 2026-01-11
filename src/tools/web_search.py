from duckduckgo_search import DDGS

class WebSearch:
    def __init__(self):
        self.ddgs = DDGS()

    def search(self, query: str, max_results=3):
        """
        Performs a web search and returns a summary string.
        """
        print(f"🔎 Searching web for: '{query}'...")
        try:
            results = list(self.ddgs.text(query, max_results=max_results))
            if not results:
                return "No results found."
            
            summary = []
            for r in results:
                summary.append(f"- {r['title']}: {r['body']}")
            
            return "\n".join(summary)
            
        except Exception as e:
            print(f"❌ Search Error: {e}")
            return "Search failed due to an error."