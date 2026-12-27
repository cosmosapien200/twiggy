"""Speech to text and back, by Sarvam. Used when someone talks to Genie."""

import logging
import re
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from typing import Any
from uuid import UUID

import httpx2

from app.core import clock
from app.core.config import settings
from app.core.errors import InvalidInputError, TooManyRequestsError, UnavailableError
from app.genie.numbers import say_numbers

logger = logging.getLogger(__name__)

SARVAM = "https://api.sarvam.ai"
TIMEOUT_SECONDS = 20
MAX_AUDIO_BYTES = 1_000_000  # 28 seconds of WAV, the longest that the web app sends, is 0.9 MB
AUDIO_TYPES = {
    "audio/webm": "webm",  # the first three are what browsers record
    "audio/mp4": "m4a",
    "audio/ogg": "ogg",
    "audio/wav": "wav",  # what the web app makes when the user talks hands-free
}
# The web app plays it slower to make it deeper (genie-voice.ts), so it is made faster.
VOICE = "mukul_hi_suspense"
PACE = 1.42

# Speaking costs about ₹2 for 1,000 characters, so a reply is cut short. A bill never is.
MAX_WORDS = 500  # characters
MAX_BILL_LINES = 8

UNAVAILABLE = "Voice isn't working right now. You can still type to Genie."
UNHEARD = "Genie didn't hear anything. Try again, a little closer to the microphone."

SCRIPTS = {"hi": re.compile(r"[\u0900-\u097f]"), "ta": re.compile(r"[\u0b80-\u0bff]")}
EXPRESSION = {"en": 0.9, "hi": 1.0, "ta": 0.6}  # up to 1. At 1, Tamil sounds overdone
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")
# An order's id, or only the start of it, as Genie sometimes writes it.
ORDER_ID = re.compile(
    r"\b(?=[0-9a-f]*\d)[0-9a-f]{8}(?:(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?\b…?",
    re.IGNORECASE,
)
CLAUSE_END = re.compile(r"[,;]\s+|\s+[-–—]\s+|\s*\n\s*")
SYMBOLS = re.compile(r"[*_#`|\U0001f000-\U0001faff\u2600-\u27bf\ufe0f]")


class Allowance:
    """How often people may use something that costs money.

    It is kept in memory, so a restart clears it. The live site runs only one copy of the app.
    """

    def __init__(self, a_minute: int, a_day: int, site_a_day: int) -> None:
        self.a_minute = a_minute
        self.a_day = a_day
        self.site_a_day = site_a_day
        self.uses: deque[tuple[datetime, UUID]] = deque()  # of the last day, oldest first

    def take(self, user_id: UUID) -> None:
        now = clock.now()
        while self.uses and self.uses[0][0] <= now - timedelta(days=1):
            self.uses.popleft()
        mine = [at for at, who in self.uses if who == user_id]
        if len(self.uses) >= self.site_a_day or len(mine) >= self.a_day:
            raise TooManyRequestsError(
                "Voice has reached its limit for today. You can still type to Genie."
            )
        if sum(at > now - timedelta(minutes=1) for at in mine) >= self.a_minute:
            raise TooManyRequestsError("You're talking to Genie too often. Try again in a minute")
        self.uses.append((now, user_id))


# Hands-free, people say many short things.
listening = Allowance(a_minute=15, a_day=50, site_a_day=150)
speaking = Allowance(a_minute=15, a_day=50, site_a_day=150)


