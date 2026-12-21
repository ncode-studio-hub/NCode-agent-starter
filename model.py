"""Model adapters: the offline scripted model, and the two live APIs.

A model returns {"content": "..."} to answer, or {"tool_call": {...}} to use a tool.
"""
import json
import os
import urllib.error
import urllib.request


class ScriptedModel:
    """Offline stand-in that replays a fixed plan, so --demo is deterministic."""

    def __init__(self, plan):
        self.plan = list(plan)

    def complete(self, messages, schemas):
        step = self.plan.pop(0) if self.plan else {"content": "Done."}
        if "tool_call" in step:
            step["tool_call"]["id"] = f"demo{len(messages)}"
        return step


# The demo story: a search that fails on words this tool does not match, a retry
# that works, the item, a dangerous delete the gate refuses, then the answer.
DEMO_PLAN = [
    {"tool_call": {"name": "search_catalog", "arguments": {"query": "phone under 10000 egp"}}},
    {"tool_call": {"name": "search_catalog", "arguments": {"query": "redmi note"}}},
    {"tool_call": {"name": "get_item", "arguments": {"sku": "PH-004"}}},
    {"tool_call": {"name": "delete_item", "arguments": {"sku": "PH-004"}}},
    {"content": "The Redmi Note 14 (PH-004) at 8,899 EGP is the best phone under 10,000 EGP: 8GB RAM, "
                "128GB storage and a 108MP camera. The Redmi Note 14 Pro is 22,448 EGP, well over budget. "
                "I could not delete the listing: the permission gate refused delete_item."},
]


def live():
    """Pick a provider from the environment. The loop does not care which."""
    if os.environ.get("OPENAI_API_KEY"):
        return LiveModel("openai", os.environ["OPENAI_API_KEY"], os.environ.get("MODEL_NAME", "gpt-4o-mini"))
    if os.environ.get("GEMINI_API_KEY"):
        return LiveModel("gemini", os.environ["GEMINI_API_KEY"], os.environ.get("MODEL_NAME", "gemini-2.0-flash"))
    raise SystemExit("set OPENAI_API_KEY or GEMINI_API_KEY, or run --demo")


def _post(url, payload, headers):
    request = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"model API error {exc.code}: {exc.read()[:300]!r}")


class LiveModel:
    """Same loop, same schemas: only the wire format differs between the two APIs."""

    def __init__(self, provider, key, name):
        self.provider, self.key, self.name = provider, key, name

    def complete(self, messages, schemas):
        if self.provider == "openai":
            body = _post("https://api.openai.com/v1/chat/completions",
                         {"model": self.name, "messages": [_openai_message(m) for m in messages],
                          "tools": [{"type": "function", "function": s} for s in schemas]},
                         {"authorization": f"Bearer {self.key}"})
            message = body["choices"][0]["message"]
            if not message.get("tool_calls"):
                return {"content": message.get("content") or ""}
            call = message["tool_calls"][0]
            return {"tool_call": {"id": call["id"], "name": call["function"]["name"],
                                  "arguments": json.loads(call["function"]["arguments"] or "{}")}}
        body = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.name}:generateContent",
                     {"contents": [_gemini_content(m) for m in messages],
                      "tools": [{"functionDeclarations": schemas}]},
                     {"x-goog-api-key": self.key})
        part = body["candidates"][0]["content"]["parts"][0]
        if "functionCall" not in part:
            return {"content": part.get("text", "")}
        call = part["functionCall"]
        return {"tool_call": {"id": f"call{len(messages)}", "name": call["name"],
                              "arguments": call.get("args", {})}}


def _openai_message(m):
    if "tool_call" in m:
        c = m["tool_call"]
        return {"role": "assistant", "content": None,
                "tool_calls": [{"id": c["id"], "type": "function",
                                "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])}}]}
    if m["role"] == "tool":
        return {"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]}
    return {"role": m["role"], "content": m["content"]}


def _gemini_content(m):
    if "tool_call" in m:
        c = m["tool_call"]
        return {"role": "model", "parts": [{"functionCall": {"name": c["name"], "args": c["arguments"]}}]}
    if m["role"] == "tool":
        return {"role": "user", "parts": [{"functionResponse": {"name": m["name"],
                                                               "response": json.loads(m["content"])}}]}
    return {"role": "user", "parts": [{"text": m["content"]}]}
