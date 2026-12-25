"""Records what Genie says while he works, and checks that Sarvam hears each clip correctly.

The clips are kept in the web app (frontend/src/assets/voice/fillers) and only made once, so run
this again only for new phrases or another voice. Recording costs about ₹1. Needs ffmpeg and
SARVAM_API_KEY. The web app plays them like his replies, slower and deeper (genie-voice.ts).

Usage: python -m evals.fillers [--check-only]
"""

import asyncio
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from app.genie import speech

CLIPS = Path(__file__).parents[2] / "frontend/src/assets/voice/fillers"
# Never a promise, such as "placing your order", because the guard may refuse it.
PHRASES = {
    "searching": {
        "hi": ["देखता हूँ…", "अभी देखता हूँ…", "ढूँढता हूँ…"],
        "ta": ["பார்க்கிறேன்…", "தேடுறேன்…", "கொஞ்சம் பார்க்கிறேன்…"],
        "en": ["Let me look…", "Let me see…", "Having a look…"],
    },
    "preparing": {
        "hi": ["एक पल…", "बस एक पल…", "एक मिनट…"],
        "ta": ["ஒரு நிமிஷம்…", "கொஞ்சம் இருங்க…", "ஒரே நிமிஷம்…"],
        "en": ["One moment…", "Just a moment…", "Give me a second…"],
    },
    "thinking": {
        "hi": ["हम्म…", "अच्छा…", "हम्म, अच्छा…"],
        "ta": ["ம்ம்…", "சரி…", "ம்ம், சரி…"],
        "en": ["Hmm…", "Okay…", "Hmm, okay…"],
    },
}
TRIM = "silenceremove=start_periods=1:start_silence=0.06:start_threshold=-50dB"
SLOWER = 0.84  # DEEPER in genie-voice.ts


# Sarvam writes a hum as nothing, and some words in another way.
HUMS = {"हम्म", "ம்ம்", "hmm"}
SAME = {"1 पल": "एक पल", "1 minute": "एक मिनट", "1 நிமிஷம்": "ஒரு நிமிஷம்", "اچھا": "अच्छा"}


def words(text: str) -> str:
    text = re.sub(r"[…,.!?।]", "", text.lower().replace("ँ", "ं")).strip()
    return " ".join(
        word for word in SAME.get(text, text).replace("ँ", "ं").split() if word not in HUMS
    )


async def main() -> int:
    CLIPS.mkdir(parents=True, exist_ok=True)
    speech.speaking.a_minute = speech.listening.a_minute = 100
    failed = 0
    for kind, languages in PHRASES.items():
        for language, phrases in languages.items():
            for number, phrase in enumerate(phrases, start=1):
                clip = CLIPS / f"{kind}-{language}-{number}.mp3"
                if not clip.exists() and "--check-only" not in sys.argv:
                    raw = await speech.speak(uuid4(), phrase, language)
                    subprocess.run(  # noqa: ASYNC221  (nothing else is running)
                        ["ffmpeg", "-loglevel", "error", "-i", "-", "-af"]
                        + [f"{TRIM},areverse,{TRIM},areverse", "-b:a", "64k", clip],
                        input=raw,
                        check=True,
                    )
                as_heard = subprocess.run(  # noqa: ASYNC221
                    ["ffmpeg", "-loglevel", "error", "-i", clip, "-af"]
                    + [
                        f"aresample=24000,asetrate={24000 * SLOWER:.0f},"
                        "aresample=16000,apad=pad_dur=0.4"
                    ]
                    + ["-f", "wav", "-"],
                    capture_output=True,
                    check=True,
                ).stdout
                seconds = len(as_heard) / 32000 - 0.4
                try:
                    heard = await speech.transcribe(uuid4(), as_heard, "audio/wav")
                except speech.InvalidInputError:
                    heard = ""
                right = words(heard) == words(phrase)
                failed += not right
                print("ok  " if right else "LOOK", f"{clip.stem:15} {seconds:.2f} s", end="  ")
                print(f"{phrase}  heard: {heard}")
    print(f"{27 - failed} of 27 heard correctly. A hum counts if nothing is heard")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