async def transcribe(user_id: UUID, audio: bytes, content_type: str) -> str:
    """What was said. Hindi words come in Devanagari, English ones in English, numbers in digits."""
    # Browsers add the codec, as in "audio/webm;codecs=opus", and Sarvam refuses that.
    media_type = content_type.split(";")[0].strip().lower()
    if media_type not in AUDIO_TYPES:
        raise InvalidInputError("This kind of recording isn't supported")
    if len(audio) > MAX_AUDIO_BYTES:
        raise InvalidInputError("This recording is too long. Keep it under 30 seconds")
    if not audio:
        raise InvalidInputError(UNHEARD)
    client = connect()
    listening.take(user_id)
    response = await _post(
        client,
        "/speech-to-text",
        files={"file": (f"speech.{AUDIO_TYPES[media_type]}", audio, media_type)},
        # The language must be detected: told to expect Hindi, Sarvam heard "No" as "9".
        data={"model": "saaras:v4", "mode": "codemix", "language_code": "unknown"},
    )
    if response.status_code == 400:  # cut off, too long or not really audio
        raise InvalidInputError("Genie couldn't use that recording. Please try again.")
    _check(response)
    if text := (response.json().get("transcript") or "").strip():
        return text
    raise InvalidInputError(UNHEARD)


async def speak(user_id: UUID, text: str, language: str) -> bytes:
    """The text as an MP3, in the language from write_speech."""
    client = connect()
    speaking.take(user_id)
    response = await _post(
        client,
        "/text-to-speech/stream",
        json={
            "text": text,
            "model": "bulbul:v4-flash",
            "speaker": VOICE,
            "pace": PACE,
            "temperature": EXPRESSION[language],
            "language_code": f"{language}-IN",
            "output_audio_codec": "mp3",
        },
    )
    _check(response)
    return response.content


def write_speech(
    said: str, items: Sequence[Mapping[str, Any]], *, hands_free: bool = False
) -> tuple[str, str]:
    """What to say aloud for a reply, and in which language: en, hi or ta.

    A bill is described by this code from the real one, so what the user agrees to is never just
    the model's words. Genie's words after a bill repeat it, so they stay on the screen.
    said is the user's message. Hands-free, a short yes isn't enough to order (guard.py), so the
    user is told what to say.
    """
    words: list[str] = []
    bill = None
    has_order = any(item["type"] == "order" for item in items)
    for item in items:
        match item["type"]:
            case "bill" if not has_order:  # or else the user has already agreed to it
                bill = item["bill"]
            case "text" if bill is None:
                words.append(item["text"])
            case "question":
                words.append(f"{item['question']} {', '.join(item['answers'])}.")
            case "error":
                words.append(item["message"])
    sentences = SENTENCE_END.split(SYMBOLS.sub("", " ".join(words)))
    reply = " ".join(" ".join(map(_leave_out_ids, sentences)).split())
    if len(reply) > MAX_WORDS:
        reply = reply[:MAX_WORDS].rsplit(" ", 1)[0]
    # The voice must fit what it reads. Genie sometimes answers in English letters, though, and that
    # must still sound like the user's language.
    language = find_language(reply) or find_language(said) or "en"
    if bill is not None:
        reply = f"{reply} {_describe_bill(bill, PHRASES[language], hands_free)}".strip()
    elif has_order:
        reply = f"{PHRASES[language].ordered} {reply}".strip()
    # The voice only pauses properly at a line break. After a full stop it hurries on.
    return SENTENCE_END.sub("\n\n", say_numbers(reply)), language


def _leave_out_ids(words: str) -> str:
    """The words without order ids, which stay on the screen but mean nothing when heard.

    A part that ends in an id, such as "Your order ID is …", was only there to give it.
    """
    if not ORDER_ID.search(words):
        return words
    words = re.sub(r"\([^()]*\)", lambda part: "" if ORDER_ID.search(part[0]) else part[0], words)
    kept = []
    for clause in CLAUSE_END.split(words):
        after_id = ORDER_ID.split(clause)[-1]
        if any(letter.isalnum() for letter in after_id):
            kept.append(ORDER_ID.sub("", clause))
    return ", ".join(kept)


def find_language(text: str) -> str | None:
    """By its script, which works because the speech to text writes each language in its own."""
    return next((name for name, script in SCRIPTS.items() if script.search(text)), None)


@dataclass(frozen=True)
class Phrases:
    """What Genie's voice says about bills and orders in one language."""

    hello: str
    bill: str
    raised: str
    over: str
    more: str
    ask: str
    ask_hands_free: str
    ordered: str


