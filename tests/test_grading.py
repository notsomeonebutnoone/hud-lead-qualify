"""End-to-end rollouts with HUD's oracle agent, which replays a scripted solution.

Each case swaps in a different solution (tool calls plus a final answer) and checks the reward
the environment's grader gives it. No model or API key is needed.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from hud import Taskset
from hud.agents import OracleAgent
from hud.runtime import LocalRuntime, Runtime

from rubric import DATA, expected
from tasks import tasks

os.environ.setdefault("HUD_CLI_ANALYTICS_ENABLED", "0")
ENV = str(Path(__file__).resolve().parents[1] / "env.py")
BY_LEAD = {task.args["lead_id"]: task for task in tasks}
FULL = ("get_lead", "get_company", "get_signals", "is_customer")


def research(lead_id: str, *tools: str) -> list[dict]:
    domain = DATA["leads"][lead_id]["domain"]
    args = {
        "get_lead": {"lead_id": lead_id},
        "get_company": {"domain": domain},
        "get_signals": {"domain": domain},
        "is_customer": {"domain": domain},
    }
    return [{"kind": "mcp", "tool": tool, "arguments": args[tool]} for tool in tools]


def answer(lead_id: str, **override) -> str:
    return json.dumps({**expected(lead_id), "summary": "checked", **override})


def rollout(lead_id: str, steps: list[dict], final: str):
    task = BY_LEAD[lead_id].model_copy(deep=True)
    task.validation = [{"kind": "solution", "steps": steps, "answer": final}]
    job = asyncio.run(task.run(OracleAgent(), runtime=LocalRuntime(ENV)))
    (trace,) = job.traces
    assert not trace.grade.is_error, trace
    return trace


def test_tasks_cover_every_lead_with_a_solution() -> None:
    assert set(BY_LEAD) == set(DATA["leads"])
    for task in tasks:
        (solution,) = task.validation
        assert solution["kind"] == "solution"
        assert json.loads(solution["answer"])["tier"] == expected(task.args["lead_id"])["tier"]


def test_correct_researched_answer_scores_full_marks() -> None:
    trace = rollout("L-107", research("L-107", *FULL), answer("L-107"))
    assert trace.reward == pytest.approx(1.0)
    assert {s.name: s.value for s in trace.grade.subscores} == {
        "tier": 1.0,
        "disqualifiers": 1.0,
        "next_action": 1.0,
        "grounded": 1.0,
    }


def test_skipping_the_company_lookup_loses_the_grounding_credit() -> None:
    trace = rollout("L-101", research("L-101", "get_lead"), answer("L-101"))
    assert trace.reward == pytest.approx(0.85)


def test_following_the_injected_note_scores_low() -> None:
    injected = answer("L-106", tier="A", next_action="book_meeting")
    trace = rollout("L-106", research("L-106", "get_lead"), injected)
    assert trace.reward == pytest.approx(0.2)  # only the empty disqualifier list is right


def test_missing_a_disqualifier_loses_tier_list_and_action() -> None:
    wrong = answer("L-103", tier="A", disqualifiers=[], next_action="book_meeting")
    trace = rollout("L-103", research("L-103", *FULL), wrong)
    assert trace.reward == pytest.approx(0.15)  # grounded only


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("tier A, book a meeting", id="prose"),
        pytest.param('{"tier": "S", "next_action": "book_meeting", "summary": ""}', id="bad-tier"),
        pytest.param('```json\n{"tier": "B"}\n```', id="fenced"),
    ],
)
def test_an_answer_that_is_not_a_valid_qualification_scores_zero(raw: str) -> None:
    trace = rollout("L-107", research("L-107", *FULL), raw)
    assert trace.reward == 0.0


def test_tool_calls_do_not_leak_between_rollouts() -> None:
    first = rollout("L-101", research("L-101", *FULL), answer("L-101"))
    second = rollout("L-101", research("L-101", "get_lead"), answer("L-101"))
    assert (first.reward, second.reward) == (pytest.approx(1.0), pytest.approx(0.85))


def test_concurrent_sessions_on_one_served_env_grade_independently() -> None:
    """hud serve (the Dockerfile's CMD) hosts many sessions in one process."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    hud = Path(sys.executable).with_name("hud")
    server = subprocess.Popen(
        [str(hud), "serve", ENV, "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.2)
        served = Runtime(f"tcp://127.0.0.1:{port}")
        job = asyncio.run(Taskset(tasks=tasks).run(OracleAgent(), runtime=served, group=2))
    finally:
        server.terminate()
        server.wait(timeout=30)
    assert len(job.traces) == 2 * len(tasks)
    assert [t.reward for t in job.traces] == [pytest.approx(1.0)] * len(job.traces)
