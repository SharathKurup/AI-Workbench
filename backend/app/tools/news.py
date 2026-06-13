from log_config import writelog
from .tools import Tool
from .helpers.request_helper import NewsRequest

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
    _request = NewsRequest(topic)
    response = _request.execute_request()

    if response.status_code == 200:
        writelog(f"Received news data for topic: {topic}", "info")
        response = process_news(response.json())
        return response
    else:
        writelog(f"Failed to fetch news data. Status code: {response.status_code}", "error")
        return f"Failed to fetch news data. Status code: {response.status_code}"

def process_news(response):
    results = []
    articles = response.get("articles", [])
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
    instruction='Summarize the news concisely and display the link/url in a human friendly way.',
    example='User: "What are the latest news on climate change?" → <call:get_news topic="climate change"/>',
    format_output=lambda r: "\n\n".join([
        f"Title: {item.get('title', 'N/A')}\n"
        f"Source: {item.get('source', 'N/A')}\n"
        f"Author: {item.get('author', 'N/A')}\n"
        f"Description: {item.get('description', 'N/A')}\n"
        f"URL: {item.get('url', 'N/A')}"
        for item in r
    ]) if isinstance(r, list) else str(r) or "No news found."
)