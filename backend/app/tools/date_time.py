from datetime import datetime
from zoneinfo import ZoneInfo # Standard library in 3.9+
from timezonefinder import TimezoneFinder
from log_config import writelog
from .tools import Tool

async def date_time_execute(args):
    location = args.get("location")
    # Set a default 'now' to prevent UnboundLocalError
    now = datetime.now() 
    
    if location:
        writelog(f"Getting datetime for location: {location}", "info")
        try:
            # Import location_execute here to avoid circular import
            from .location import location_execute
            loc_result = await location_execute({"location_name": location})
            lat, lon = loc_result["latitude"], loc_result["longitude"]
            tf = TimezoneFinder()
            tz_name = tf.timezone_at(lng=lon, lat=lat)
            
            if tz_name:
                # Use ZoneInfo to get the actual time in that region
                now = datetime.now(ZoneInfo(tz_name))
                writelog(f"Current time in {location} ({tz_name}): {now.strftime('%Y-%m-%d %H:%M:%S')}", "info")
            else:
                writelog(f"Could not find timezone for coordinates: {lat}, {lon}", "warning")
        except Exception as e:
            writelog(f"Error getting timezone for location '{location}': {e}", "error")        
    else:
        writelog("Getting current local time", "info")
        now = datetime.now()

    date_time = now.strftime("%Y-%m-%d %H:%M:%S")
    writelog(f"Current datetime: {date_time}", "info")
    return {"datetime": date_time}

def datetime_instruction(user_query: str) -> str:
    q = user_query.lower()
    if "time" in q and "date" not in q:
        return "Respond with only the current time in a human friendly way."
    if "date" in q and "time" not in q:
        return "Respond with only today's date in a human friendly way."
    return "Respond with both date and time in a human friendly way."

date_time_tool = Tool(
    name="get_datetime",
    description="Get the current date and time for a location or local time if no location is provided.",
    input_schema={
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "The name of the location to get the date and time for. If not provided, returns local time."
            }
        },
        "required": []
    },
    execute=date_time_execute,
    instruction=datetime_instruction,
    example='User: "What time is it in Tokyo?" → <call:get_datetime location="Tokyo"/>',
    format_output=lambda r: f"Current datetime: {r.get('datetime', r)}" if isinstance(r, dict) else f"Current datetime: {r}"
)