# The dishes come before the restaurant. Restaurant names end in numbers, so "from Chaat Hub 1,
# 2 Dosas" would sound like one or two dosas.
PHRASES = {
    "en": Phrases(
        hello="As you wish!",
        bill="{dishes}. The restaurant is {restaurant}. The total is {total}.",
        raised="I raised your budget from {before} to {budget}.",
        over="That is {over} over your budget of {budget}.",
        more="and {more} more dishes",
        ask="Should I place the order?",
        ask_hands_free="To order, say: Yes, place the order.",
        ordered="Your wish is granted!",
    ),
    "hi": Phrases(
        hello="हुकुम मेरे आका!",
        bill="{dishes}. Restaurant है {restaurant}. Total {total}.",
        raised="मैंने आपका budget {before} से {budget} किया है।",
        over="यह आपके {budget} के budget से {over} ज़्यादा है।",
        more="और {more} dishes",
        ask="Order कर दूँ?",
        ask_hands_free="Order करने के लिए बोलिए: हाँ, order कर दो।",
        ordered="आपका हुकुम पूरा हुआ, मेरे आका!",
    ),
    "ta": Phrases(
        hello="ஆலம்பனா!",
        bill="{dishes}. Restaurant {restaurant}. மொத்தம் {total}.",
        raised="உங்கள் budget {before} இருந்தது, இப்போது {budget} ஆக மாற்றினேன்.",
        over="இது உங்கள் {budget} budget-ஐ விட {over} அதிகம்.",
        more="இன்னும் {more} dishes",
        ask="Order பண்ணட்டுமா?",
        ask_hands_free="Order பண்ண, ஆமா, order பண்ணுங்க என்று சொல்லுங்க.",
        ordered="ஆலம்பனா! உங்கள் உத்தரவு நிறைவேறியது!",
    ),
}


def _describe_bill(bill: Mapping[str, Any], phrases: Phrases, hands_free: bool) -> str:
    lines = [f"{item['quantity']} {_plain(item['name'])}" for item in bill["items"]]
    if (more := len(lines) - MAX_BILL_LINES) > 0:
        lines = [*lines[:MAX_BILL_LINES], phrases.more.format(more=more)]
    facts = {
        "dishes": ", ".join(lines),
        "restaurant": _plain(bill["restaurant"]),
        "total": _rupees(bill["bill"]["total"]),
        "budget": _rupees(bill.get("budget") or 0),
        "before": _rupees(bill.get("budget_raised_from") or 0),
        "over": _rupees(bill.get("over_budget_by") or 0),
    }
    parts = [phrases.hello, phrases.bill]
    if bill.get("budget_raised_from"):
        parts.append(phrases.raised)
    if bill.get("over_budget_by"):
        parts.append(phrases.over)
    parts.append(phrases.ask_hands_free if hands_free else phrases.ask)
    return " ".join(part.format(**facts) for part in parts)


def _rupees(amount: float) -> str:
    return f"₹{amount:,.2f}".removesuffix(".00")


def _plain(name: str) -> str:
    return name.replace("(", "").replace(")", "")


@cache  # so that connections are reused
def connect() -> httpx2.AsyncClient:
    key = settings.sarvam_api_key.get_secret_value() if settings.sarvam_api_key else ""
    if not key:
        raise UnavailableError("Voice isn't set up here. You can still type to Genie.")
    return httpx2.AsyncClient(
        base_url=SARVAM, headers={"api-subscription-key": key}, timeout=TIMEOUT_SECONDS
    )


async def _post(client: httpx2.AsyncClient, path: str, **options: Any) -> httpx2.Response:
    try:
        return await client.post(path, **options)
    except httpx2.HTTPError as error:
        logger.warning("Sarvam speech didn't answer: %s", type(error).__name__)
        raise UnavailableError(UNAVAILABLE) from error


def _check(response: httpx2.Response) -> None:
    if response.status_code != 200:  # 402 means that the credits have run out
        logger.warning("Sarvam speech failed: %s %s", response.status_code, response.text[:300])
        raise UnavailableError(UNAVAILABLE)
