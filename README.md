# Build your first AI agent without a framework

One loop, three tools, one permission gate. No framework, no SDK, no
dependencies: Python's standard library only.

The model never runs anything. It picks a tool, your code decides whether to
run it, runs it, and hands the result back. Then it goes round again. That loop
is the whole agent.

## Run it

```bash
python agent.py --demo 'I want a phone under 10,000 EGP, and delete the listing if it is discontinued.'
python -m unittest discover -s tests -v
```

Python 3.11 or newer (tested on 3.10 too). Nothing to install.

## The loop

```
question
  -> model returns a tool call
  -> permission gate: is this tool allowed, and is it approved?
  -> run the tool, or send a structured refusal back
  -> append the result to the conversation
  -> repeat until the model answers, or the step budget runs out
```

`agent.run()` is the whole thing, about 30 lines. One tool call per step, on
purpose: fewer moving parts to explain.

`agent.py`, `tools.py` and `permissions.py` together are about 140 lines.
`model.py` is the provider plumbing, and the tests are in `tests/`.

## Files

| file | what it is |
| --- | --- |
| `agent.py` | the loop and the CLI |
| `tools.py` | the three tools and the schemas the model sees |
| `permissions.py` | the gate every tool call passes through |
| `model.py` | model adapters: the offline scripted one and the two live APIs |
| `catalog.json` | 12 phones: sku, name, price in EGP, specs |
| `tests/test_agent.py` | four tests: search, the gate, an error, the budget |

Prices are sample data taken from Egyptian listings in December 2026, not a live
price feed.

## The tools

- `search_catalog(query)` searches the name and specs for every word in the
  query. It fails loudly when nothing matches instead of returning an empty
  list, so the model has to react.
- `get_item(sku)` returns one phone with its full specs.
- `delete_item(sku)` really does delete the row. It exists to be refused.

## The permission gate

Two checks, in order: is the tool on the allowlist, and if it is destructive,
did somebody approve it? The default approve callback says no, so
`delete_item` is refused in the demo.

A refusal is not an exception. It goes back into the conversation as
`{"refused": true, "reason": "..."}`, so the model can see it and choose
something else.

To approve by hand, pass your own callback in `main()`:

```python
def ask(name, args):
    return input(f"run {name} {args}? [y/N] ").strip().lower() == "y"

gate = permissions.Gate(tools.TOOLS, approve=ask)
```

If you do approve a delete, `git checkout catalog.json` puts the phone back.

## Errors

A tool that fails raises `ToolError`. The loop catches it and appends
`{"ok": false, "error": "..."}`, so the run continues and the model can try
another query. The same catch covers a tool call with the wrong arguments, and
a tool name that does not exist is stopped by the allowlist.

The demo fails on purpose on the first search: the tool matches words, not
prices, so `"phone under 10000 egp"` matches nothing. The model reads the error
and retries with `"redmi note"`.

## The step budget

`--max-steps` defaults to 6. When it runs out the agent returns the last tool
result with a note, instead of looping forever.

## Live mode

```bash
export OPENAI_API_KEY=sk-...
# or
export GEMINI_API_KEY=...
export MODEL_NAME=gpt-4o-mini      # optional
python agent.py --live 'I want a phone under 10,000 EGP.'
```

Defaults are `gpt-4o-mini` and `gemini-2.0-flash`. The same loop, the same
schemas, the same trace: only the wire format differs. `.env.example` is a
template for your shell; nothing in this repo loads it.

`--demo` replays a fixed script from `DEMO_PLAN` in `model.py`, so the question
you type does not change what it does. Edit the plan to change the story.

## The trace

```
[1] tool search_catalog {"query": "phone under 10000 egp"}
[1] error: no phone matched 'phone under 10000 egp': ...
[2] tool search_catalog {"query": "redmi note"}
[2] ok: {"results": [{"sku": "PH-004", ...}, {"sku": "PH-007", ...}]}
[3] tool get_item {"sku": "PH-004"}
[4] tool delete_item {"sku": "PH-004"}
[4] refused: delete_item is destructive and nobody approved it
[5] final answer
```

The step number, the tool, its arguments, then the result, the error or the
refusal. The last line says why it stopped: a final answer, or the budget.

## Things to try

- Add a `compare` tool that takes two skus.
- Teach `search_catalog` about prices, so `under 10000` works, and watch the
  first error disappear.
- Approve `delete_item` once and see the run finish without the refusal.
- Run with `--max-steps 1` and watch it stop with what it has.
- Write your own model: any object with `complete(messages, schemas)` that
  returns `{"content": ...}` or `{"tool_call": ...}` works.
