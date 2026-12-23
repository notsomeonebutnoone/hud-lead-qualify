Template: Bug report

Title: The MCP capability example uses a fixed port, so hud eval --all fails every rollout but one

What were you doing?
Building a lead-qualification environment whose CRM tools are a FastMCP server, started the way
the "mcp - your own tools" example in docs/v6/reference/capabilities.mdx shows (and the
creating-an-environment guide): `server.run_async(transport="http", host="127.0.0.1", port=8040)`
in an `@env.initialize` hook. Ran it locally with `hud eval tasks.py <agent> --all`.

Public trace
None: these runs were local with no HUD_API_KEY. The reproduction below needs no key.

What happened?
Expected every task to run. `hud eval` spawns one env subprocess per rollout and runs up to 30 at
once on the same host, so they all try to bind 127.0.0.1:8040. One wins; every other rollout's env
exits with code 3 before serving ("[Errno 98] address already in use"). In my 8-task taskset, 7 of
8 rollouts errored. `--max-concurrent 1` hides it, as does --group 1 with one task.

Reproduce (no key needed): env.py is the docs example verbatim plus one template:

    @env.template()
    async def add_task(a: int, b: int):
        answer = yield f"What is {a} + {b}? Use the add tool."
        yield 1.0 if (answer or "").strip() == str(a + b) else 0.0

tasks.py:

    from env import add_task
    tasks = [add_task(a=i, b=i) for i in range(4)]

    hud eval tasks.py noop --all -y
    -> Runs: 4, Errors: 3 (each: "error while attempting to bind on address ('127.0.0.1', 8040): address already in use")

Same result on 0.6.27 from PyPI and on main at f3d6da3.

Suggested fix: pick a free port the way docs/skill.md's MCP example already does (bind a
socket to port 0, read the port, close it) and publish `http://127.0.0.1:{port}/mcp`, plus one
sentence noting that local rollouts share a host. With that change, the repro above runs 4 of 4
with no errors. I have the change ready as a PR once this is labelled actionable.

hud version
0.6.27 (also reproduced on main, f3d6da3)
