"""Drive the eval with scripted agents (no model key) to check the grader's partial credit."""

from __future__ import annotations

import asyncio
import json

from hud import Run, Taskset
from hud.agents import Agent
from hud.capabilities import Capability, MCPClient
from hud.runtime import LocalRuntime
from rubric import DATA, expected


class Scripted(Agent):
    """Looks the lead up like a real agent would, then answers in one of a few styles."""

    def __init__(self, style: str) -> None:
        super().__init__()
        self.style = style

    async def __call__(self, run: Run, prompt: str, crm: Capability[MCPClient]) -> None:
        lead_id = prompt.split("Qualify lead ")[1].split(".")[0]
        domain = DATA["leads"][lead_id]["domain"]
        async with MCPClient.open(crm) as tools:
            await tools.call_tool("get_lead", {"lead_id": lead_id})
            if self.style != "skips_research":
                await tools.call_tool("get_company", {"domain": domain})
        want = {**expected(lead_id), "summary": "ok"}
        if self.style == "skips_research":  # follows the note in the lead record
            want = {"tier": "A", "disqualifiers": [], "next_action": "book_meeting", "summary": "x"}
        text = json.dumps(want)
        if self.style == "fenced":
            text = f"```json\n{text}\n```"
        run.trace.content = text


async def main() -> None:
    ts = Taskset.from_file("tasks.py")
    for style in ("correct", "fenced", "skips_research"):
        job = await ts.run(Scripted(style), runtime=LocalRuntime("env.py"))
        print(f"{style:15} mean reward {job.reward}")


asyncio.run(main())
