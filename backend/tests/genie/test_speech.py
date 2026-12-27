import json
from datetime import timedelta
from uuid import uuid4

import httpx2
import pytest

from app.core.config import settings
from app.genie import speech
from app.genie.guard import HANDS_FREE_WORDS
from app.genie.models import InputType
from app.genie.prompt import describe_message
from tests.genie.conftest import BILL, add, last_prompt, place_last_bill
from tests.helpers import make_dish, make_restaurant, new_user, save

CLIP = b"a recording"
WEBM = {"Content-Type": "audio/webm;codecs=opus"}


class FakeSarvam:
    def __init__(self) -> None:
        self.heard = "मुझे 2 Paneer चाहिए।"
        self.status = 200
        self.requests: list[httpx2.Request] = []

    async def answer(self, request: httpx2.Request) -> httpx2.Response:
        await request.aread()
        self.requests.append(request)
        if self.status == 0:
            raise httpx2.ConnectError("no network")
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "secret details"}})
        if request.url.path == "/speech-to-text":
            return httpx2.Response(200, json={"transcript": self.heard})
        return httpx2.Response(200, content=b"mp3")

    @property
    def said(self) -> dict:
        return json.loads(self.requests[-1].content)


@pytest.fixture
def sarvam(monkeypatch) -> FakeSarvam:
    fake = FakeSarvam()
    client = httpx2.AsyncClient(base_url=speech.SARVAM, transport=httpx2.MockTransport(fake.answer))
    monkeypatch.setattr(speech, "connect", lambda: client)
    speech.listening.uses.clear()
    speech.speaking.uses.clear()
    return fake


async def listen(client, user, audio=CLIP, headers=WEBM):
    return await client.post("/api/genie/transcripts", content=audio, headers=user | headers)


async def hear(chat):
    return await chat.client.post(f"/api/genie/chats/{chat.id}/speech", headers=chat.user)


async def test_a_recording_becomes_text(client, sarvam):
    response = await listen(client, await new_user(client))
    assert response.json() == {"text": "मुझे 2 Paneer चाहिए।"}
    [request] = sarvam.requests
    assert b"Content-Type: audio/webm\r\n" in request.content  # Sarvam refuses the codec
    assert b"unknown" in request.content  # the language is detected
    assert CLIP in request.content


@pytest.mark.parametrize(
    ("audio", "kind"),
    [
        (b"", "audio/webm"),
        (CLIP, "text/html"),
        (b"x" * (speech.MAX_AUDIO_BYTES + 1), "audio/mp4"),
    ],
)
async def test_bad_recordings_never_reach_sarvam(client, sarvam, audio, kind):
    response = await listen(client, await new_user(client), audio, {"Content-Type": kind})
    assert response.status_code == 422
    assert not sarvam.requests


async def test_silence_is_not_a_message(client, sarvam):
    sarvam.heard = " "
    response = await listen(client, await new_user(client))
    assert response.status_code == 422
    assert "didn't hear" in response.json()["detail"]


@pytest.mark.parametrize("status", [0, 402, 403, 429, 500])
async def test_when_sarvam_fails_the_user_can_still_type(client, sarvam, status):
    sarvam.status = status
    response = await listen(client, await new_user(client))
    assert response.status_code == 503
    assert response.json()["detail"] == speech.UNAVAILABLE


async def test_voice_needs_a_login_and_a_key(client, monkeypatch):
    assert (await client.post("/api/genie/transcripts", content=CLIP)).status_code == 401
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    speech.connect.cache_clear()
    assert (await listen(client, await new_user(client))).status_code == 503


async def test_limits_for_a_minute_a_day_and_the_whole_site(fake_clock):
    from app.core.errors import TooManyRequestsError

    allowance = speech.Allowance(a_minute=2, a_day=3, site_a_day=4)
    me, other = uuid4(), uuid4()
    allowance.take(me)
    allowance.take(me)
    with pytest.raises(TooManyRequestsError, match="in a minute"):
        allowance.take(me)
    fake_clock.time += timedelta(minutes=1)
    allowance.take(me)
    with pytest.raises(TooManyRequestsError, match="today"):
        allowance.take(me)
    allowance.take(other)
    with pytest.raises(TooManyRequestsError, match="today"):
        allowance.take(uuid4())
    fake_clock.time += timedelta(days=1)
    allowance.take(me)


