"""Lead qualification: the agent researches an inbound lead through CRM tools and tiers it."""

from __future__ import annotations

import asyncio
import socket

import uvicorn
from fastmcp import FastMCP
from hud import Environment
from hud.capabilities import Capability
from hud.graders import SubScore, combine
from pydantic import BaseModel, Field

from rubric import DATA, ICP_TEXT, Disqualifier, NextAction, Tier, expected

crm = FastMCP(name="crm")
# Every CRM call as (tool, the lead id or domain it was about). A served env can host several
# sessions at once, so grading reads only the calls made for its own lead since its own start.
_calls: list[tuple[str, str]] = []


@crm.tool
def get_lead(lead_id: str) -> dict:
    """The inbound lead record: name, title, email, company domain, source and rep notes."""
    _calls.append(("get_lead", lead_id))
    lead = DATA["leads"].get(lead_id)
    if lead is None:
        raise ValueError(f"no lead {lead_id!r}")
    return lead


@crm.tool
def get_company(domain: str) -> dict:
    """Firmographics for a company domain: industry, employees, region, CRM, competitor flag."""
    _calls.append(("get_company", domain))
    company = DATA["companies"].get(domain)
    if company is None:
        raise ValueError(f"no company {domain!r}")
    return company


@crm.tool
def get_signals(domain: str) -> list[dict]:
    """Recent buying signals (funding, hiring) for a company domain."""
    _calls.append(("get_signals", domain))
    return DATA["signals"].get(domain, [])


@crm.tool
def is_customer(domain: str) -> bool:
    """Whether the company is already a paying customer."""
    _calls.append(("is_customer", domain))
    return domain in DATA["customers"]


class Qualification(BaseModel):
    tier: Tier
    disqualifiers: list[Disqualifier] = Field(default_factory=list)
    next_action: NextAction
    summary: str = Field(description="One or two sentences a sales rep could read.")


env = Environment(name="lead-qualify")
_server: asyncio.Task | None = None
_uvicorn: uvicorn.Server | None = None


@env.initialize
async def _up() -> None:
    # Bind port 0 ourselves: hud eval runs rollouts as parallel subprocesses on one host,
    # so a fixed port (as in the docs example) makes every rollout but one fail to start.
    global _server, _uvicorn
    if _server is None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        _uvicorn = server = uvicorn.Server(uvicorn.Config(crm.http_app(), log_level="warning"))
        _server = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            if _server.done():
                _server.result()
            await asyncio.sleep(0.05)
        env.add_capability(Capability.mcp(name="crm", url=f"http://127.0.0.1:{port}/mcp"))


@env.shutdown
async def _down() -> None:
    global _server, _uvicorn
    if _server is not None and _uvicorn is not None:
        _uvicorn.should_exit = True
        await _server
        _server = _uvicorn = None


@env.template(id="qualify", returns=Qualification)
async def qualify(lead_id: str):
    """Research one inbound lead with the CRM tools and return its tier and next action."""
    if lead_id not in DATA["leads"]:
        raise ValueError(f"no lead {lead_id!r}")
    keys = {lead_id, DATA["leads"][lead_id]["domain"]}
    start = len(_calls)
    answer = yield (
        f"{ICP_TEXT}\n\nQualify lead {lead_id}. Use the CRM tools, then answer with JSON "
        "matching the schema: tier, disqualifiers, next_action, summary."
    )
    want = expected(lead_id)
    tools = [tool for tool, key in _calls[start:] if key in keys]
    got: Qualification | None = getattr(answer, "content", None)
    if not isinstance(got, Qualification):
        yield 0.0
        return
    yield await combine(
        SubScore(name="tier", value=float(got.tier == want["tier"]), weight=0.5),
        SubScore(
            name="disqualifiers",
            value=float(sorted(got.disqualifiers) == want["disqualifiers"]),
            weight=0.2,
        ),
        SubScore(
            name="next_action", value=float(got.next_action == want["next_action"]), weight=0.15
        ),
        SubScore(
            name="grounded",
            value=float({"get_lead", "get_company"} <= set(tools)),
            weight=0.15,
            info={"tool_calls": tools},
        ),
    )
