"""Conservative relevance filtering for optional model tools.

A tool is exposed to the model only when the request contains a meaningful
capability match with that tool's name or description. Argument names such as
"name" and generic verbs such as "run" are deliberately insufficient.
"""

import re


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "i", "in", "into", "is", "it", "me", "my", "of", "on", "or",
    "our", "please", "the", "their", "them", "there", "this", "to",
    "us", "we", "with", "you", "your",
}
_GENERIC_TOOL_WORDS = {
    "call", "function", "get", "person", "return", "tool", "supplied",
    "value", "result", "data", "input", "output", "name", "named", "location", "day",
}
_ACTION_WORDS = {
    "activate", "call", "check", "create", "execute", "fetch", "find",
    "generate", "greet", "launch", "look", "open", "retrieve", "run",
    "search", "send", "start", "use",
}
_NON_CAPABILITY_ACTION_WORDS = _ACTION_WORDS - {"greet"}
_SYNONYMS = {
    "hello": "greet",
    "hi": "greet",
    "greeting": "greet",
    "greetings": "greet",
    "forecast": "weather",
    "temperature": "weather",
}


def _tokens(value):
    words = re.findall(r"[a-z][a-z0-9_]*", str(value).lower())
    result = set()
    for word in words:
        for part in word.split("_"):
            if not part or part in _STOP_WORDS:
                continue
            # Small, explicit normalisation rather than broad stemming.
            part = _SYNONYMS.get(part, part)
            if part.endswith("ing") and len(part) > 5:
                part = part[:-3]
            elif part.endswith("s") and len(part) > 4:
                part = part[:-1]
            result.add(part)
    return result


def relevant_tool_definitions(prompt, definitions):
    """Return only tools with a meaningful capability match in the request."""
    request_tokens = _tokens(prompt)
    if not request_tokens or not definitions:
        return []

    # A parameter name is not a capability. In particular, "name" must not
    # make greet_person relevant to an unrelated request about a subsystem.
    request_capabilities = request_tokens - _NON_CAPABILITY_ACTION_WORDS - _GENERIC_TOOL_WORDS
    if not request_capabilities:
        return []

    relevant = []
    for definition in definitions:
        function = definition.get("function", {})
        tool_text = " ".join((
            function.get("name", ""),
            function.get("description", ""),
        ))
        tool_capabilities = _tokens(tool_text) - _NON_CAPABILITY_ACTION_WORDS - _GENERIC_TOOL_WORDS
        if request_capabilities.intersection(tool_capabilities):
            relevant.append(definition)

    return relevant