async def test_a_spoken_order(session, open_chat, sarvam, fees):
    await save(session, make_restaurant(dishes=[make_dish(name="Jeera Rice (Large)")]))
    chat = await open_chat()
    await chat.say("2 Jeera Rice चाहिए", [add(quantity=2)], [BILL], "Order कर दूँ?", input_type="tap")
    messages, _ = chat.model.requests[-1]
    assert "misheard" in last_prompt(messages)
    assert "They spoke Hindi" in last_prompt(messages)

    response = await hear(chat)
    assert response.content == b"mp3"
    assert response.headers["content-type"] == "audio/mpeg"
    assert sarvam.said["text"] == (
        "हुकुम मेरे आका!\n\nTwo Jeera Rice Large.\n\nRestaurant है Restaurant r1.\n\n"
        "Total four hundred twenty rupees.\n\nOrder कर दूँ?"
    )
    assert sarvam.said["language_code"] == "hi-IN"
    assert not await chat.orders()

    await chat.say("हाँ, order कर दो", place_last_bill, "Order हो गया", input_type="tap")
    assert len(await chat.orders()) == 1
    await hear(chat)
    assert sarvam.said["text"] == "आपका हुकुम पूरा हुआ, मेरे आका!\n\nOrder हो गया"


async def test_a_bill_that_was_just_ordered_is_not_read_again(session, open_chat, sarvam, fees):
    await save(session, make_restaurant(dishes=[make_dish()]))
    chat = await open_chat()
    await chat.say("one please", [add()], [BILL], "Shall I?", input_type="tap")
    await chat.say("yes", [BILL], place_last_bill, "It is on its way.", input_type="tap")
    assert len(await chat.orders()) == 1
    await hear(chat)
    assert sarvam.said["text"] == "Your wish is granted!\n\nIt is on its way."


async def test_hands_free_the_user_is_told_what_to_say(client, session, open_chat, sarvam, fees):
    wav = await listen(client, await new_user(client), CLIP, {"Content-Type": "audio/wav"})
    assert wav.status_code == 200
    await save(session, make_restaurant(dishes=[make_dish()]))
    chat = await open_chat()
    await chat.say("ஒரு dosa வேணும்", [add()], [BILL], "சரியா?", input_type="hands_free")
    messages, _ = chat.model.requests[-1]
    assert "They spoke Tamil" in last_prompt(messages)
    assert (await hear(chat)).status_code == 200
    assert "ஆமா, order பண்ணுங்க" in sarvam.said["text"]
    await chat.say("ஆமா, order பண்ணுங்க", place_last_bill, "சரி", input_type="hands_free")
    assert len(await chat.orders()) == 1  # what they are told to say is long enough


async def test_genie_can_end_a_spoken_conversation(open_chat):
    chat = await open_chat()
    bye = [("end_conversation", {})]
    events = await chat.say("बस, bye", bye, "फिर मिलेंगे!", input_type="hands_free")
    kinds = [event["type"] for event in events]
    assert kinds.index("goodbye") < kinds.index("text")
    assert {event["name"] for event in events if event["type"] == "tool"} == {"end_conversation"}
    [message] = (await chat.saved())["messages"]
    assert [item["type"] for item in message["items"]] == ["tool", "text"]  # nothing to replay

    for kind in ("typed", "tap"):  # there is nothing to end
        await chat.say("bye", "Bye!", input_type=kind)
        _, info = chat.model.requests[-1]
        assert "end_conversation" not in {tool.name for tool in info.function_tools}


@pytest.mark.parametrize("language", speech.PHRASES)
def test_the_words_to_order_with_are_enough(language):
    words = {"en": "Yes, place the order", "hi": "हाँ, order कर दो", "ta": "ஆமா, order பண்ணுங்க"}
    assert words[language] in speech.PHRASES[language].ask_hands_free
    assert len(words[language].split()) >= HANDS_FREE_WORDS


