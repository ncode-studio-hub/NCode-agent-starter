"""Tests for the loop, the gate, error results and the step budget."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agent
import model
import permissions
import tools


def call(name, **arguments):
    return {"tool_call": {"id": "t1", "name": name, "arguments": arguments}}


class Recorder(model.ScriptedModel):
    """Keeps the last message the loop handed to the model after each step."""

    def complete(self, messages, schemas):
        self.last = messages[-1]
        return super().complete(messages, schemas)


def run(plan, max_steps=4, question="test"):
    llm = Recorder(plan)
    gate = permissions.Gate(tools.TOOLS)
    return agent.run(question, llm, gate, max_steps), llm


class AgentTest(unittest.TestCase):
    def setUp(self):
        agent.trace = lambda text: None  # keep the test output clean

    def test_search_returns_results(self):
        found = tools.search_catalog("gaming rtx")
        self.assertEqual([r["sku"] for r in found["results"]], ["LP-005", "LP-006", "LP-007"])

    def test_gate_blocks_delete_and_the_tool_never_runs(self):
        ran = []
        real = tools.TOOLS["delete_item"]
        tools.TOOLS["delete_item"] = lambda sku: ran.append(sku)
        try:
            answer, llm = run([call("delete_item", sku="LP-005"), {"content": "gave up"}])
        finally:
            tools.TOOLS["delete_item"] = real
        self.assertEqual(ran, [])
        self.assertEqual(answer, "gave up")
        self.assertTrue(json.loads(llm.last["content"])["refused"])

    def test_tool_error_is_returned_into_the_loop(self):
        answer, llm = run([call("search_catalog", query="quantum laptop"), {"content": "retried"}])
        self.assertEqual(answer, "retried")
        self.assertFalse(json.loads(llm.last["content"])["ok"])
        self.assertIn("no laptop matched", json.loads(llm.last["content"])["error"])

    def test_step_budget_stops_the_loop(self):
        answer, llm = run([call("search_catalog", query="gaming rtx")] * 10, max_steps=3)
        self.assertIn("Stopped after 3 steps", answer)
        self.assertEqual(len(llm.plan), 7)  # 3 ran, 7 left in the script


if __name__ == "__main__":
    unittest.main()
