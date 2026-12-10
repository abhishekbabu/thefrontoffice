"""Record what the Python app tells the model about an FPL week, for the TypeScript server to tell it the same.

    uv run python scripts/record_prompt_goldens.py

Replays the week fixture `record_fpl_goldens.py` recorded (`apps/server/src/fixtures/fpl/week/`),
offline and at its frozen clock, with a stand-in model that keeps every prompt it is given and answers
with a canned judgment and canned replies: the week judged and read back, then a conversation asked
about a page, a to-do item, a player and the pages again. Writes each request's status and body, and
every text the model was sent, beside the fixture as `prompts.json`; the TypeScript test
(`apps/server/src/PromptGoldens.test.ts`) asks the same of its server, with the same stand-in, and must
send the model the same text, character for character.

A migration oracle, deleted with the Python app: it holds prompts as written, which a permanent test should not.
"""

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import time_machine
from fastapi.testclient import TestClient
from record_fpl_goldens import FIXTURE, KEY, MINE, _settings, copy_cache, read_rows, squad_players, unreachable

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web.api import create_app
from thefrontoffice.domain.models import task_id
from thefrontoffice.domain.ports import AnalysisModel, ChatReply, ChatSession, HistoryTurn, TModel

WEEK = FIXTURE / "week"
LEAGUE = "1"
V1 = f"/api/competitions/{KEY}/leagues/{LEAGUE}"

ANSWER: dict[str, Any] = {
    "situation": "Canned situation.",
    "focus": ["captaincy"],
    "moves": [
        {
            "action": "CAPTAIN",
            "player": "Canned Captain",
            "position": "MID",
            "team": "ARS",
            "metric": "6.2 pts",
            "rationale": "Canned.",
        },
        {
            "action": "TRANSFER",
            "player": "Canned In",
            "position": "FWD",
            "team": "CHE",
            "metric": "+1.4 pts over 4",
            "rationale": "Canned.",
            "replaces": "Canned Out",
            "replaces_rationale": "Canned.",
        },
    ],
    "strategy": "Canned strategy.",
    "verdicts": [
        {"task": task_id(1), "decision": "AGREE", "reason": "Canned."},
        {"task": task_id(2), "decision": "WAIT", "reason": "Canned."},
        {"task": task_id(2), "decision": "AGREE", "reason": "A second verdict, dropped."},
        {"task": "T99", "decision": "AGREE", "reason": "On nothing, dropped."},
    ],
}
"""What the stand-in model judges every week as: two moves, two verdicts kept and two dropped."""


class Recording(AnalysisModel):
    """A model that keeps what it is sent and answers from `ANSWER`, or 'Reply n.' in a conversation.

    A conversation holds its own transcript and is sent all of it each turn, as the app's router
    (`llm/routing.py` `RoutedChat`) sends every provider: what the TypeScript conversation resends too.
    """

    def __init__(self, sent: list[dict[str, Any]]) -> None:
        self.sent = sent

    @property
    def is_available(self) -> bool:
        return True

    def generate_structured(self, prompt: str, schema: type[TModel]) -> TModel:
        self.sent.append({"kind": "structured", "text": prompt})
        return schema.model_validate(ANSWER)

    def structure_text(self, text: str, schema: type[TModel], instruction: str) -> TModel:
        raise AssertionError("Nothing parses a week's prose.")

    def start_chat(self, initial_history: list[HistoryTurn] | None = None, enable_search: bool = False) -> ChatSession:
        model = self
        transcript: list[HistoryTurn] = list(initial_history or [])

        class Chat:
            def send_message(self, message: str) -> ChatReply:
                model.sent.append({"kind": "reply", "history": len(transcript), "text": message})
                reply = f"Reply {sum(1 for each in model.sent if each['kind'] == 'reply')}."
                transcript.extend([HistoryTurn(role="user", parts=[message]), HistoryTurn(role="model", parts=[reply])])
                return ChatReply(text=reply)

        return Chat()


def questions(players: list[str], tasks: list[str]) -> list[dict[str, Any]]:
    """What the conversation is asked, each with what is on screen: a page, then again with an item and a player,
    then the pages the briefings differ for, then one with no league facts and one about an item no longer listed."""
    page = lambda key: {"kind": "page", "key": key}  # noqa: E731
    return [
        {"message": "How does the week look?", "on_screen": [page("today")]},
        {
            "message": "Should I make this move?",
            "on_screen": [page("today"), {"kind": "task", "key": tasks[0]}, {"kind": "player", "key": players[0]}],
        },
        {"message": "And my roster?", "on_screen": [page("roster")]},
        {"message": "The table?", "on_screen": [page("standings")]},
        {"message": "Anyone worth buying?", "on_screen": [page("players")]},
        {"message": "What about this?", "on_screen": [page("activity")]},
        {"message": "And this one?", "on_screen": [{"kind": "task", "key": "gone:1:2"}]},
        {"message": "Nothing on screen.", "on_screen": []},
    ]


def record() -> dict[str, Any]:
    golden = json.loads((WEEK / "golden.json").read_text(encoding="utf-8"))
    now = datetime.fromisoformat(golden["recorded_at"])
    week = next(case for case in golden["cases"] if case["path"].endswith(f"/leagues/{LEAGUE}/week"))
    tasks = [action["key"] for action in week["body"]["actions"]]
    players = squad_players(read_rows(WEEK / "fpl"), MINE)
    sent: list[dict[str, Any]] = []
    cases: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch_dir:
        scratch = Path(scratch_dir)
        # Copies: the app keeps what it reads, and the fixture is the other recorder's to write.
        for cache in ("fpl", "items"):
            copy_cache(WEEK / cache, scratch / "fixture" / cache)
        settings = _settings(scratch / "fixture" / "fpl", scratch / "fixture" / "items", scratch, MINE)
        with (
            unreachable(),
            time_machine.travel(now, tick=False),
            patch.object(bootstrap, "default_model", return_value=Recording(sent)),
            TestClient(create_app(bootstrap.wiring(settings, env=scratch / ".env"))) as client,
        ):

            def ask(name: str, method: str, path: str, body: Any = None) -> Any:
                before = len(sent)
                response = client.request(method, path, json=body)
                cases.append(
                    {
                        "name": name,
                        "request": body,
                        "status": response.status_code,
                        "body": response.json(),
                        "sent": sent[before:],
                    }
                )
                return response.json()

            ask("judgment.before", "GET", f"{V1}/judgment")
            ask("judgment.judge", "POST", f"{V1}/judgment")
            ask("judgment.again", "POST", f"{V1}/judgment")
            ask("judgment.latest", "GET", f"{V1}/judgment")
            chat = ask("chat.open", "POST", f"{V1}/chats")["chat_id"]
            for i, question in enumerate(questions(players, tasks)):
                ask(f"chat.ask.{i}", "POST", f"/api/chats/{chat}/turns", question)
            ask("chat.turns", "GET", f"/api/chats/{chat}")
    return {"recorded_at": golden["recorded_at"], "answer": ANSWER, "players": players, "tasks": tasks, "cases": cases}


def main() -> int:
    found = record()
    out = WEEK / "prompts.json"
    out.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Recorded {len(found['cases'])} requests to {out.relative_to(FIXTURE.parent.parent.parent.parent.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
