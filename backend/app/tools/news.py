from log_config import writelog
from .tools import Tool
from .helpers.request_helper import NewsRequest
from .helpers.web_search_helper import get_domain, search_news

async def news_execute(args):
    topic = args.get("topic")
    writelog(f"Executing news tool for topic: {topic}", "info")
    try:
        news_data = get_news(topic)
        writelog(f"News data retrieved for topic: {topic}", "info")
        return news_data
    except Exception as e:
        writelog(f"Error executing news tool: {str(e)}", "error")
        raise ValueError(f"Error fetching news data: {str(e)}")

def get_news(topic):
    writelog(f"Fetching news for topic: {topic}", "info")
    articles = []
    try:
        response = NewsRequest(topic).execute_request()
        articles = response.json().get("articles", [])
        writelog(f"NewsAPI returned {len(articles)} articles for topic: {topic}", "info")
    except Exception as e:
        # The error text can contain the request URL, which includes the API key.
        writelog(f"NewsAPI request failed: {type(e).__name__}", "warning")

    if not articles:
        # NewsAPI only matches headlines, so longer topics often find nothing.
        writelog(f"Trying SearXNG news for topic: {topic}", "info")
        articles = [
            {
                "source": {"name": get_domain(item)},
                "title": item.get("title"),
                "description": item.get("content"),
                "url": item.get("url"),
            }
            for item in search_news(topic, time_range="month")[:5]
        ]
    return process_news({"articles": articles})

def process_news(response):
    results = []
    articles = response.get("articles", [])
    if not articles:
        return "No news articles found for this topic."
    for article in articles:
        result = {
            "source": article.get("source", {}).get("name"),
            "author": article.get("author"),
            "title": article.get("title"),
            "description": article.get("description"),
            "url": article.get("url")
        }
        results.append(result)
    return results

news_tool = Tool(
    name="get_news",
    description="Get the latest news articles on a given topic.",
    input_schema={
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "description": "The topic to search news for."
            }
        },
        "required": ["topic"]
    },
    execute=news_execute,
    instruction=(
        "Present each headline as a numbered list. For every item, you MUST include "
        "on a new line directly below the title: 'Link: ' followed by the exact URL "
        "copied character-for-character from the tool output. Do not paraphrase, "
        "shorten, or omit any URL — a headline without its link is an incomplete answer."
    ),
    example='User: "What are the latest news on climate change?" → <call:get_news topic="climate change"/>',
    format_output=lambda r: "\n\n".join([
        f"[{i+1}] {item.get('title', 'N/A')}\n"
        f"Source: {item.get('source', 'N/A')}\n"
        f"Description: {item.get('description', 'N/A')}\n"
        f"Link: {item.get('url', 'N/A')}"
        for i, item in enumerate(r)
    ]) if isinstance(r, list) else str(r) or "No news found."
)