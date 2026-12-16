"""Tests for conservative model-tool relevance filtering."""

import unittest

from tools.relevance import relevant_tool_definitions


GREETING = {
    "type": "function",
    "function": {
        "name": "greet_person",
        "description": "Return a friendly greeting for the supplied name.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}},
    },
}
WEATHER = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get today's or tomorrow's weather forecast for a named location.",
        "parameters": {"type": "object", "properties": {"location": {"type": "string"}}},
    },
}


class ToolRelevanceTests(unittest.TestCase):
    def test_unrelated_diagnostic_does_not_expose_greeting_tool(self):
        prompt = "Run a diagnostic on subsystem 4B-Alpha and report the subspace fluctuations."
        self.assertEqual(relevant_tool_definitions(prompt, [GREETING]), [])

    def test_explicit_greeting_exposes_greeting_tool(self):
        self.assertEqual(
            relevant_tool_definitions("Please greet Alex.", [GREETING]),
            [GREETING],
        )

    def test_hello_is_a_greeting_intent(self):
        self.assertEqual(
            relevant_tool_definitions("Say hello to Alex.", [GREETING]),
            [GREETING],
        )

    def test_weather_request_exposes_weather_but_not_greeting(self):
        self.assertEqual(
            relevant_tool_definitions("Check the weather in Tangier tomorrow.", [GREETING, WEATHER]),
            [WEATHER],
        )

    def test_generic_action_and_argument_name_are_not_enough(self):
        prompt = "Run a check on the name of subsystem 4B-Alpha."
        self.assertEqual(relevant_tool_definitions(prompt, [GREETING]), [])

    def test_empty_prompt_or_definitions_returns_no_tools(self):
        self.assertEqual(relevant_tool_definitions("", [GREETING]), [])
        self.assertEqual(relevant_tool_definitions("Greet Alex", []), [])


if __name__ == "__main__":
    unittest.main()
