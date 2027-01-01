import re
from log_config import writelog
from urllib.parse import urlparse, unquote
from .request_helper import WebSearchRequest

'''
1. score is already a composite rank SearXNG computes score based on positions across engines — Wikipedia got score: 3 
because it was position 2 in DuckDuckGo and position 1 in Google. 
2. positions array is valuable [2, 1] means result appeared at position 2 in first engine and position 1 in second. 
Lower average position = more relevant. 
'''

BLOCKLIST = {
    "reddit.com", "quora.com", "pinterest.com",
    "facebook.com", "twitter.com", "x.com",
    "instagram.com", "tiktok.com", "youtube.com",
    "wsj.com", "ft.com", "bloomberg.com", "nytimes.com",
    "buzzfeed.com", "answers.com",
}

ALLOWLIST_BOOST = {
    "wikipedia.org", "britannica.com",
    "github.com", "stackoverflow.com",
    "docs.python.org", "developer.mozilla.org",
    "who.int", "cdc.gov", "nasa.gov", "ibm.com",
    "microsoft.com",
}

# Words that say little about the topic of a search.
STOPWORDS = set(
    "a an the of in on at to for from by with and or is are was were what which who where when how why "
    "do does did can i me my give get find show tell some any about list best top "
    "latest recent new news current today".split()
)
MIN_RELEVANCE = 0.5

def topic_words(text: str) -> set:
    """Return the main words, cut to 5 letters so "India" also matches "Indian"."""
    words = re.findall(r"\w+", text.lower().replace("_", " "))
    return {word[:5] for word in words if word not in STOPWORDS}

def keep_relevant(query: str, results: list) -> list:
    """Drop results that share fewer than half of the search's main words.

    A search engine that is blocking us can still answer with unrelated pages.
    This is a rough word match: it does not understand meaning.
    """
    wanted = topic_words(query)
    if not wanted:
        return results
    kept = []
    for result in results:
        text = " ".join(str(result.get(key) or "") for key in ("title", "content"))
        found = topic_words(f"{text} {unquote(result.get('url') or '')}")
        if len(wanted & found) / len(wanted) >= MIN_RELEVANCE:
            kept.append(result)
    writelog(f"Relevant to '{query}': {len(kept)} of {len(results)} results", "info")
    return kept

def search_news(query: str, time_range: str | None = None) -> list:
    """Search SearXNG's news category. Returns only relevant results, or []."""
    try:
        response = WebSearchRequest(query, category="news", time_range=time_range).execute_request()
        return keep_relevant(query, response.json().get("results", []))
    except Exception as e:
        writelog(f"News search failed: {e}", "warning")
        return []

def filter_and_rank(results: list) -> list:
    seen_domains = set()
    filtered = []

    for result in results:
        domain = get_domain(result)
        url = result.get("url", "")
        content = result.get("content", "")

        if any(domain == blocked or domain.endswith(f".{blocked}") for blocked in BLOCKLIST):
            writelog(f"Blocked domain skipped: {domain}", "info")
            continue  # Skip blocked domains

        if domain in seen_domains:
            writelog(f"Duplicate domain skipped: {domain}", "info")
            continue # Skip duplicate domains

        if not content or len(content) < 50:
            writelog(f"Low quality snippet skipped: {url}", "info")
            continue  # Skip results with insufficient content

        seen_domains.add(domain)

        score = result.get("score", 0)
        engines = len(result.get("engines", []))
        adjusted_score = score

        if any(domain == allowed or domain.endswith(f".{allowed}") for allowed in ALLOWLIST_BOOST):
            adjusted_score += 0.5  # Boost score for allowlisted domains
            writelog(f"Boosted score for allowlisted domain: {domain}", "info")

        adjusted_score += (engines - 1) * 0.1 # Boost for multiple engines

        avg_pos = avg_position(result)
        if avg_pos < 3:
            adjusted_score += 0.2 # Slight boost for lower average position

        result["adjusted_score"] = adjusted_score
        result["domain"] = domain
        filtered.append(result)

    # Re-rank by adjusted score
    filtered.sort(key=lambda x: x["adjusted_score"], reverse=True)

    writelog(f"Filtered {len(results)} → {len(filtered)} results", "info")
    for r in filtered:
        writelog(f"  [{r['adjusted_score']}] {r['domain']} — {r['url'][:60]}", "info")

    return filtered

def avg_position(result: dict)->float:
    """Lower average position = appeared higher in search results"""
    positions = result.get("positions", [])
    if not positions:
        return 999
    return sum(positions) / len(positions)

def get_domain(result: dict)-> str:
    """Extract domain from parsed_url — already done by SearXNG"""
    try:
        parsed_url = result.get("parsed_url")
        if parsed_url and len(parsed_url) > 1:
            return parsed_url[1].replace("www.", "")
        return urlparse(result.get("url", "")).netloc.replace("www.", "")
    except (KeyError, IndexError):
        return ""


def select_sources(filtered: list, top_n: int = 3) -> list:
    """Select top N results after filtering"""
    if not filtered:
        return []

    # Always take top 2
    selected = filtered[:2]

    # Add position 3 if available — already re-ranked, no need for random
    if len(filtered) > 2:
        selected.append(filtered[2])

    writelog(f"Selected {len(selected)} sources to scrape", "info")
    return selected[:top_n]