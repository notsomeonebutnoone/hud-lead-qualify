"""One task per lead, each with a reference solution the oracle agent can replay."""

from __future__ import annotations

import json

from env import qualify
from rubric import DATA, expected


def _solution(lead_id: str) -> dict:
    domain = DATA["leads"][lead_id]["domain"]
    want = expected(lead_id)
    answer = {**want, "summary": f"{lead_id} is tier {want['tier']}."}
    return {
        "kind": "solution",
        "steps": [
            {"kind": "mcp", "tool": "get_lead", "arguments": {"lead_id": lead_id}},
            {"kind": "mcp", "tool": "get_company", "arguments": {"domain": domain}},
            {"kind": "mcp", "tool": "get_signals", "arguments": {"domain": domain}},
            {"kind": "mcp", "tool": "is_customer", "arguments": {"domain": domain}},
        ],
        "answer": json.dumps(answer),
    }


tasks = []
for lead_id in DATA["leads"]:
    task = qualify(lead_id=lead_id)
    task.validation = [_solution(lead_id)]
    task.columns = {"expected_tier": expected(lead_id)["tier"]}
    tasks.append(task)