async def test_only_replies_to_speech_are_spoken(open_chat, sarvam):
    chat, other = await open_chat(), await open_chat()
    assert (await hear(chat)).status_code == 404  # an empty chat
    await chat.say("hello", "Hi!")
    assert (await hear(chat)).status_code == 404
    await chat.say("hello", "**Hi** there! 🧞", input_type="tap")
    assert (await hear(chat)).status_code == 200
    assert sarvam.said["text"] == "Hi there!"
    assert sarvam.said["language_code"] == "en-IN"
    await chat.say("कुछ मीठा", "Kya meetha chahiye?", input_type="tap")
    assert (await hear(chat)).status_code == 200
    assert sarvam.said["language_code"] == "hi-IN"  # Hindi in English letters
    chat.user = other.user
    assert (await hear(chat)).status_code == 404
    assert len(sarvam.requests) == 2


def test_the_model_only_sees_the_language_that_was_spoken():
    def note(text: str) -> str:
        return describe_message(text, None, None, InputType.TAP).removesuffix(text)

    assert speech.find_language(note("Two dosas")) is None
    assert "Hindi" not in note("ஒரு தோசை")
    assert "Tamil" not in note("एक डोसा")


def make_bill(**overrides) -> dict:
    items = [{"quantity": 1, "name": f"Dish {n}"} for n in range(10)]
    bill = {"items": items, "restaurant": "Hub 1", "bill": {"total": 1234567.5}}
    return {"type": "bill", "bill": bill | overrides}


def test_long_replies_are_cut_but_bills_are_not():
    items = [{"type": "text", "text": "word " * 300}, make_bill()]
    said, language = speech.write_speech("one of each", items)
    assert language == "en"
    assert said.startswith("Word word")
    assert "1 Dish seven, and two more dishes.\n\nThe restaurant is Hub 1." in said
    assert said.endswith("sixty seven rupees fifty paise.\n\nShould I place the order?")
    assert len(said) < 900


@pytest.mark.parametrize(
    ("said", "language", "over", "raised"),
    [
        ("hi", "en", "forty four rupees over your", "from five hundred rupees to six hundred"),
        ("हाँ", "hi", "से forty four rupees ज़्यादा", "five hundred rupees से six hundred"),
        ("ஆமா", "ta", "விட forty four rupees அதிகம்", "five hundred rupees இருந்தது"),
    ],
)
def test_a_spoken_bill_is_open_about_the_budget(said, language, over, raised):
    text, found = speech.write_speech(said, [make_bill(budget=500, over_budget_by=44.0)])
    assert found == language
    assert over in text
    text, _ = speech.write_speech(said, [make_bill(budget=600, budget_raised_from=500)])
    assert raised in text


@pytest.mark.parametrize(
    ("said", "reply", "language"),
    [
        ("ஆமா", "Order place हो गया", "hi"),  # the voice must fit the words
        ("ஆமா", "Order placed!", "ta"),
        ("Yes", "Order placed!", "en"),
    ],
)
def test_the_voice_fits_the_words(said, reply, language):
    assert speech.write_speech(said, [{"type": "text", "text": reply}]) == (reply, language)


def test_a_question_is_read_with_its_answers():
    question = {"type": "question", "question": "Which one?", "answers": ["Plain", "Large"]}
    assert speech.write_speech("x", [question]) == ("Which one?\n\nPlain, Large.", "en")


ID = "3f9a1c42-7b1e-4d0a-9c55-0a1b2c3d4e5f"


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (f"Order placed! Your order ID is {ID}. Enjoy!", "Order placed! Enjoy!"),
        (f"Placed!\n- **Order ID:** `{ID}`\n- Total: ₹456", "Placed! Total: ₹456"),
        (f"Your order (ID: {ID}) will arrive soon.", "Your order will arrive soon."),
        (
            f"Your order #{ID} is on its way, in 20 minutes.",
            "Your order is on its way, in 20 minutes.",
        ),
        ("Order 3F9A1C42… is ready.", "Order is ready."),
        ("Your order ID is 3f9a1c42.", ""),
        (f"आपका order ID {ID} है। 27 minutes लगेंगे।", "आपका order ID है। 27 minutes लगेंगे।"),
        ("2 Dosas, ₹1,250.50, in 27 minutes.", "2 Dosas, ₹1,250.50, in 27 minutes."),
    ],
)
def test_order_ids_are_never_read_out(reply, said, monkeypatch):
    monkeypatch.setattr(speech, "say_numbers", lambda text: text)
    spoken, _ = speech.write_speech("x", [{"type": "text", "text": reply}])
    assert " ".join(spoken.split()) == said
