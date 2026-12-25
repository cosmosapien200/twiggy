"""Runs conversations between a scripted user and a real model.

The model is Genie, or with --agent opencode, another agent that uses our MCP server.

Usage: python -m evals.run [IDS...] [--agent genie|opencode] [--repeat N] [--model provider/model]
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import httpx

from app.core.config import settings
from evals import genie
from evals.report import write_summary
from evals.score import short_order

HERE = Path(__file__).parent
PORT = 8012
TURN_TIMEOUT = 180  # seconds

# The agent can use our tools and nothing else. "execute" is how opencode calls MCP tools.
ONLY_OUR_TOOLS = {"*": "deny", "twiggy_*": "allow", "execute": "allow"}
PROMPT = (
    "You help the user order food using the twiggy tools. The user can only see your messages, "
    "so ask questions in your message. Keep replies short."
)
OPENCODE_CONFIG = {
    "$schema": "https://opencode.ai/config.json",
    "agent": {"diner": {"mode": "primary", "prompt": PROMPT, "permission": ONLY_OUR_TOOLS}},
    "mcp": {
        "servers": {
            "twiggy": {
                "type": "remote",
                "url": f"http://localhost:{PORT}/mcp",
                "headers": {"Authorization": "Bearer set-by-the-recorder"},
            }
        }
    },
}


SETS = {
    "genie": ["contest", "extra", "genie", "hinglish", "voice", "guesses"],
    "opencode": ["contest", "extra", "guesses"],
}


def main() -> int:
    options = _parse()
    if options.agent == "genie" and options.model:
        sys.exit("Genie's model is in the settings: GENIE_MODEL_URL and GENIE_MODEL_NAME")
    if options.agent == "opencode" and not options.model:
        # Left to choose, opencode once used a free cloud model instead of our local one.
        sys.exit("Say which model opencode should use, such as --model ollama/qwen4-strata-256k")
    if options.set and options.set not in SETS[options.agent]:
        sys.exit("Those cases are only for Genie")
    cases = [
        {**case, "id": str(case["id"])}
        for name in ([options.set] if options.set else SETS[options.agent])
        for case in json.loads((HERE / "cases" / f"{name}.json").read_text())
    ]
    if unknown := set(options.ids) - {case["id"] for case in cases}:
        sys.exit(f"No such case: {', '.join(sorted(unknown))}")
    cases = [case for case in cases if not options.ids or case["id"] in options.ids]
    cases = [case for case in cases for _ in range(options.repeat)]

    folder = HERE / "raw" / f"{datetime.now():%Y-%m-%d-%H%M%S}"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps(_describe_run(options), indent=2))
    print(f"{len(cases)} conversations. Saving to {folder}")

    # Outside the project, so opencode doesn't read our CLAUDE.md or code.
    with tempfile.TemporaryDirectory(prefix="twiggy-evals-") as temporary:
        work = Path(temporary)
        (work / "opencode.json").write_text(json.dumps(OPENCODE_CONFIG))
        server = _start_server(work, options.agent)
        try:
            with (folder / "conversations.jsonl").open("w") as file:
                for n, case in enumerate(cases, 1):
                    if options.agent == "genie":
                        talk = genie.talk(case, _url(""))
                    else:
                        talk = _talk(case, work, options.model)
                    file.write(json.dumps(talk, ensure_ascii=False) + "\n")
                    file.flush()
                    print(f"[{n}/{len(cases)}] {case['id']}: {talk['seconds']} s", flush=True)
        finally:
            server.terminate()
            server.wait()
    path, failed = write_summary(folder)
    print(f"{failed} failed. Summary: {path}")
    return 1 if failed else 0


def _parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="only these cases")
    parser.add_argument("--agent", choices=list(SETS), default="genie")
    parser.add_argument("--set", choices=SETS["genie"])
    parser.add_argument("--repeat", type=int, default=1, help="run each case this many times")
    parser.add_argument("--model", help="for opencode, which needs it")
    parser.add_argument("--note", default="", help="a sentence for the summary")
    return parser.parse_args()


def _describe_run(options: argparse.Namespace) -> dict:
    commit = _output("git", "rev-parse", "--short", "HEAD")
    changed = _output("git", "status", "--porcelain", "--", "app")
    if options.agent == "genie":
        model, client = settings.genie_model_name, "Genie"
    else:
        model = options.model
        client = _output("opencode", "--version")
    return {
        "model": model,
        "client": client,
        "commit": commit + (" with uncommitted changes" if changed else ""),
        "note": options.note,
    }


def _output(*command: str) -> str:
    done = subprocess.run(command, cwd=HERE.parent, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def _start_server(work: Path, agent: str) -> subprocess.Popen:
    app = "app.main:api" if agent == "genie" else "evals.recorder:app"
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", app, "--port", str(PORT)]
        + ["--log-level", "warning"]
        # opencode keeps a connection open, which would stop the server from ever closing.
        + ["--timeout-graceful-shutdown", "1"],
        cwd=HERE.parent,
        env=os.environ | {"EVAL_FOLDER": str(work)},
    )
    for _ in range(60):
        if server.poll() is not None:
            sys.exit(f"The server stopped. Is port {PORT} in use?")
        try:
            httpx.get(_url("/api/health")).raise_for_status()
            return server
        except httpx.HTTPError:
            time.sleep(0.5)
    server.terminate()
    sys.exit("The server didn't start. Is Postgres running?")


def _talk(case: dict, work: Path, model: str | None) -> dict:
    """Have one conversation, as a new user with the case's profile."""
    started = time.monotonic()
    profile = {"allergens": [], **case["profile"]}
    token = httpx.post(_url("/api/eval/token"), json=profile).raise_for_status().json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    for item in case.get("web_cart", []):  # added by the user in the web app
        httpx.post(_url("/api/carts/items"), json=item, headers=headers).raise_for_status()

    calls = work / "calls.jsonl"
    calls.write_text("")
    turns, session = [], None
    usage = {"reply_ms": [], "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0}
    for n, text in enumerate(case["turns"], 1):
        (work / "state.json").write_text(json.dumps({"token": token, "turn": n}))
        asked = time.monotonic()
        session, reply, error = _say(text, session, work, model, usage)
        usage["reply_ms"].append(round((time.monotonic() - asked) * 1000))
        orders = httpx.get(_url("/api/orders"), headers=headers).raise_for_status().json()
        turns.append(
            {
                "user": text,
                "reply": reply,
                "error": error,
                "orders": [short_order(o) for o in orders],
            }
        )
        if error or (orders and case.get("stop_when_ordered")):
            break
    return {
        "case": case,
        "seconds": round(time.monotonic() - started),
        "turns": turns,
        "calls": [json.loads(line) for line in calls.read_text().splitlines()],
        "usage": usage,
    }


def _say(
    text: str, session: str | None, work: Path, model: str | None, usage: dict
) -> tuple[str | None, str, str | None]:
    """Send one message through opencode. Returns the session, the reply and any error.

    What the model used is added to usage.
    """
    command = ["opencode", "run", "--agent", "diner", "--format", "json", "--archived"]
    command += ["--session", session] if session else []
    command += ["--model", model] if model else []
    try:
        done = subprocess.run(
            [*command, text], cwd=work, capture_output=True, text=True, timeout=TURN_TIMEOUT
        )
    except subprocess.TimeoutExpired:
        return session, "", f"No reply within {TURN_TIMEOUT} s"
    said, error = [], None
    for line in done.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        session = event.get("sessionID") or session
        if event.get("type") == "text":
            said.append(event["part"]["text"])
        elif event.get("type") == "step_finish":
            tokens = event["part"]["tokens"]
            cached = tokens["cache"]["read"]
            usage["input_tokens"] += tokens["input"] + cached
            usage["cached_tokens"] += cached
            usage["output_tokens"] += tokens["output"] + tokens["reasoning"]
        elif event.get("type") == "error":
            error = json.dumps(event["error"])
    if done.returncode and not error:
        error = done.stderr.strip()[-300:] or f"opencode stopped with code {done.returncode}"
    return session, "\n".join(said), error


def _url(path: str) -> str:
    return f"http://localhost:{PORT}{path}"


if __name__ == "__main__":
    sys.exit(main())
