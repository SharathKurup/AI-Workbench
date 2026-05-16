from constants import config
import requests
import pandas as pd
import json
from log_config import writelog
from .tools import Tool

async def weather_execute(args):
    city = args.get("city")
    writelog(f"Executing weather tool for city: {city}", "info")
    try:
        weather_data = get_weather(city)
        writelog(f"Weather data retrieved for city: {city}", "info")
        return weather_data
    except Exception as e:
        writelog(f"Error executing weather tool: {str(e)}", "error")
        raise ValueError(f"Error fetching weather data: {str(e)}")

def get_weather(city):
    writelog(f"Fetching weather data for {city}...","info")
    url = f"{config.TOMORROW_BASE_URL}?location={city}&timesteps=1h&apikey={config.TOMORROW_API_KEY}"
    headers = {
        "accept-encoding": "deflate, gzip, br",
        "accept": "application/json"
    }
    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        writelog("Weather data fetched successfully.","info")
        response = process_weather(response.json())
        # prompt = f"The weather data for {city} is:\n{response}\n\n This weather is for one week. Please summarize this for the user in a friendly way."
        return response
    else:
        writelog(f"Failed to fetch weather data. Status code: {response.status_code}", "error")
        return f"Failed to fetch weather data. Status code: {response.status_code}"

def process_weather(response):
    writelog("Formatting weather data...","info")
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
    df["time"] = df["time"].dt.tz_convert("Asia/Kolkata")
    df["date"] = df["time"].dt.date
    df["hour"] = df["time"].dt.hour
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
        "rainAccumulation_sum": "total_rain",
        "humidity_mean": "avg_humidity"
    }, inplace=True)
    # print(json.dumps(group_df.reset_index().to_dict(orient="records"), indent=2, default=str))
    writelog("Final weather data prepared.","info")
    # writelog(f"Weather data JSON: {group_df}", "info")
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
            }
        },
        "required": ["city"]
    },
    execute=weather_execute,
    instruction="Summarize the weather in a friendly way. Highlight temperature trends, rain, and overall comfort. Explain the current and future predictions in a human friendly way.",
    example='User: "What is the weather like in New York City for the next week?" → <call:get_weather city="New York City"/>',
    format_output=lambda r: f"Weather summary: {r.get('summary', r)}" if isinstance(r, dict) else f"Weather summary: {r}"
)
