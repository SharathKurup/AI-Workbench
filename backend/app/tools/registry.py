from .location import location_tool, location_execute
from .date_time import date_time_tool, date_time_execute
from .weather import weather_tool, weather_execute
from .news import news_tool, news_execute
from .web_search import web_search_tool, websearch_execute

# Single source of truth for all tools
TOOLS = [location_tool, date_time_tool, weather_tool, news_tool, web_search_tool]

# Maps tool name to (execute_function, tool_object)
TOOL_REGISTRY = {
    tool.name: (execute_fn, tool)
    for tool, execute_fn in [
        (location_tool, location_execute),
        (date_time_tool, date_time_execute),
        (weather_tool, weather_execute),
        (news_tool, news_execute),
        (web_search_tool, websearch_execute)
    ]
}


def get_ollama_tools():
    """Convert Tool objects to Ollama-compatible tool definitions"""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema,
            },
        }
        for tool in TOOLS
    ]
