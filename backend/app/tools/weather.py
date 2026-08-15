import pandas as pd
import json
from log_config import writelog
from .tools import Tool
from timezonefinder import TimezoneFinder
from geopy.geocoders import Nominatim
from zoneinfo import ZoneInfo
from .helpers.request_helper import WeatherRequest

def get_timezone_for_city(city):
    """Dynamically get timezone for a given city."""
    try:
        geolocator = Nominatim(user_agent="weather_app")
        location = geolocator.geocode(city, timeout=5)
        if location:
            tf = TimezoneFinder()
            tz = tf.timezone_at(lat=location.latitude, lng=location.longitude)
            if tz:
                writelog(f"Timezone for {city}: {tz}", "info")
                return tz
        writelog(f"Could not determine timezone for {city}, using UTC", "warning")
        return "UTC"
    except Exception as e:
        writelog(f"Error getting timezone for {city}: {str(e)}", "warning")
        return "UTC"

async def weather_execute(args):
    city = args.get("city")
    days = int(args.get("days", 1) or 1)
    writelog(f"Executing weather tool for city: {city}, days: {days}", "info")
    try:
        weather_data = get_weather(city, days=days)
        writelog(f"Weather data retrieved for city: {city}", "info")
        return weather_data
    except Exception as e:
        writelog(f"Error executing weather tool: {str(e)}", "error")
        raise ValueError(f"Error fetching weather data: {str(e)}")

def get_weather(city, days=1):
    days = int(days or 1)
    if days < 1:
        days = 1
    writelog(f"Fetching weather data for {city}...","info")
    _request = WeatherRequest(city, days=days)
    response = _request.execute_request()
    if response.status_code == 200:
        writelog("Weather data fetched successfully.","info")
        response = process_weather(response.json(), city, days=days)
        return response
    else:
        writelog(f"Failed to fetch weather data. Status code: {response.status_code}", "error")
        return f"Failed to fetch weather data. Status code: {response.status_code}"

def process_weather(response, city, days=1):
    days = int(days or 1)
    if days < 1:
        days = 1
    writelog("Formatting weather data...","info")
    tz_name = get_timezone_for_city(city)
    writelog(f"Using timezone: {tz_name} for city: {city}", "info")
    data = response["timelines"]["hourly"]
    rows = []
    for item in data:
        row = {
            "time": item["time"],
            **item["values"]
        }
        rows.append(row)

    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"])
    # Check if datetime is already tz-aware, if so convert directly, otherwise localize first
    if df["time"].dt.tz is None:
        df["time"] = df["time"].dt.tz_localize("UTC").dt.tz_convert(ZoneInfo(tz_name))
    else:
        df["time"] = df["time"].dt.tz_convert(ZoneInfo(tz_name))
    df["date"] = df["time"].dt.date
    df["hour"] = df["time"].dt.hour
    if days > 1:
        unique_dates = sorted(df["date"].unique())[:days]
        df = df[df["date"].isin(unique_dates)]
    else:
        today = pd.to_datetime("today").date()
        if today in df["date"].values:
            df = df[df["date"] == today]
        else:
            unique_dates = sorted(df["date"].unique())[:1]
            df = df[df["date"].isin(unique_dates)]
    writelog("Weather data formatted into DataFrame.","info")
    group_df =df.groupby("date").agg({
        "temperature": ["min", "max", "mean"],
        "rainAccumulation": "sum",
        "humidity": "mean"
    })

    #flatten
    group_df.columns = ["_".join(col) for col in group_df.columns]

    #rename columns
    group_df.rename(columns={
        "temperature_min": "temperature_min_c",
        "temperature_max": "temperature_max_c",
        "temperature_mean": "temperature_mean_c",
        "rainAccumulation_sum": "total_rain",
        "humidity_mean": "avg_humidity"
    }, inplace=True)

    group_df["temperature_min_f"] = group_df["temperature_min_c"] * 9/5 + 32
    group_df["temperature_max_f"] = group_df["temperature_max_c"] * 9/5 + 32
    group_df["temperature_mean_f"] = group_df["temperature_mean_c"] * 9/5 + 32
    writelog("Final weather data prepared.","info")
    json_result = json.dumps(group_df.reset_index().to_dict(orient="records"), indent=2, default=str)
    return json_result

weather_tool = Tool(
    name="get_weather",
    description="Get weather information for a given city.",
    input_schema={
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "The name of the city to get weather information for."
            },
            "days": {
                "type": "integer",
                "description": "Number of days of weather data to return. Use 1 for today only."
            }
        },
        "required": ["city"]
    },
    execute=weather_execute,
    instruction="Summarize the weather in a friendly way. Highlight temperature trends, rain, and overall comfort. Explain the current and future predictions in a human friendly way.",
    example='User: "What is the weather like in New York City for the next week?" → <call:get_weather city="New York City"/>',
    format_output=lambda r: f"Weather summary: {r.get('summary', r)}" if isinstance(r, dict) else f"Weather summary: {r}"
)
