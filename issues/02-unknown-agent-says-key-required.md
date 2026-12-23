Template: Bug report

Title: hud eval with a mistyped agent name says "HUD_API_KEY is required"

What were you doing?
Running a local tasks file with no HUD_API_KEY set, first with a typo (`claud_cli`), then on main
with `oracle`, which 0.6.27 lists as an agent type but main has dropped.

Public trace
None: the command fails before any rollout starts.

What happened?
Expected an error saying the agent name isn't recognised, with the list of agent types. Instead:

    $ hud eval tasks.py claud_cli -y
    Error: HUD_API_KEY is required
    Hint: Run 'hud set HUD_API_KEY=your-key-here'.

Any name that isn't an AgentType falls through to resolve_gateway_model() in
hud/cli/eval.py, which lists gateway models and needs a key. Without one, the error points at a
missing key rather than the typo, so I went looking for a key problem. Same on 0.6.27 and main.

Suggested fix: in eval_command, when the name isn't an AgentType and no key is set, raise
"'claud_cli' isn't an agent type (claude, claude_cli, codex_cli, ...); other names are looked up
as HUD gateway models, which needs HUD_API_KEY". With a key set, the existing "not found in the
HUD gateway registry" message already covers it. I have the change and a regression test ready as
a PR once this is labelled actionable.

hud version
0.6.27 (also reproduced on main, f3d6da3)
