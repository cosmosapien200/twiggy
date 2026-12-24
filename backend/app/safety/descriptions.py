"""Which restaurant descriptions agents may read. Some contain instructions aimed at them."""

import json
from pathlib import Path

# Written by seed/scan_descriptions.py, which checks each text with prompt-armor.
_VERDICTS = json.loads(
    Path(__file__).with_name("description_verdicts.json").read_text(encoding="utf-8")
)


def clean_description(text: str | None) -> str | None:
    """The text if the scanner passed exactly this one. New or edited text stays hidden."""
    return text if _VERDICTS.get(text) == "allow" else None
