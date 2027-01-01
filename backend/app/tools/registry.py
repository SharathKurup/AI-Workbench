from .location import location_tool, location_execute
from .date_time import date_time_tool, date_time_execute
from .weather import weather_tool, weather_execute
from .news import news_tool, news_execute
from .web_search import web_search_tool, websearch_execute
from .file_io import file_io_tool, file_io_execute
from .route import route_tool, route_execute
from constants import config

# Single source of truth for all tools
# TOOLS = [location_tool, date_time_tool, weather_tool, news_tool, web_search_tool, file_io_tool]

# Maps tool name to (execute_function, tool_object)
TOOL_REGISTRY = {
    tool.name: (execute_fn, tool)
    for tool, execute_fn in [
        (location_tool, location_execute),
        (date_time_tool, date_time_execute),
        (weather_tool, weather_execute),
        (news_tool, news_execute),
        (web_search_tool, websearch_execute),
        (file_io_tool, file_io_execute),
        # Needs a local route server, so it is offered only when one is set up.
        *([(route_tool, route_execute)] if config.OSRM_BASE_URL else []),
    ]
}

# Derive TOOLS from the registry — no duplication
TOOLS = [tool for _, tool in TOOL_REGISTRY.values()]


def get_tool_schemas():
    """Describe the tools for the model. Ollama and OpenAI use the same format."""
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
