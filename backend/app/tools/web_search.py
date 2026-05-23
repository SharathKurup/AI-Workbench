import requests
import trafilatura
from constants import config
from log_config import writelog
from .tools import Tool
from .helpers import web_search_helper

async def websearch_execute(args):
    query = args.get("query")
    writelog(f"Executing web search for query: {query}", "info")
    try:
        result = get_websearch(query)
        writelog(f"Web search completed for query: {query}", "info")
        return result
    except Exception as e:
        writelog(f"Error executing web search: {str(e)}", "error")
        raise ValueError(f"Error fetching web search results: {str(e)}")


def scrape_url(url: str, max_chars: int = 2000) -> str | None:
    """Scrape a URL and return cleaned text or None if failed"""
    try:
        writelog(f"Scraping: {url}", "info")
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            writelog(f"Failed to download: {url}", "info")
            return None
        text = trafilatura.extract(downloaded)
        if text and len(text) > 200:
            writelog(f"Scraped {len(text)} chars from: {url}", "info")
            return text[:max_chars]
        writelog(f"Content too short or empty for: {url}", "info")
        return None
    except Exception as e:
        writelog(f"Scrape failed for {url}: {e}", "info")
        return None


def build_source_entry(url: str, title: str, content: str, scraped: bool) -> str:
    """Format a single source for LLM consumption"""
    source_type = "Scraped Content" if scraped else "Snippet"
    return (
        f"Source: {url}\n"
        f"Title: {title}\n"
        f"Type: {source_type}\n"
        f"Content: {content}"
    )


def get_websearch(query: str) -> str:
    writelog(f"Getting web search results for: {query}", "info")

    search_url = f"{config.SEARXNG}/search?q={query}&format=json"

    try:
        response = requests.get(search_url, timeout=5)
        response.raise_for_status()
        data = response.json()
        results = data.get("results", [])

        if not results:
            return "No results found."

        # Filter and rank
        filtered = web_search_helper.filter_and_rank(results)
        if not filtered:
            writelog("All results filtered out, falling back to raw top 3", "warning")
            filtered = results[:3]

        selected = web_search_helper.select_sources(filtered, top_n=3)
        writelog(f"Selected {len(selected)} sources to scrape", "info")

        content_parts = []
        fallback_snippets = []

        for item in selected:
            url = item.get("url", "")
            title = item.get("title", "")
            snippet = item.get("content", "").strip()

            # Always collect snippet as fallback
            if snippet:
                fallback_snippets.append(
                    build_source_entry(url, title, snippet, scraped=False)
                )

            # Attempt scraping
            scraped_text = scrape_url(url)
            if scraped_text:
                content_parts.append(
                    build_source_entry(url, title, scraped_text, scraped=True)
                )

        # Use scraped content if available, fallback to snippets
        if content_parts:
            writelog(f"Returning {len(content_parts)} scraped sources", "info")
            return "\n\n---\n\n".join(content_parts)

        if fallback_snippets:
            writelog("Scraping failed for all sources, using snippets", "warning")
            return "Web search snippets (scraping unavailable):\n\n" + "\n\n---\n\n".join(fallback_snippets)

        return "No usable content found for this query."

    except requests.exceptions.Timeout:
        writelog(f"SearXNG request timed out for: {query}", "error")
        return "Search timed out. Please try again."
    except requests.exceptions.ConnectionError:
        writelog("SearXNG connection failed. Is it running?", "error")
        return "Search service unavailable."
    except Exception as e:
        writelog(f"Web search failed: {e}", "error")
        return f"Search error: {str(e)}"


def web_search_instruction(user_query: str) -> str:
    q = user_query.lower()
    if "who is" in q or "who was" in q:
        return "Provide a concise biographical summary focusing on key facts: who they are/were, why they're known, and relevant dates."
    if "what is" in q or "define" in q:
        return "Provide a clear definition or explanation in simple terms. Include examples if helpful."
    if "where is" in q:
        return "Provide the location information clearly. Include country, region, or address as appropriate."
    if "history of" in q or "when did" in q:
        return "Summarize the historical information chronologically. Focus on key dates and events."
    return "Extract and summarize the most relevant information from the search results. Be concise and factual. Do not add information not present in the search results."


web_search_tool = Tool(
    name="get_websearch",
    description="Search the web and return relevant information from multiple sources.",
    input_schema={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query to perform."
            }
        },
        "required": ["query"]
    },
    execute=websearch_execute,
    instruction=web_search_instruction,
    example='User: "where is Taj Mahal" → <call:get_websearch query="Taj Mahal location"/>',
    format_output=lambda r: f"Web Search Results:\n{r}" if isinstance(r, str) else str(r)
)