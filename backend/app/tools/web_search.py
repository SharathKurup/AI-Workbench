import trafilatura
from log_config import writelog
from .tools import Tool
from .helpers import web_search_helper
from .helpers.request_helper import WebSearchRequest, RequestTimeoutError, RequestConnectionError, RequestHTTPError
import certifi
from trafilatura.settings import use_config
from urllib.parse import urlparse

# Optimize by initializing globally ONCE when the module loads
SCRAPER_CONFIG = use_config()

# Fix the NoSectionError by adding the 'network' section if it is missing
if not SCRAPER_CONFIG.has_section('network'):
    SCRAPER_CONFIG.add_section('network')

# Safely map the certifi CA bundle path
SCRAPER_CONFIG.set('network', 'CA_CERTIFICATES', certifi.where())

async def websearch_execute(args):
    query = args.get("query")
    writelog(f"Executing web search tool for query: {query}", "info")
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
        # config = use_config() # Initialize a baseline Trafilatura configuration
        # config.set('network', 'CA_CERTIFICATES', certifi.where()) # Point urllib3/trafilatura to certifi's bundle path
        downloaded = trafilatura.fetch_url(url, config=SCRAPER_CONFIG)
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
    try:
        _request = WebSearchRequest(query)
        response = _request.execute_request()

        if response.status_code == 200:
            writelog(f"Web search completed for query: {query}", "info")
            response = process_websearch(response.json(), query)
            return response
        else:
            writelog(f"Failed to fetch web search results. Status code: {response.status_code}", "error")
            return f"Failed to fetch web search results. Status code: {response.status_code}"
    except RequestTimeoutError as e:
        writelog(f"SearXNG request timed out for: {query}: {e}", "error")
        return "Search timed out. Please try again."
    except RequestConnectionError as e:
        writelog(f"SearXNG connection failed: {e}", "error")
        return "Search service unavailable."
    except RequestHTTPError as e:
        writelog(f"HTTP error: {e}", "error")
        return f"Search service returned error: {e}"
    except Exception as e:
        writelog(f"Web search failed: {e}", "error")
        return f"Search error: {str(e)}"
    # TODO: verify how the response/error/exception is returned, try returning error code
    # except requests.exceptions.Timeout:
    #     writelog(f"SearXNG request timed out for: {query}", "error")
    #     return "Search timed out. Please try again."
    # except requests.exceptions.ConnectionError:
    #     writelog("SearXNG connection failed. Is it running?", "error")
    #     return "Search service unavailable."
    # except Exception as e:
    #     writelog(f"Web search failed: {e}", "error")
    #     return f"Search error: {str(e)}"

def process_websearch(response, query):
    results = list(response.get("results", []))

    # SearXNG can return a Wikipedia answer in `infoboxes` without adding a
    # normal search result. Convert those entries to the same shape so they
    # are not discarded as an empty search response.
    for infobox in response.get("infoboxes", []):
        url = infobox.get("id") or next(
            (item.get("url") for item in infobox.get("urls", []) if item.get("url")),
            "",
        )
        content = (infobox.get("content") or "").strip()
        if not url or not content:
            continue
        results.append(
            {
                "url": url,
                "title": infobox.get("infobox")
                or infobox.get("title")
                or urlparse(url).path.rsplit("/", 1)[-1].replace("_", " "),
                "content": content,
                "score": infobox.get("score", 0),
                "engines": infobox.get("engines", [infobox.get("engine", "wikipedia")]),
                "parsed_url": infobox.get("parsed_url"),
                "positions": infobox.get("positions", []),
            }
        )

    relevant = web_search_helper.keep_relevant(query, results)
    filtered = web_search_helper.filter_and_rank(relevant)
    if not filtered:
        writelog("No usable web results, trying news search", "warning")
        news = web_search_helper.search_news(query)
        filtered = web_search_helper.filter_and_rank(news) or relevant[:3] or news[:3]
    if not filtered:
        # Say so instead of passing unrelated pages to the model.
        return "No results found that match this search."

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