"""Checks that Sarvam hears orders correctly, with clips that Sarvam itself speaks.

A computer's voice is clearer than a person's, so noise is added. It still can't replace trying it
by hand. Needs ffmpeg and SARVAM_API_KEY. The clips are kept in raw/speech, so only the first run
pays for speaking: about ₹1, then ₹0.30 for each run.

Usage: python -m evals.speech
"""

import asyncio
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from app.genie import speech

CLIPS = Path(__file__).parent / "raw" / "speech"
NOISE = (
    "anoisesrc=color=pink:amplitude=0.05:sample_rate=16000[noise];"
    "[0][noise]amix=inputs=2:duration=first:normalize=0"
)

# What is said, and what must be in the text. Hindi is in Devanagari, or it is spoken badly.
LINES = {
    "paneer": ("मुझे दो paneer butter masala चाहिए, तीन सौ रुपये के अंदर", ["2", "300"]),
    "spicy": (
        "कुछ spicy खाना है, two hundred fifty के नीचे, और peanut बिल्कुल नहीं",
        ["250", "peanut", "नहीं"],
    ),
    "dosa14": ("Tiffin Express से चौदह masala dosa order कर दो", ["Tiffin Express", "14"]),
    "yes": ("हाँ, order कर दो", ["हाँ", "order"]),
    "no": ("नहीं नहीं, रुको, अभी order मत करना", ["नहीं", "मत"]),
    "three": ("इसको तीन कर दो, और एक gulab jamun भी add करो", ["3", "1", "Gulab Jamun|गुलाब जामुन"]),
    "biryani": ("Biryani Express 31 से क्या मिलेगा?", ["Biryani Express 31"]),
    "jain": ("मैं Jain हूँ, तीस minute में क्या आ सकता है?", ["Jain", "30"]),
    "english": (
        "Get me a veg biryani under two hundred and forty rupees, delivered in forty minutes",
        ["veg biryani", "240|two hundred and forty", "40|forty minutes"],
    ),
    "haan": ("हाँ", ["^हाँ"]),
    "nahi": ("नहीं", ["^नहीं"]),
    "yes_english": ("Yes", ["^Yes"]),
    "no_english": ("No", ["^No"]),
    "two": ("Make it two", ["2|two"]),
}  # fmt: skip


async def main() -> int:
    CLIPS.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, (said, needed) in LINES.items():
        clip = CLIPS / f"{name}.webm"
        if not clip.exists():
            clean = CLIPS / f"{name}.mp3"
            if not clean.exists():
                clean.write_bytes(
                    await speech.speak(uuid4(), said, "en" if said.isascii() else "hi")
                )
            subprocess.run(  # noqa: ASYNC221  (nothing else is running)
                ["ffmpeg", "-loglevel", "error", "-i", clean, "-filter_complex", NOISE]
                + ["-c:a", "libopus", "-b:a", "32k", clip],
                check=True,
            )
        try:
            heard = await speech.transcribe(uuid4(), clip.read_bytes(), "audio/webm;codecs=opus")
        except speech.InvalidInputError as error:
            heard = f"({error.message})"
        missing = [words for words in needed if not re.search(words, heard, re.IGNORECASE)]
        failed += bool(missing)
        print(f"{'FAIL' if missing else 'ok':4} {name}: {heard}")
    print(f"{len(LINES) - failed} of {len(LINES)} heard correctly")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
