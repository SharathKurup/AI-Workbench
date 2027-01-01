"""Notices route details that the model made up, and a scenic route nobody asked for.

Asking the model not to guess is not enough: it can say "I have run the
calculation" without calling a tool. So compare its numbers with the ones it
was given.
"""
import re

ROUTE_CORRECTION = (
    "Your last reply gave distances, times or directions that no tool gave you, so they are guesses. "
    "Call get_route now, with every place the user wants to pass through in `via`, and with directions=true "
    "if they want directions. If it cannot find a place, tell the user that and do not estimate."
)
ROUTE_WARNING = (
    "**Note:** these route details did not come from the route tool, so they may be wrong."
)

ROUTE_QUESTION = re.compile(
    r"\bvia\b|\broutes?\b|\bhow far\b|\bdistance\b|\bdirections\b"
    r"|\b(?:rid(?:e|er|ing)|driv(?:e|ing)|trip|travel|go|going|reach|road)\b[^\n]*\b(?:to|from|through)\b",
    re.IGNORECASE,
)
# The route tool has no roads for these.
OTHER_TRAVEL = re.compile(
    r"\b(?:cycl(?:e|ing|ist)|bicycles?|walk(?:ing)?|trek(?:king)?|hik(?:e|ing)|trains?|flights?|fly(?:ing)?|metro|ferry)\b",
    re.IGNORECASE,
)
SHORT_YES = re.compile(
    r"\W*(?:yes|yeah|yep|ok|okay|sure|please|go ahead|do it|haan?|continue)\b[^\n]{0,25}", re.IGNORECASE)
ON_THE_ROAD = re.compile(r"\b(?:roads?|routes?|highways?|drive|driving|rid(?:e|ing)|NH\s?\d+|toll)\b", re.IGNORECASE)
KM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:\\text\s*\{\s*)?(?:km|kms|kilomet(?:er|re)s?)\b(?!\s*(?:/|per\b|an hour))", re.IGNORECASE)
DIRECTIONS = re.compile(r"\b(?:step-by-step|turn-by-turn|directions)\b", re.IGNORECASE)
SCENIC = re.compile(
    r"\b(?:scenic|scenery|beautiful|picturesque|pretty|lovely|quiet|peaceful|fun|nature|natural|green(?:ery)?|views?"
    r"|forests?|jungle|hills?|hilly|mountains?|ghats?|lakes?|rivers?|coast(?:al)?|sea|beach(?:es)?"
    r"|twist(?:y|ies)|curv(?:y|es)|winding|back ?roads?|less traffic|enjoy(?:able)?)\b", re.IGNORECASE)
LIST_ITEM = re.compile(r"^\s*(?:\d+\.|[-*])\s+\S", re.MULTILINE)


def _km(text: str) -> set[int]:
    return {round(float(number.replace(",", ""))) for number in KM.findall(text)}


def _asks_for_route(messages: list) -> bool:
    """True if the last message is about a road route, or agrees to an offer of one."""
    question = messages[-1]["content"]
    if OTHER_TRAVEL.search(question):
        return False
    if SHORT_YES.fullmatch(question):
        offer = next((m["content"] for m in reversed(messages[:-1]) if m["role"] == "assistant"), "")
        return bool(ROUTE_QUESTION.search(offer[-300:]))
    return bool(ROUTE_QUESTION.search(question))


def guesses_route(messages: list, tool_results: list, reply: str) -> bool:
    """True if the reply has distances or directions that it was not given.

    `messages` ends with the user's question. Call this only when the route tool
    gave no route during the request.
    """
    if not _asks_for_route(messages) or not ON_THE_ROAD.search(reply):
        return False
    if DIRECTIONS.search(reply) and len(LIST_ITEM.findall(reply)) >= 3:
        return True
    known = set().union(*(_km(m["content"]) for m in messages + tool_results if m["role"] != "system" or m in tool_results))
    return any(all(abs(km - other) > 1 for other in known) for km in _km(reply))


def asks_for_scenic(messages: list) -> bool:
    """True if the user asked for a scenic route, now or earlier in the chat.

    gemma4:e4b chose the scenic route in 3 of 4 tests in which nobody asked for it.
    """
    return any(m["role"] == "user" and SCENIC.search(m["content"]) for m in messages)
