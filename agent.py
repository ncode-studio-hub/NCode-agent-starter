"""A tiny agent loop: ask the model, run one tool, repeat until it answers.

The model only ever chooses. It never runs anything: every call goes through the
permission gate, and every result goes back into the conversation.
"""
import argparse
import json
import sys

import model
import permissions
import tools


def trace(text):
    print(text, file=sys.stderr)


def short(value, limit=160):
    """One readable line of JSON, cut with an ellipsis if it is long."""
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def run(question, llm, gate, max_steps=6):
    messages = [{"role": "user", "content": question}]
    trace(f"question: {question}")
    for step in range(1, max_steps + 1):
        reply = llm.complete(messages, tools.SCHEMAS)
        call = reply.get("tool_call")
        if not call:
            trace(f"[{step}] final answer")
            return reply["content"]
        name, args = call["name"], call["arguments"]
        trace(f"[{step}] tool {name} {json.dumps(args)}")
        refusal = gate.check(name, args)
        if refusal:
            result = refusal
            trace(f"[{step}] refused: {refusal['reason']}")
        else:
            try:
                result = {"ok": True, "result": tools.TOOLS[name](**args)}
                trace(f"[{step}] ok: {short(result['result'])}")
            except Exception as exc:  # a broken tool call must not kill the run
                result = {"ok": False, "error": str(exc)}
                trace(f"[{step}] error: {exc}")
        messages += [{"role": "assistant", "tool_call": call},
                     {"role": "tool", "tool_call_id": call.get("id", f"call{step}"), "name": name,
                      "content": json.dumps(result)}]
    trace(f"stopped: used all {max_steps} steps without a final answer")
    last = next((short(m["content"]) for m in reversed(messages) if m["role"] == "tool"), "nothing")
    return f"Stopped after {max_steps} steps. Last tool result: {last}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="A tiny agent with three tools and a permission gate.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", metavar="QUESTION", help="run offline with the scripted model")
    mode.add_argument("--live", metavar="QUESTION", help="run against OPENAI_API_KEY or GEMINI_API_KEY")
    parser.add_argument("--max-steps", type=int, default=6)
    args = parser.parse_args(argv)
    llm = model.ScriptedModel(model.DEMO_PLAN) if args.demo else model.live()
    print(run(args.demo or args.live, llm, permissions.Gate(tools.TOOLS), args.max_steps))


if __name__ == "__main__":
    main()
