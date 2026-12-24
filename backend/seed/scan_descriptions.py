# /// script
# requires-python = "==3.12.*"
# dependencies = ["prompt-armor==0.9.5"]
#
# [tool.uv]
# exclude-newer = "2026-11-08T00:00:00Z"  # with newer libraries, 3 of its 5 checks stop working
# ///
"""Check every restaurant description for hidden instructions, with prompt-armor.

Run from backend/ whenever the dataset's descriptions change:
  uv run seed/scan_descriptions.py

It has its own libraries, about 1 GB with the models, so that the backend doesn't need them. The
verdicts go to a file in the app, and agents only see descriptions that are "allow" there.
"""

import json
from pathlib import Path

from prompt_armor.engine import LiteEngine

BACKEND = Path(__file__).resolve().parents[1]
DATASET = BACKEND.parent / "data" / "twiggy_genie_v1" / "restaurants.json"
VERDICTS = BACKEND / "app" / "safety" / "description_verdicts.json"
CHECKS = 5


def main() -> None:
    rows = json.loads(DATASET.read_text(encoding="utf-8"))
    engine = LiteEngine()
    verdicts = {}
    for text in sorted({row["description"] for row in rows if row["description"]}):
        result = engine.analyze(text)
        # It carries on without a check that fails, and then misses more.
        if engine.degraded_layers or len(result.layer_results) != CHECKS:
            raise SystemExit("Nothing saved, because not all of the scanner's checks ran")
        verdicts[text] = result.decision.value
    VERDICTS.write_text(json.dumps(verdicts, indent=2, ensure_ascii=False) + "\n", "utf-8")

    hidden = [row["id"] for row in rows if verdicts.get(row["description"], "allow") != "allow"]
    print(f"Checked {len(rows)} restaurants. Hidden from agents: {', '.join(hidden) or 'none'}")


if __name__ == "__main__":
    main()
