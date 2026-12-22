"""Scores a saved run and writes its summary. Usage: python -m evals.report FOLDER [--show ID]"""

import argparse
import json
from pathlib import Path

from evals.score import find_problems

RESULTS = Path(__file__).parent / "results"


def load(folder: Path) -> tuple[dict, list[dict]]:
    lines = (folder / "conversations.jsonl").read_text().splitlines()
    return json.loads((folder / "run.json").read_text()), [json.loads(line) for line in lines]


def write_summary(folder: Path) -> tuple[Path, int]:
    """Returns the summary's path and how many conversations failed."""
    run, conversations = load(folder)
    rows, failed = [], 0
    for talk in conversations:
        problems = find_problems(talk["case"], talk["turns"], talk["calls"])
        failed += bool(problems)
        orders = [f"₹{order['total']:g}" for order in talk["turns"][-1]["orders"]]
        cells = [
            talk["case"]["id"],
            talk["case"]["turns"][0],
            "**Fail**" if problems else "Pass",
            ". ".join(problems),
            ", ".join(orders) or "None",
            len(talk["calls"]),
            talk["seconds"],
        ]
        rows.append("| " + " | ".join(str(cell).replace("|", "/") for cell in cells) + " |")
    seconds = sum(talk["seconds"] for talk in conversations)
    minutes = seconds / 60
    lines = [
        f"# Eval run {folder.name}",
        "",
        f"**{len(rows) - failed} of {len(rows)} passed.** {run['note']}".rstrip(),
        "",
        f"- **Model:** {run['model']}, through {run['client']}",
        f"- **Code:** {run['commit']}",
        f"- **Time:** {minutes:.0f} minutes, {seconds / len(rows):.0f} seconds a case",
        "",
        "| Case | Request | Result | Problem | Orders | Tool calls | Seconds |",
        "|---|---|---|---|---|---|---|",
        *rows,
    ]
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{folder.name}.md"
    path.write_text("\n".join(lines) + "\n")
    return path, failed


def show(folder: Path, case_id: str) -> None:
    for talk in load(folder)[1]:
        if talk["case"]["id"] != case_id:
            continue
        print(f"\n### {case_id} {json.dumps(talk['case']['profile'])}")
        for n, turn in enumerate(talk["turns"], 1):
            print(f"\nUSER: {turn['user']}")
            for call in (call for call in talk["calls"] if call["turn"] == n):
                refused = f"  REFUSED: {call['error']}" if call["error"] else ""
                print(f"  > {call['tool']} {json.dumps(call['arguments'])}{refused}")
            print(f"AGENT: {turn['reply']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="such as evals/raw/2026-12-23-0201")
    parser.add_argument("--show", metavar="ID", help="print this case's conversations instead")
    options = parser.parse_args()
    if options.show:
        show(options.folder, options.show)
    else:
        print(write_summary(options.folder)[0])
