from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from log_config import writelog
from .tools import Tool

async def location_execute(args):
    location_name = args.get("location_name")
    writelog(f"Getting location for: {location_name}", "info")
    geolocator = Nominatim(user_agent="AI Tools", timeout=10)
    geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)
    location = geocode(location_name)
    if location:
        writelog(f"Location found for: {location_name}", "info")
        return {"latitude": location.latitude, "longitude": location.longitude}
    else:
        writelog(f"Location not found: {location_name}", "error")
        raise ValueError(f"Could not find location: {location_name}")
    
location_tool = Tool(
    name="get_location",
    description="Get the latitude and longitude of a location.",
    input_schema={
        "type": "object",
        "properties": {
            "location_name": {
                "type": "string",
                "description": "The name of the location to geocode."
            }
        },
        "required": ["location_name"]
    },
    execute=location_execute,
    instruction="Provide the coordinates clearly (latitude and longitude) in a human friendly way.",
    example='User: "What are the coordinates of the Eiffel Tower?" → <call:get_location location_name="Eiffel Tower"/>',
    format_output=lambda r: f"Latitude: {r.get('latitude')}, Longitude: {r.get('longitude')}" if isinstance(r, dict) else str(r)
)