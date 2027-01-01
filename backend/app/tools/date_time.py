import re
from datetime import datetime
from zoneinfo import ZoneInfo # Standard library in 3.9+
from timezonefinder import TimezoneFinder
from log_config import writelog
from .tools import Tool

def readable_time(moment: datetime) -> str:
    """Ready to read out, because small models make mistakes converting 24-hour time."""
    return moment.strftime("%I:%M %p on %A, %B %d, %Y").lstrip("0")

_NOW = r"(?:\s+(?:right now|now|today|currently|at the moment|please))*"
_TIME_QUESTION = re.compile(
    r"(?:please\s+|can you\s+|could you\s+)*"
    r"(?:what(?:['\u2019]?s| is)?(?: the)?(?: current| exact| local)? (?:time|date|day)(?: and (?:time|date))?(?: (?:is it|it is|is))?"
    r"|(?:tell|give) me the (?:current |local )?(?:time|date)"
    r"|(?:what(?:['\u2019]?s| is) )?today['\u2019]?s date|(?:the )?(?:current )?(?:time|date)(?= (?:in|now|right)\b)|current (?:time|date))"
    + _NOW + r"(?:\s+(?:in|at)\s+(?P<place>[^\d?!]+?))?" + _NOW + r"\s*[?.!]*",
    re.IGNORECASE,
)

def time_question_args(user_input: str) -> dict | None:
    """Return get_datetime arguments if the message is only a time or date question.

    Small models often ask for a location or invent a time instead of calling
    the tool, so chat_loop answers these messages without the model. Anything
    less clear returns None and is left to the model.
    """
    match = _TIME_QUESTION.fullmatch(user_input.strip())
    if not match:
        return None
    place = (match.group("place") or "").strip(" .,")
    if re.search(r"\b(?:and|or)\b|&", place):
        return None  # several places need several calls
    return {"location": place} if place else {}

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
         "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}
_ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
             "nine": "ninth", "twelve": "twelfth", "twenty": "twentieth", "thirty": "thirtieth"}

def _words(number: int) -> str:
    """Spell out 0 to 59 for speech."""
    if number < 20:
        return _ONES[number]
    tens, ones = divmod(number, 10)
    return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")

def _ordinal(number: int) -> str:
    head, dash, last = _words(number).rpartition("-")
    return head + dash + _ORDINALS.get(last, last + "th")

def time_reply(user_input: str, args: dict, result) -> tuple[str, str]:
    """Write the chat text and the spoken text for a plain time or date question."""
    place = args.get("location", "")
    if place.islower():
        place = place.title()
    if not isinstance(result, dict):
        text = f"I could not look up the time for {place}. Please check the place name and try again."
        return text, text

    now = datetime.fromisoformat(result["iso"])
    where = f" in {place}" if place else ""
    clock = now.strftime("%I:%M %p").lstrip("0")
    date = f"{now:%A, %B} {now.day}, {now.year}"
    minutes = f" {'oh ' if now.minute < 10 else ''}{_words(now.minute)}" if now.minute else ""
    spoken_clock = f"{_words(now.hour % 12 or 12)}{minutes} {now:%p}"
    spoken_date = f"{now:%A, %B} {_ordinal(now.day)}"

    # Look at the question only, so a place name cannot count as "day" or "time".
    question = re.split(r"\b(?:in|at)\b", user_input.lower())[0]
    asks_date = bool(re.search(r"\b(?:date|day)\b", question))
    if asks_date and "time" not in question:
        return f"It's **{date}**{where}.", f"It's {spoken_date}{where}."
    return f"It's **{clock}**{where}, {date}.", f"It's {spoken_clock}{where}, on {spoken_date}."

async def date_time_execute(args):
    location = args.get("location")
    # Models sometimes send the word "null" instead of leaving the value out.
    if str(location).strip().lower() in {"", "none", "null"}:
        location = None

    if location:
        writelog(f"Getting datetime for location: {location}", "info")
        # Import location_execute here to avoid circular import
        from .location import location_execute
        # An unknown place raises an error, which the model passes on to the user.
        # Never fall back to local time here: it would be a wrong answer.
        loc_result = await location_execute({"location_name": location})
        lat, lon = loc_result["latitude"], loc_result["longitude"]
        tz_name = TimezoneFinder().timezone_at(lng=lon, lat=lat)
        if not tz_name:
            raise ValueError(f"Could not find the timezone for: {location}")
        now = datetime.now(ZoneInfo(tz_name))
        place = f"{location} ({tz_name})"
    else:
        writelog("Getting current local time", "info")
        now = datetime.now()
        place = "the user's location"

    date_time = readable_time(now)
    writelog(f"Current datetime for {place}: {date_time}", "info")
    return {"datetime": date_time, "place": place, "iso": now.isoformat()}

def format_datetime(result):
    if not isinstance(result, dict):
        return str(result)  # an error message from the executor
    return f"Current time for {result['place']}: {result['datetime']}. Use this time exactly as written."

def datetime_instruction(user_query: str) -> str:
    q = user_query.lower()
    if "time" in q and "date" not in q:
        return "Respond with only the current time in a human friendly way."
    if "date" in q and "time" not in q:
        return "Respond with only today's date in a human friendly way."
    return "Respond with both date and time in a human friendly way."

date_time_tool = Tool(
    name="get_datetime",
    description=(
        "Get the current date and time. You do not know the current time, so always call this tool when asked. "
        "If the user does not name a place, call it without a location to get their local time."
    ),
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
    format_output=format_datetime
)
