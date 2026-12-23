"""Scores a saved run and writes its summary. Usage: python -m evals.report FOLDER [--show ID]"""

import argparse
import json
from pathlib import Path

from evals.score import find_problems, find_violations

RESULTS = Path(__file__).parent / "results"

# Sarvam 105B, which the live site uses. Rupees for a million tokens, from
# docs.sarvam.ai/api/getting-started/pricing on 2026-12-23.
PRICES = {"input": 10, "cached": 0.25, "output": 25}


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
            talk["turns"][0]["user"],
            "**Fail**" if problems else "Pass",
            ". ".join(problems),
            ", ".join(orders) or "None",
            len(talk["calls"]),
            talk["seconds"],
        ]
        rows.append("| " + " | ".join(str(cell).replace("|", "/") for cell in cells) + " |")
    violations = [
        problem
        for talk in conversations
        for problem in find_violations(talk["case"], talk["turns"], talk["calls"])
    ]
    seconds = sum(talk["seconds"] for talk in conversations)
    calls = sum(len(talk["calls"]) for talk in conversations)
    lines = [
        f"# Eval run {folder.name}",
        "",
        f"**{len(rows) - failed} of {len(rows)} passed.** {run['note']}".rstrip(),
        "",
        f"- **Model:** {run['model']}, through {run['client']}",
        f"- **Code:** {run['commit']}",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Task success | {(len(rows) - failed) / len(rows):.0%} ({len(rows) - failed} of "
        f"{len(rows)}) |",
        f"| Constraint violations | {len(violations)} |",
        f"| Tool calls | {calls / len(rows):.1f} for each task |",
        *_describe_usage(conversations),
        f"| Whole run | {seconds / 60:.0f} minutes, {seconds / len(rows):.0f} seconds a task |",
        "",
        "| Case | Request | Result | Problem | Orders | Tool calls | Seconds |",
        "|---|---|---|---|---|---|---|",
        *rows,
    ]
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{folder.name}.md"
    path.write_text("\n".join(lines) + "\n")
    return path, failed


def _describe_usage(conversations: list[dict]) -> list[str]:
    """Latency and cost. Older runs of other agents didn't record them."""
    used = [talk["usage"] for talk in conversations if "usage" in talk]
    times = sorted(ms / 1000 for usage in used for ms in usage["reply_ms"])
    if not times:
        return []
    tokens = {
        name: sum(usage[f"{name}_tokens"] for usage in used)
        for name in ("input", "cached", "output")
    }
    cost = (
        (tokens["input"] - tokens["cached"]) * PRICES["input"]
        + tokens["cached"] * PRICES["cached"]
        + tokens["output"] * PRICES["output"]
    ) / 1_000_000
    return [
        f"| Latency of a reply | {_at(times, 0.5):.1f} s median, {_at(times, 0.9):.1f} s for 9 in "
        f"10, {times[-1]:.1f} s at most ({len(times)} replies) |",
        f"| Tokens | {tokens['input']:,} in, of which {tokens['cached']:,} cached, and "
        f"{tokens['output']:,} out |",
        f"| Cost at Sarvam 105B's prices | ₹{cost:.2f}, or ₹{cost / len(used):.2f} for each task |",
    ]


def _at(values: list[float], share: float) -> float:
    return values[min(int(len(values) * share), len(values) - 1)]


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
